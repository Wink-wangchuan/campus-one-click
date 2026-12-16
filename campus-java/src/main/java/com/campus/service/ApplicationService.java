package com.campus.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.campus.common.Times;
import com.campus.dto.ApplicationActionDTO;
import com.campus.dto.ApplicationCreateDTO;
import com.campus.entity.Application;
import com.campus.entity.ApplicationLog;
import com.campus.entity.ServiceItem;
import com.campus.exception.BizException;
import com.campus.mapper.ApplicationLogMapper;
import com.campus.mapper.ApplicationMapper;
import com.campus.mapper.SysUserMapper;
import com.campus.security.LoginUser;
import com.campus.security.Roles;
import com.campus.vo.ApplicationLogVO;
import com.campus.vo.ApplicationVO;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 事项申请：发起、查询、流转、统计、材料访问控制
 *
 * <p>闭环：学生提交（待审批）→ 辅导员审批（办理中）→ 办事员办结（已完成）；
 * 任一环节可驳回，学生可在待审批阶段撤销。每次流转写 application_log。</p>
 */
@Service
@RequiredArgsConstructor
public class ApplicationService {

    private static final String PENDING = "待审批";
    private static final String PROCESSING = "办理中";
    private static final String DONE = "已完成";
    private static final String REJECTED = "已驳回";
    private static final String CANCELED = "已撤销";

    private final ApplicationMapper applicationMapper;
    private final ApplicationLogMapper logMapper;
    private final SysUserMapper userMapper;
    private final ServiceCatalogService catalogService;
    private final ObjectMapper objectMapper;

    // ==================== 发起 ====================

    @Transactional
    public ApplicationVO create(LoginUser user, ApplicationCreateDTO dto) {
        if (!Roles.STUDENT.equals(user.role())) {
            throw new org.springframework.security.access.AccessDeniedException("当前身份不能发起办事申请");
        }
        ServiceItem item = catalogService.require(dto.serviceCode());
        Map<String, String> form = dto.form() == null ? Map.of() : dto.form();
        validateFields(item, form);
        List<Map<String, Object>> materials = normalizeMaterials(dto.materials());
        validateMaterials(item, form, materials);

        String now = Times.now();
        Application app = new Application();
        app.setAppNo(nextAppNo());
        app.setServiceCode(item.getCode());
        app.setServiceName(item.getName());
        app.setCategory(item.getCategory());
        app.setDepartment(item.getDepartment());
        app.setOwnerId(user.username());
        app.setOwnerName(user.name());
        app.setOwnerDept(user.dept());
        app.setFormJson(writeJson(form));
        app.setMaterialsJson(writeJson(materials));
        app.setStatus(PENDING);
        app.setHandler("");
        app.setResult("");
        app.setRejectReason("");
        app.setCreatedAt(now);
        app.setUpdatedAt(now);
        app.setCompletedAt("");
        applicationMapper.insert(app);

        writeLog(app.getAppNo(), "", PENDING, "提交申请", "材料已提交，等待辅导员审批", user.name());
        return toVO(app, user, true);
    }

    @Transactional
    public ApplicationVO resubmit(String appNo, LoginUser user, ApplicationCreateDTO dto) {
        Application app = require(appNo);
        if (!Roles.STUDENT.equals(user.role()) || !user.username().equals(app.getOwnerId())) {
            throw new BizException("仅申请人可以补交材料");
        }
        requireStatus(app, REJECTED);
        if (!app.getServiceCode().equals(dto.serviceCode())) throw new BizException("请按原事项补交");
        ServiceItem item = catalogService.require(app.getServiceCode());
        Map<String, String> form = dto.form() == null ? Map.of() : dto.form();
        validateFields(item, form);
        var materials = normalizeMaterials(dto.materials());
        validateMaterials(item, form, materials);
        var previous = catalogService.parseObject(app.getFormJson());
        var changes = new ArrayList<String>();
        for (var field : catalogService.parseArray(item.getFieldsJson())) {
            String key = field.get("key").toString();
            if (!java.util.Objects.equals(form.get(key), previous.get(key))) changes.add(field.get("label").toString());
        }
        var old = catalogService.parseArray(app.getMaterialsJson());
        for (var m : materials) {
            if (!old.contains(m)) changes.add(m.get("label").toString());
        }
        for (var m : old) {
            if (materials.stream().noneMatch(n -> m.get("label").equals(n.get("label")))) {
                changes.add("移除" + m.get("label"));
            }
        }
        if (changes.isEmpty()) throw new BizException("请按退回意见修改内容或替换附件");
        app.setFormJson(writeJson(form));
        app.setMaterialsJson(writeJson(materials));
        app.setUpdatedAt(Times.now());
        app.setStatus(PENDING);
        app.setRejectReason("");
        app.setHandler("");
        updateStatus(app, REJECTED);
        writeLog(app.getAppNo(), REJECTED, PENDING, "补交申请", "已修改 " + String.join("、", changes), user.name());
        return toVO(app, user, true);
    }

