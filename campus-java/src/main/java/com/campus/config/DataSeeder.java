package com.campus.config;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.campus.common.Times;
import com.campus.entity.Application;
import com.campus.entity.ApplicationLog;
import com.campus.entity.ServiceItem;
import com.campus.entity.SysUser;
import com.campus.mapper.ApplicationLogMapper;
import com.campus.mapper.ApplicationMapper;
import com.campus.mapper.ServiceItemMapper;
import com.campus.mapper.SysUserMapper;
import com.campus.security.Roles;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.CommandLineRunner;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 首次启动初始化：四类演示账号 + 办事大厅事项模板 + 示例申请单
 *
 * <p>演示账号密码统一为 123456。旧库中的“教师/维修工”会自动迁移为
 * “辅导员/办事员”，避免升级后角色失效。</p>
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class DataSeeder implements CommandLineRunner {

    private final SysUserMapper userMapper;
    private final ServiceItemMapper serviceMapper;
    private final ApplicationMapper applicationMapper;
    private final ApplicationLogMapper logMapper;
    private final PasswordEncoder encoder;
    private final ObjectMapper objectMapper;

    @Override
    public void run(String... args) {
        ensureProfileColumns();
        migrateRoles();
        seedUser("student", "张同学", "信息工程学院", Roles.STUDENT);
        seedUser("counselor01", "李辅导员", "信息工程学院", Roles.COUNSELOR);
        seedUser("staff01", "王老师", "教务服务中心", Roles.STAFF);
        seedUser("admin", "系统管理员", "信息化办公室", Roles.ADMIN);
        backfillProfiles();

        if (serviceMapper.selectCount(new LambdaQueryWrapper<>()) == 0) {
            seedServices();
        }
        if (applicationMapper.selectCount(new LambdaQueryWrapper<>()) == 0) {
            seedApplications();
        }
    }

    private void ensureProfileColumns() {
        if (!hasColumn("avatar")) {
            userMapper.addAvatarColumn();
            log.info("已为 sys_user 补充 avatar 列");
        }
        if (!hasColumn("gender")) {
            userMapper.addGenderColumn();
            log.info("已为 sys_user 补充 gender 列");
        }
        if (!hasColumn("student_no")) {
            userMapper.addStudentNoColumn();
            log.info("已为 sys_user 补充 student_no 列");
        }
        if (!hasColumn("class_name")) {
            userMapper.addClassNameColumn();
            log.info("已为 sys_user 补充 class_name 列");
        }
    }

    private boolean hasColumn(String name) {
        return userMapper.tableInfo().stream()
                .anyMatch(col -> name.equals(String.valueOf(col.get("name"))));
    }

    /** 旧库补全演示账号的性别、学号/工号、班级，已有值不覆盖 */
    private void backfillProfiles() {
        Map<String, String[]> profiles = new LinkedHashMap<>();
        profiles.put("student", new String[]{"男", "2024010101", "24软件技术1班"});
        profiles.put("counselor01", new String[]{"女", "T2019007", ""});
        profiles.put("staff01", new String[]{"男", "S2018003", ""});
        profiles.put("admin", new String[]{"女", "A2015001", ""});

        for (Map.Entry<String, String[]> entry : profiles.entrySet()) {
            SysUser user = userMapper.selectOne(new LambdaQueryWrapper<SysUser>()
                    .eq(SysUser::getUsername, entry.getKey()));
            if (user == null) {
                continue;
            }
            boolean changed = false;
            if (isBlank(user.getGender())) {
                user.setGender(entry.getValue()[0]);
                changed = true;
            }
            if (isBlank(user.getStudentNo())) {
                user.setStudentNo(entry.getValue()[1]);
                changed = true;
            }
            if (isBlank(user.getClassName()) && !entry.getValue()[2].isBlank()) {
                user.setClassName(entry.getValue()[2]);
                changed = true;
            }
            if (changed) {
                userMapper.updateById(user);
                log.info("已补全用户资料 {}", entry.getKey());
            }
        }
    }

    private boolean isBlank(String value) {
        return value == null || value.isBlank();
    }

    private void migrateRoles() {
        for (SysUser user : userMapper.selectList(new LambdaQueryWrapper<>())) {
            String migrated = Roles.migrate(user.getRole());
            if (Roles.valid(migrated) && !migrated.equals(user.getRole())) {
                user.setRole(migrated);
                userMapper.updateById(user);
                log.info("角色迁移：{} {} → {}", user.getUsername(), user.getRole(), migrated);
            }
        }
    }

    private void seedUser(String username, String name, String dept, String role) {
        Long exists = userMapper.selectCount(new LambdaQueryWrapper<SysUser>()
                .eq(SysUser::getUsername, username));
        if (exists > 0) {
            return;
        }
        SysUser user = new SysUser();
        user.setUsername(username);
        user.setPassword(encoder.encode("123456"));
        user.setName(name);
        user.setDept(dept);
        user.setRole(role);
        user.setStatus("active");
        user.setRejectReason("");
        user.setCreatedAt(Times.now());
        user.setLastLoginAt("");
        userMapper.insert(user);
        log.info("已创建演示账号 {}（{}）", username, role);
    }

    // ==================== 事项模板 ====================

    private void seedServices() {
        int sort = 0;
        seedService("在读证明", "教务服务", "教务处",
                "开具在读证明，可用于实习、升学、签证等场景。",
                "提交后由辅导员审批，教务处 1 个工作日内开具电子证明，可在“我的事项”下载或到窗口领取。",
                "1 个工作日", "在读证明,证明,在读,开具证明", sort++,
                list(
                        field("purpose", "用途", "select", true,
                                List.of("实习", "升学", "签证", "其他"), "请选择用途"),
                        field("copies", "份数", "number", true, null, "1"),
                        field("remark", "备注", "textarea", false, null, "如需要英文版请注明")
                ),
                list(material("学生证照片", true, "需包含姓名与学号页")));

        seedService("成绩单打印", "教务服务", "教务处",
                "打印中英文成绩单，支持加盖教务处公章。",
                "审批通过后到教务处窗口领取，或选择邮寄（邮费自理）。",
                "1 个工作日", "成绩单,打印成绩,中英文成绩,盖章", sort++,
                list(
                        field("purpose", "用途", "select", true,
                                List.of("升学", "就业", "出国", "其他"), "请选择用途"),
                        field("language", "语言", "select", true,
                                List.of("中文", "中英文"), "请选择语言"),
                        field("copies", "份数", "number", true, null, "1")
                ),
                list());

        seedService("请假销假", "学工服务", "学生工作处",
                "病假、事假、公假申请与销假登记。",
                "请假 3 天以内由辅导员审批；3 天以上需学院复核。返校后请在系统中销假。",
                "1 个工作日", "请假,销假,病假,事假,公假", sort++,
                list(
                        field("type", "请假类型", "select", true,
                                List.of("病假", "事假", "公假"), "请选择类型"),
                        field("start", "开始日期", "date", true, null, ""),
                        field("end", "结束日期", "date", true, null, ""),
                        field("reason", "请假事由", "textarea", true, null, "请简要说明原因")
                ),
                list());

        seedService("奖助学金申请", "学工服务", "学生工作处",
                "国家奖学金、励志奖学金、助学金等集中申请。",
                "请先确认本人困难认定与成绩排名，材料不全会退回补充。",
                "3 个工作日", "奖学金,助学金,奖助,资助,困难认定", sort++,
                list(
                        field("award", "申请项目", "select", true,
                                List.of("国家奖学金", "国家励志奖学金", "国家助学金"), "请选择项目"),
                        field("academic_year", "学年", "text", true, null, "如 2026-2027"),
                        field("level", "困难等级", "select", false,
                                List.of("特别困难", "困难", "一般困难", "未认定"), "选填")
                ),
                list(material("成绩单照片", true, "需显示学年成绩与排名")));

        seedService("场地预约", "后勤服务", "后勤保障处",
                "教室、会议室、体育场馆等公共场地预约。",
                "预约需提前 1 天提交，活动类预约需附活动方案；通过后凭短信入场。",
                "1 个工作日", "场地,预约,教室,会议室,体育馆,场馆", sort++,
                list(
                        field("place", "场地类型", "select", true,
                                List.of("多媒体教室", "会议室", "体育馆", "报告厅"), "请选择场地"),
                        field("date", "使用日期", "date", true, null, ""),
                        field("slot", "使用时段", "select", true,
                                List.of("上午", "下午", "晚上", "全天"), "请选择时段"),
                        field("people", "人数", "number", true, null, "预计人数"),
                        field("purpose", "用途", "textarea", true, null, "请说明活动内容")
                ),
                list(material("活动方案", false, "活动类预约建议上传")));

        seedService("宿舍调换", "后勤服务", "学生公寓中心",
                "因健康、专业调整等原因申请调换宿舍。",
                "需先与现宿舍、目标宿舍同学协商一致，审批通过后到公寓中心办理。",
                "3 个工作日", "宿舍,调换,换宿舍,公寓", sort++,
                list(
                        field("current", "现宿舍", "text", true, null, "如 3 号楼 502"),
                        field("target", "目标宿舍", "text", true, null, "如 5 号楼 301"),
                        field("reason", "调换原因", "textarea", true, null, "请说明原因")
                ),
                list());

        seedService("档案借阅", "教务服务", "档案馆",
                "借阅学籍档案、成绩档案等，仅限本人办理。",
                "档案原件不外借，可申请复印并加盖档案证明章。",
                "2 个工作日", "档案,借阅,学籍档案,档案证明", sort++,
                list(
                        field("content", "借阅内容", "select", true,
                                List.of("学籍档案", "成绩档案", "毕业档案"), "请选择内容"),
                        field("purpose", "借阅用途", "textarea", true, null, "请说明用途")
                ),
                list(material("身份证照片", true, "仅用于身份核验")));

        seedService("校园卡补办", "校园卡服务", "校园卡中心",
                "校园卡遗失、损坏补办，原卡即时冻结。",
                "补办工本费 20 元，新卡 1 个工作日后到校园卡中心领取。",
                "1 个工作日", "校园卡,补办,挂失,饭卡,一卡通", sort++,
                list(
                        field("card_no", "原卡号", "text", false, null, "不记得可留空"),
                        field("reason", "补办原因", "select", true,
                                List.of("遗失", "损坏", "其他"), "请选择原因")
                ),
                list(material("身份证照片", true, "用于身份核验")));

        seedService("校园诉求建议", "综合服务", "党政办公室",
                "对校园管理、服务保障提出建议或投诉，全程可追踪。",
                "可选择匿名提交；实名提交会在办结后收到短信通知。",
                "5 个工作日", "诉求,建议,投诉,校长信箱,意见反馈", sort++,
                list(
                        field("type", "类型", "select", true,
                                List.of("建议", "投诉", "咨询", "表扬"), "请选择类型"),
                        field("title", "标题", "text", true, null, "一句话概括"),
                        field("content", "详细内容", "textarea", true, null, "请描述具体情况")
                ),
                list());
    }

    private void seedService(String name, String category, String department, String summary,
                             String description, String sla, String keywords, int sort,
                             List<Map<String, Object>> fields,
                             List<Map<String, Object>> materials) {
        ServiceItem item = new ServiceItem();
        item.setCode("SVC-" + String.format("%02d", sort + 1));
        item.setName(name);
        item.setCategory(category);
        item.setDepartment(department);
        item.setSummary(summary);
        item.setDescription(description);
        item.setFieldsJson(writeJson(fields));
        item.setMaterialsJson(writeJson(materials));
        item.setSla(sla);
        item.setKeywords(keywords);
        item.setSortNo(sort);
        item.setActive(1);
        item.setCreatedAt(Times.now());
        item.setUpdatedAt(Times.now());
        serviceMapper.insert(item);
    }

    private Map<String, Object> field(String key, String label, String type, boolean required,
                                      List<String> options, String placeholder) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("key", key);
        m.put("label", label);
        m.put("type", type);
        m.put("required", required);
        if (options != null) {
            m.put("options", options);
        }
        if (placeholder != null && !placeholder.isBlank()) {
            m.put("placeholder", placeholder);
        }
        return m;
    }

    private Map<String, Object> material(String label, boolean required, String desc) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("label", label);
        m.put("required", required);
        m.put("desc", desc);
        return m;
    }

    @SafeVarargs
    private final <T> List<T> list(T... items) {
        List<T> list = new ArrayList<>();
        for (T item : items) {
            list.add(item);
        }
        return list;
    }

    // ==================== 示例申请单 ====================

    private void seedApplications() {
        seedApp("SQ-DEMO-0001", "SVC-01", "在读证明", "教务服务", "教务处",
                "待审批", "", "",
                "{\"purpose\":\"实习\",\"copies\":\"2\",\"remark\":\"需要英文版\"}",
                "[{\"label\":\"学生证照片\",\"imagePath\":\"\",\"url\":\"\"}]");
        seedApp("SQ-DEMO-0002", "SVC-05", "场地预约", "后勤服务", "后勤保障处",
                "办理中", "王老师", "",
                "{\"place\":\"多媒体教室\",\"date\":\"2026-12-15\",\"slot\":\"下午\",\"people\":\"45\",\"purpose\":\"社团招新宣讲\"}",
                "[]");
        seedApp("SQ-DEMO-0003", "SVC-08", "校园卡补办", "校园卡服务", "校园卡中心",
                "已完成", "王老师", "新卡已制作完成，请到校园卡中心 3 号窗口领取。",
                "{\"card_no\":\"20260001\",\"reason\":\"遗失\"}",
                "[{\"label\":\"身份证照片\",\"imagePath\":\"\",\"url\":\"\"}]");
    }

    private void seedApp(String appNo, String code, String name, String category, String department,
                         String status, String handler, String result, String formJson,
                         String materialsJson) {
        if (applicationMapper.selectCount(new LambdaQueryWrapper<Application>()
                .eq(Application::getAppNo, appNo)) > 0) {
            return;
        }
        String now = Times.now();
        Application app = new Application();
        app.setAppNo(appNo);
        app.setServiceCode(code);
        app.setServiceName(name);
        app.setCategory(category);
        app.setDepartment(department);
        app.setOwnerId("student");
        app.setOwnerName("张同学");
        app.setOwnerDept("信息工程学院");
        app.setFormJson(formJson);
        app.setMaterialsJson(materialsJson);
        app.setStatus(status);
        app.setHandler(handler);
        app.setResult(result);
        app.setRejectReason("");
        app.setCreatedAt(now);
        app.setUpdatedAt(now);
        app.setCompletedAt("已完成".equals(status) ? now : "");
        applicationMapper.insert(app);

        writeLog(appNo, "", "待审批", "提交申请", "材料已提交，等待辅导员审批", "张同学");
        if (!"待审批".equals(status)) {
            writeLog(appNo, "待审批", "办理中", "审批通过", "已转交办事员办理", "李辅导员");
        }
        if ("已完成".equals(status)) {
            writeLog(appNo, "办理中", "已完成", "办结", result, "王老师");
        }
    }

    private void writeLog(String appNo, String from, String to, String action,
                          String note, String operator) {
        ApplicationLog log = new ApplicationLog();
        log.setAppNo(appNo);
        log.setFromStatus(from);
        log.setToStatus(to);
        log.setAction(action);
        log.setNote(note);
        log.setOperator(operator);
        log.setCreatedAt(Times.now());
        logMapper.insert(log);
    }

    private String writeJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (Exception e) {
            return "[]";
        }
    }
}
