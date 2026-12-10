package com.campus.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.campus.common.ResultCode;
import com.campus.common.Times;
import com.campus.dto.ChangePasswordDTO;
import com.campus.dto.ForgotDTO;
import com.campus.dto.LoginDTO;
import com.campus.dto.RegisterDTO;
import com.campus.entity.AccountRequest;
import com.campus.entity.LoginLog;
import com.campus.entity.SysUser;
import com.campus.exception.BizException;
import com.campus.mapper.AccountRequestMapper;
import com.campus.mapper.LoginLogMapper;
import com.campus.mapper.SysUserMapper;
import com.campus.security.JwtUtil;
import com.campus.security.LoginUser;
import com.campus.security.Roles;
import com.campus.vo.LoginVO;
import com.campus.vo.UserVO;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 登录 / 注册 / 忘记密码 / 修改密码
 *
 * <p>注册后账号为 pending，必须由管理员审批并分配角色才能登录；
 * 登录失败 5 次锁定 5 分钟，成功与失败都写审计表。</p>
 */
@Service
@RequiredArgsConstructor
public class AuthService {

    private static final int MAX_FAILS = 5;
    private static final long LOCK_MILLIS = 5 * 60 * 1000L;
    private static final int REGISTER_LIMIT = 5;      // 每 IP 每小时
    private static final int FORGOT_LIMIT = 10;
    private static final long WINDOW_MILLIS = 3600_000L;

    private final SysUserMapper userMapper;
    private final AccountRequestMapper requestMapper;
    private final LoginLogMapper loginLogMapper;
    private final PasswordEncoder encoder;
    private final JwtUtil jwtUtil;

    /** 账号 → [失败次数, 首次失败时间] */
    private final Map<String, long[]> failState = new ConcurrentHashMap<>();
    /** 限流桶：bucket|ip → 时间戳队列 */
    private final Map<String, Deque<Long>> rateBuckets = new ConcurrentHashMap<>();

    // ==================== 登录 ====================

    public LoginVO login(LoginDTO dto, String ip, String userAgent) {
        String username = dto.username().trim();
        if (locked(username)) {
            throw new BizException(ResultCode.LOGIN_LOCKED);
        }
        SysUser user = findByUsername(username);
        if (user == null) {
            audit(username, "", false, "账号不存在", ip, userAgent);
            throw new BizException(ResultCode.LOGIN_FAILED);
        }
        if ("pending".equals(user.getStatus())) {
            audit(username, user.getRole(), false, "待审批", ip, userAgent);
            throw new BizException(ResultCode.ACCOUNT_PENDING);
        }
        if ("rejected".equals(user.getStatus())) {
            audit(username, user.getRole(), false, "已驳回", ip, userAgent);
            throw new BizException(ResultCode.ACCOUNT_REJECTED);
        }
        if (!encoder.matches(dto.password(), user.getPassword())) {
            int count = recordFail(username);
            audit(username, user.getRole(), false, "密码错误（第 " + count + " 次）", ip, userAgent);
            if (count >= MAX_FAILS) {
                throw new BizException(ResultCode.LOGIN_LOCKED);
            }
            throw new BizException(ResultCode.LOGIN_FAILED);
        }
        failState.remove(username);
        String now = Times.now();
        user.setLastLoginAt(now);
        userMapper.updateById(user);
        audit(username, user.getRole(), true, "", ip, userAgent);
        String token = jwtUtil.generate(username);
        return new LoginVO(token, UserVO.from(user));
    }

    private boolean locked(String username) {
        long[] rec = failState.get(username);
        if (rec == null) {
            return false;
        }
        if (System.currentTimeMillis() - rec[1] > LOCK_MILLIS) {
            failState.remove(username);
            return false;
        }
        return rec[0] >= MAX_FAILS;
    }

    private int recordFail(String username) {
        long now = System.currentTimeMillis();
        long[] rec = failState.compute(username, (k, old) -> {
            if (old == null || now - old[1] > LOCK_MILLIS) {
                return new long[]{1, now};
            }
            return new long[]{old[0] + 1, old[1]};
        });
        return (int) rec[0];
    }

    // ==================== 注册 ====================