    private void updateStatus(Application app, String from) {
        var condition = new LambdaQueryWrapper<Application>()
                .eq(Application::getId, app.getId()).eq(Application::getStatus, from);
        if (applicationMapper.update(app, condition) != 1) throw new BizException("事项状态已更新，请刷新");
    }

    // ==================== 查询 ====================

    public List<ApplicationVO> list(LoginUser user, String status, String category) {
        LambdaQueryWrapper<Application> qw = new LambdaQueryWrapper<>();
        if (!user.can(Roles.APP_VIEW_ALL)) {
            qw.eq(Application::getOwnerId, user.username());
        }
        if (status != null && !status.isBlank()) {
            qw.eq(Application::getStatus, status);
        }
        if (category != null && !category.isBlank()) {
            qw.eq(Application::getCategory, category);
        }
        qw.orderByDesc(Application::getId).last("limit 200");
        return applicationMapper.selectList(qw).stream().map(a -> toVO(a, user, false)).toList();
    }

    public ApplicationVO get(String appNo, LoginUser user) {
        Application app = require(appNo);
        if (!user.can(Roles.APP_VIEW_ALL) && !app.getOwnerId().equals(user.username())) {
            throw new BizException("事项不存在");
        }
        return toVO(app, user, true);
    }

    // ==================== 流转 ====================

    @Transactional
    public ApplicationVO action(String appNo, ApplicationActionDTO dto, LoginUser user) {
        Application app = require(appNo);
        String action = dto.action() == null ? "" : dto.action().trim();
        String note = dto.note() == null ? "" : dto.note().trim();
        String from = app.getStatus();
        String target;
        String logAction;
        String logNote;

        switch (action) {
            case "approve" -> {
                requirePerm(user, Roles.APP_APPROVE, "只有辅导员可以审批");
                requireStatus(app, PENDING);
                target = PROCESSING;
                logAction = "审批通过";
                logNote = note.isEmpty() ? "已转交办事员办理" : note;
            }
            case "reject" -> {
                requirePerm(user, Roles.APP_APPROVE, "只有辅导员可以驳回");
                requireStatus(app, PENDING);
                if (note.isEmpty()) {
                    throw new BizException("请填写驳回原因");
                }
                target = REJECTED;
                logAction = "审批驳回";
                logNote = note;
                app.setRejectReason(note);
            }
            case "complete" -> {
                requirePerm(user, Roles.APP_HANDLE, "只有办事员可以办结");
                requireStatus(app, PROCESSING);
                target = DONE;
                logAction = "办结";
                logNote = note.isEmpty() ? "事项已办理完成" : note;
                app.setResult(logNote);
                app.setHandler(user.name());
                app.setCompletedAt(Times.now());
            }
            case "return" -> {
                requirePerm(user, Roles.APP_HANDLE, "只有办事员可以退回");
                requireStatus(app, PROCESSING);
                if (note.isEmpty()) {
                    throw new BizException("请填写退回原因");
                }
                target = REJECTED;
                logAction = "办理退回";
                logNote = note;
                app.setRejectReason(note);
                app.setHandler(user.name());
            }
            case "cancel" -> {
                if (!app.getOwnerId().equals(user.username())) {
                    throw new org.springframework.security.access.AccessDeniedException("只能撤销自己发起的事项");
                }
                requireStatus(app, PENDING);
                target = CANCELED;
                logAction = "撤销申请";
                logNote = note.isEmpty() ? "申请人主动撤销" : note;
            }
            default -> throw new BizException("不支持的操作：" + action);
        }

        app.setStatus(target);
        app.setUpdatedAt(Times.now());
        updateStatus(app, from);
        writeLog(appNo, from, target, logAction, logNote, user.name());
        return toVO(app, user, true);
    }

    // ==================== 统计 ====================

