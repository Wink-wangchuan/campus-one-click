package com.campus.controller;

import com.campus.common.Result;
import com.campus.dto.ChangePasswordDTO;
import com.campus.dto.ForgotDTO;
import com.campus.dto.LoginDTO;
import com.campus.dto.RegisterDTO;
import com.campus.security.LoginUser;
import com.campus.security.SecurityUtils;
import com.campus.service.AuthService;
import com.campus.vo.LoginVO;
import com.campus.vo.UserVO;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 认证入口：登录、注册、忘记密码、当前身份、修改密码
 */
@RestController
@RequestMapping("/api/auth")
@RequiredArgsConstructor
public class AuthController {

    private final AuthService authService;

    @PostMapping("/login")
    public Result<LoginVO> login(@Valid @RequestBody LoginDTO dto, HttpServletRequest request) {
        LoginVO vo = authService.login(dto, clientIp(request), request.getHeader("User-Agent"));
        return Result.success("登录成功", vo);
    }

    @PostMapping("/register")
    public Result<Void> register(@Valid @RequestBody RegisterDTO dto, HttpServletRequest request) {
        String message = authService.register(dto, clientIp(request));
        return Result.success(message, null);
    }

    @PostMapping("/forgot")
    public Result<Void> forgot(@Valid @RequestBody ForgotDTO dto, HttpServletRequest request) {
        String message = authService.forgot(dto, clientIp(request));
        return Result.success(message, null);
    }

    @GetMapping("/me")
    public Result<Map<String, Object>> me() {
        LoginUser user = SecurityUtils.current();
        Map<String, Object> data = new LinkedHashMap<>();
        var dbUser = authService.findByUsername(user.username());
        data.put("user", dbUser != null
                ? UserVO.from(dbUser)
                : new UserVO(user.username(), user.name(), user.dept(), user.role(),
                        "active", "", "", "", "", "", "", ""));
        data.put("permissions", user.permissions());
        return Result.success(data);
    }

    @PostMapping("/password")
    public Result<Void> changePassword(@Valid @RequestBody ChangePasswordDTO dto) {
        authService.changePassword(SecurityUtils.current(), dto);
        return Result.success("密码已修改", null);
    }

    @PostMapping("/logout")
    public Result<Void> logout() {
        // 无状态 JWT：客户端丢弃令牌即可；这里保留接口方便前端统一调用
        return Result.success("已退出登录", null);
    }

    /** 从反向代理头或直连地址取客户端 IP（审计用） */
    static String clientIp(HttpServletRequest request) {
        String forwarded = request.getHeader("X-Forwarded-For");
        if (forwarded != null && !forwarded.isBlank()) {
            return forwarded.split(",")[0].trim();
        }
        String realIp = request.getHeader("X-Real-IP");
        if (realIp != null && !realIp.isBlank()) {
            return realIp.trim();
        }
        return request.getRemoteAddr();
    }
}
