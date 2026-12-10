package com.campus.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.campus.common.Times;
import com.campus.entity.AccountRequest;
import com.campus.entity.LoginLog;
import com.campus.entity.SysUser;
import com.campus.exception.BizException;
import com.campus.mapper.AccountRequestMapper;
import com.campus.mapper.LoginLogMapper;
import com.campus.mapper.SysUserMapper;
import com.campus.security.LoginUser;
import com.campus.security.Roles;
import com.campus.vo.UserVO;
import lombok.RequiredArgsConstructor;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 管理员：账号审批、角色分配、忘记密码处理、登录审计
 */
@Service
@RequiredArgsConstructor
public class UserAdminService {

    private final SysUserMapper userMapper;
    private final AccountRequestMapper requestMapper;
    private final LoginLogMapper loginLogMapper;
    private final AuthService authService;
    private final PasswordEncoder encoder;

    public List<UserVO> listUsers(String status) {
        LambdaQueryWrapper<SysUser> qw = new LambdaQueryWrapper<>();
        if (status != null && !status.isBlank()) {
            qw.eq(SysUser::getStatus, status);
        }
        qw.orderByAsc(SysUser::getStatus).orderByDesc(SysUser::getId);
        return userMapper.selectList(qw).stream().map(UserVO::from).toList();
    }

    /** 审批通过：分配角色 + 激活账号 */
    public void approve(String username, String role) {
        SysUser user = requireUser(username);
        if (!Roles.valid(role)) {
            throw new BizException("角色只能是 学生/辅导员/办事员/管理员");
        }
        user.setRole(role);
        user.setStatus("active");
        user.setRejectReason("");
        userMapper.updateById(user);
    }

    public void changeRole(String username, String role) {
        SysUser user = requireUser(username);
        if (!Roles.valid(role)) {
            throw new BizException("角色只能是 学生/辅导员/办事员/管理员");
        }
        user.setRole(role);
        userMapper.updateById(user);
    }

    public void reject(String username, String reason) {
        SysUser user = requireUser(username);
        user.setStatus("rejected");
        user.setRejectReason(reason == null || reason.isBlank() ? "管理员驳回了注册申请" : reason.trim());
        userMapper.updateById(user);
    }

    public List<AccountRequest> listPendingRequests() {
        return requestMapper.selectList(new LambdaQueryWrapper<AccountRequest>()
                .eq(AccountRequest::getStatus, "pending")
                .orderByDesc(AccountRequest::getId));
    }

    /**
     * 处理忘记密码申请：重置 → 生成临时密码并返回；驳回 → 仅标记
     */
    public Map<String, Object> resolveRequest(Long id, String action, LoginUser actor) {
        AccountRequest req = requestMapper.selectById(id);
        if (req == null || !"pending".equals(req.getStatus())) {
            throw new BizException("申请不存在或已处理");
        }
        if ("reject".equals(action)) {
            req.setStatus("rejected");
            req.setHandledBy(actor.username());
            req.setHandledAt(Times.now());
            requestMapper.updateById(req);
            return Map.of("ok", true);
        }
        if (!"reset".equals(action)) {
            throw new BizException("action 只能是 reset 或 reject");
        }
        SysUser user = authService.findByUsername(req.getUsername());
        if (user == null) {
            throw new BizException("账号不存在");
        }
        String password = AuthService.tempPassword();
        user.setPassword(encoder.encode(password));
        userMapper.updateById(user);
        req.setStatus("done");
        req.setHandledBy(actor.username());
        req.setHandledAt(Times.now());
        requestMapper.updateById(req);

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("ok", true);
        result.put("username", user.getUsername());
        result.put("password", password);
        return result;
    }

    public List<Map<String, Object>> loginEvents(int limit) {
        List<LoginLog> logs = loginLogMapper.selectList(new LambdaQueryWrapper<LoginLog>()
                .orderByDesc(LoginLog::getId)
                .last("limit " + Math.min(Math.max(limit, 1), 100)));
        return logs.stream().map(l -> {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("username", l.getUsername());
            m.put("role", l.getRole());
            m.put("success", l.getSuccess() != null && l.getSuccess() == 1);
            m.put("reason", l.getReason());
            m.put("ip", l.getIp());
            m.put("created_at", l.getCreatedAt());
            return m;
        }).toList();
    }

    private SysUser requireUser(String username) {
        SysUser user = authService.findByUsername(username);
        if (user == null) {
            throw new BizException("账号不存在");
        }
        return user;
    }
}