    public Map<String, Object> stats(LoginUser user) {
        boolean all = user.can(Roles.APP_VIEW_ALL);
        Map<String, Object> result = new LinkedHashMap<>();

        Map<String, Long> byStatus = new LinkedHashMap<>();
        for (String status : List.of(PENDING, PROCESSING, DONE, REJECTED, CANCELED)) {
            LambdaQueryWrapper<Application> qw = new LambdaQueryWrapper<Application>()
                    .eq(Application::getStatus, status);
            if (!all) {
                qw.eq(Application::getOwnerId, user.username());
            }
            byStatus.put(status, applicationMapper.selectCount(qw));
        }
        long total = byStatus.values().stream().mapToLong(Long::longValue).sum();

        LambdaQueryWrapper<Application> todayQw = new LambdaQueryWrapper<Application>()
                .likeRight(Application::getCreatedAt, Times.now().substring(0, 10));
        if (!all) {
            todayQw.eq(Application::getOwnerId, user.username());
        }

        result.put("scope", all ? "全校" : "本人");
        result.put("total", total);
        result.put("by_status", byStatus);
        result.put("today_new", applicationMapper.selectCount(todayQw));
        result.put("services", catalogService.count());
        result.put("recent", list(user, null, null).stream().limit(5).toList());

        if (user.can(Roles.APP_APPROVE)) {
            result.put("pending_approval", byStatus.get(PENDING));
        }
        if (user.can(Roles.APP_HANDLE)) {
            result.put("processing", byStatus.get(PROCESSING));
        }
        if (user.can(Roles.USER_MANAGE)) {
            result.put("users_pending", userMapper.selectCount(
                    new LambdaQueryWrapper<com.campus.entity.SysUser>()
                            .eq(com.campus.entity.SysUser::getStatus, "pending")));
            result.put("users_active", userMapper.selectCount(
                    new LambdaQueryWrapper<com.campus.entity.SysUser>()
                            .eq(com.campus.entity.SysUser::getStatus, "active")));
        }
        return result;
    }

    // ==================== 材料访问控制 ====================

    /**
     * 材料照片只允许申请人本人和有全校查看权限的角色访问。
     * 文件名是随机 UUID，但仅靠“猜不到”不算权限控制。
     */
    public boolean canReadImage(String filename, LoginUser user) {
        if (filename == null || filename.isBlank()) {
            return false;
        }
        if (user.can(Roles.APP_VIEW_ALL)) {
            return true;
        }
        return applicationMapper.selectCount(new LambdaQueryWrapper<Application>()
                .like(Application::getMaterialsJson, filename)
                .eq(Application::getOwnerId, user.username())) > 0;
    }

    /** 这张图是不是事项材料（是 → 按事项规则判权；不是 → 可能是报修照片，交给 Python 按 owner 判） */
    public boolean isMaterial(String filename) {
        if (filename == null || filename.isBlank()) {
            return false;
        }
        return applicationMapper.selectCount(new LambdaQueryWrapper<Application>()
                .like(Application::getMaterialsJson, filename)) > 0;
    }

    // ==================== 内部 ====================

    private Application require(String appNo) {
        Application app = applicationMapper.selectOne(new LambdaQueryWrapper<Application>()
                .eq(Application::getAppNo, appNo == null ? "" : appNo.trim().toUpperCase()));
        if (app == null) {
            throw new BizException("事项不存在");
        }
        return app;
    }

    private void requirePerm(LoginUser user, String permission, String message) {
        if (!user.can(permission)) {
            throw new org.springframework.security.access.AccessDeniedException(message);
        }
    }

    private void requireStatus(Application app, String expected) {
        if (!expected.equals(app.getStatus())) {
            throw new BizException("当前状态为「" + app.getStatus() + "」，不能执行该操作");
        }
    }

    private String nextAppNo() {
        String prefix = "SQ" + Times.today() + "-";
        long count = applicationMapper.selectCount(new LambdaQueryWrapper<Application>()
                .likeRight(Application::getAppNo, prefix));
        for (int i = 0; i < 50; i++) {
            String candidate = prefix + String.format("%04d", count + 1 + i);
            Long exists = applicationMapper.selectCount(new LambdaQueryWrapper<Application>()
                    .eq(Application::getAppNo, candidate));
            if (exists == 0) {
                return candidate;
            }
        }
        throw new BizException("事项编号生成失败，请稍后重试");
    }

    private void validateFields(ServiceItem item, Map<String, String> form) {
        List<Map<String, Object>> defs = catalogService.parseArray(item.getFieldsJson());
        validateValues(defs, form);
    }