    public String register(RegisterDTO dto, String ip) {
        if (!allow("register", ip, REGISTER_LIMIT)) {
            throw new BizException("注册过于频繁，请稍后再试");
        }
        String username = dto.username().trim();
        if (findByUsername(username) != null) {
            throw new BizException("该账号已存在，请直接登录或联系管理员");
        }
        SysUser user = new SysUser();
        user.setUsername(username);
        user.setPassword(encoder.encode(dto.password()));
        user.setName(dto.name().trim());
        user.setDept(dto.dept() == null ? "" : dto.dept().trim());
        user.setRole(Roles.STUDENT);
        user.setStatus("pending");
        user.setRejectReason("");
        user.setCreatedAt(Times.now());
        user.setLastLoginAt("");
        try {
            userMapper.insert(user);
        } catch (DuplicateKeyException e) {
            throw new BizException("该账号已存在，请直接登录或联系管理员");
        }
        return "注册成功，请等待管理员审批并分配角色；审批通过后即可登录。";
    }

    // ==================== 忘记密码 ====================

    public String forgot(ForgotDTO dto, String ip) {
        if (!allow("forgot", ip, FORGOT_LIMIT)) {
            throw new BizException("提交过于频繁，请稍后再试");
        }
        String username = dto.username().trim();
        SysUser user = findByUsername(username);
        // 无论账号是否存在，返回同一句话：避免被用来枚举账号
        if (user != null && "active".equals(user.getStatus()) && !hasPendingReset(username)) {
            AccountRequest req = new AccountRequest();
            req.setUsername(username);
            req.setType("reset");
            req.setNote(dto.note() == null ? "" : dto.note().trim());
            req.setStatus("pending");
            req.setCreatedAt(Times.now());
            req.setHandledBy("");
            req.setHandledAt("");
            requestMapper.insert(req);
        }
        return "如果账号存在，重置申请已提交，请联系管理员处理。";
    }

    private boolean hasPendingReset(String username) {
        return requestMapper.selectCount(new LambdaQueryWrapper<AccountRequest>()
                .eq(AccountRequest::getUsername, username)
                .eq(AccountRequest::getType, "reset")
                .eq(AccountRequest::getStatus, "pending")) > 0;
    }

    // ==================== 修改密码 ====================

    public void changePassword(LoginUser loginUser, ChangePasswordDTO dto) {
        SysUser user = findByUsername(loginUser.username());
        if (user == null || !encoder.matches(dto.oldPassword(), user.getPassword())) {
            throw new BizException("原密码不正确");
        }
        user.setPassword(encoder.encode(dto.newPassword()));
        userMapper.updateById(user);
    }

    // ==================== 工具 ====================

    public SysUser findByUsername(String username) {
        if (username == null || username.isBlank()) {
            return null;
        }
        return userMapper.selectOne(new LambdaQueryWrapper<SysUser>()
                .eq(SysUser::getUsername, username.trim()));
    }

    public void audit(String username, String role, boolean success, String reason,
                      String ip, String userAgent) {
        LoginLog log = new LoginLog();
        log.setUsername(username);
        log.setRole(role == null ? "" : role);
        log.setSuccess(success ? 1 : 0);
        log.setReason(reason == null ? "" : reason);
        log.setIp(ip == null ? "" : ip);
        log.setUserAgent(truncate(userAgent, 180));
        log.setCreatedAt(Times.now());
        loginLogMapper.insert(log);
    }

    private boolean allow(String bucket, String ip, int limit) {
        String key = bucket + "|" + (ip == null ? "-" : ip);
        long now = System.currentTimeMillis();
        Deque<Long> hits = rateBuckets.computeIfAbsent(key, k -> new ArrayDeque<>());
        synchronized (hits) {
            while (!hits.isEmpty() && now - hits.peekFirst() > WINDOW_MILLIS) {
                hits.pollFirst();
            }
            if (hits.size() >= limit) {
                return false;
            }
            hits.addLast(now);
            return true;
        }
    }

    private static String truncate(String s, int max) {
        if (s == null) {
            return "";
        }
        return s.length() <= max ? s : s.substring(0, max);
    }

    /** 生成可读的临时密码（避免 0/O、1/l 等易混字符） */
    public static String tempPassword() {
        String alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789";
        java.security.SecureRandom random = new java.security.SecureRandom();
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 10; i++) {
            sb.append(alphabet.charAt(random.nextInt(alphabet.length())));
        }
        return sb.toString();
    }
}