    static void validateValues(List<Map<String, Object>> defs, Map<String, String> form) {
        for (Map<String, Object> def : defs) {
            boolean required = Boolean.TRUE.equals(def.get("required"));
            String key = String.valueOf(def.getOrDefault("key", ""));
            if (form.get(key) != null && !form.get(key).isBlank()
                    && def.get("options") instanceof List<?> choices && !choices.isEmpty()
                    && !choices.contains(form.get(key))) throw new BizException("请重新选择" + def.get("label"));
            if (required && (form.get(key) == null || form.get(key).isBlank())) {
                throw new BizException("请填写：" + def.getOrDefault("label", key));
            }
            String value = form.get(key);
            if (value == null || value.isBlank()) continue;
            if ("number".equals(def.get("type")) && !value.matches("[1-9][0-9]*")) {
                throw new BizException(def.get("label") + "须为正整数");
            }
            if ("date".equals(def.get("type"))) {
                try {
                    java.time.LocalDate.parse(value);
                } catch (java.time.format.DateTimeParseException e) {
                    throw new BizException("请重新选择" + def.get("label"));
                }
                if ("end".equals(key) && form.get("start") != null && value.compareTo(form.get("start")) < 0) {
                    throw new BizException("结束日期不能早于开始日期");
                }
            }
        }
    }

    private List<Map<String, Object>> normalizeMaterials(List<ApplicationCreateDTO.Material> materials) {
        List<Map<String, Object>> list = new ArrayList<>();
        if (materials == null) {
            return list;
        }
        for (ApplicationCreateDTO.Material m : materials) {
            if (m == null || m.imagePath() == null || m.imagePath().isBlank()) {
                continue;
            }
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("label", m.label() == null ? "材料" : m.label().trim());
            item.put("imagePath", m.imagePath().trim());
            item.put("url", "/api/ai/uploads/" + m.imagePath().trim());
            list.add(item);
        }
        return list;
    }

    private void validateMaterials(ServiceItem item, Map<String, String> form, List<Map<String, Object>> uploaded) {
        var active = catalogService.materials(item).stream()
                .filter(m -> m.get("award") == null || m.get("award").equals(form.get("award"))).toList();
        var labels = new java.util.HashSet<Object>();
        for (var upload : uploaded) {
            Object label = upload.get("label");
            if (!labels.add(label) || active.stream().noneMatch(m -> label.equals(m.get("label")))) {
                throw new BizException("请按当前项目的材料清单上传");
            }
        }
        var required = active.stream().filter(m -> Boolean.TRUE.equals(m.get("required"))).toList();
        for (Map<String, Object> def : required) {
            String label = String.valueOf(def.getOrDefault("label", ""));
            boolean ok = uploaded.stream().anyMatch(m -> label.equals(m.get("label")));
            if (!ok) {
                throw new BizException("请上传材料：" + label);
            }
        }
    }

    private void writeLog(String appNo, String from, String to, String action,
                          String note, String operator) {
        ApplicationLog log = new ApplicationLog();
        log.setAppNo(appNo);
        log.setFromStatus(from);
        log.setToStatus(to);
        log.setAction(action);
        log.setNote(note == null ? "" : note);
        log.setOperator(operator);
        log.setCreatedAt(Times.now());
        logMapper.insert(log);
    }

    private ApplicationVO toVO(Application a, LoginUser viewer, boolean withLogs) {
        List<ApplicationLogVO> logs = null;
        if (withLogs) {
            logs = logMapper.selectList(new LambdaQueryWrapper<ApplicationLog>()
                            .eq(ApplicationLog::getAppNo, a.getAppNo())
                            .orderByAsc(ApplicationLog::getId))
                    .stream().map(ApplicationLogVO::from).toList();
        }
        return new ApplicationVO(
                a.getAppNo(), a.getServiceCode(), a.getServiceName(), a.getCategory(),
                a.getDepartment(), a.getOwnerName(), a.getOwnerDept(),
                a.getStatus(), a.getHandler(), a.getResult(), a.getRejectReason(),
                catalogService.parseObject(a.getFormJson()),
                catalogService.parseArray(a.getMaterialsJson()),
                a.getCreatedAt(), a.getUpdatedAt(), a.getCompletedAt(),
                actionsFor(a, viewer), logs);
    }

    private List<String> actionsFor(Application a, LoginUser viewer) {
        List<String> actions = new ArrayList<>();
        if (REJECTED.equals(a.getStatus()) && Roles.STUDENT.equals(viewer.role())
                && a.getOwnerId().equals(viewer.username())) actions.add("resubmit");
        if (PENDING.equals(a.getStatus())) {
            if (viewer.can(Roles.APP_APPROVE)) {
                actions.add("approve");
                actions.add("reject");
            }
            if (a.getOwnerId().equals(viewer.username())) {
                actions.add("cancel");
            }
        } else if (PROCESSING.equals(a.getStatus()) && viewer.can(Roles.APP_HANDLE)) {
            actions.add("complete");
            actions.add("return");
        }
        return actions;
    }

    private String writeJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (Exception e) {
            return value instanceof Map ? "{}" : "[]";
        }
    }
}
