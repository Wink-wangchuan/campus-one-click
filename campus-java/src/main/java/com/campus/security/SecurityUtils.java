package com.campus.security;

import com.campus.common.ResultCode;
import com.campus.exception.BizException;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;

/**
 * 取当前登录用户的工具类
 */
public final class SecurityUtils {

    private SecurityUtils() {
    }

    public static LoginUser current() {
        LoginUser user = currentOrNull();
        if (user == null) {
            throw new BizException(ResultCode.UNAUTHORIZED);
        }
        return user;
    }

    public static LoginUser currentOrNull() {
        Authentication auth = SecurityContextHolder.getContext().getAuthentication();
        if (auth == null) {
            return null;
        }
        Object principal = auth.getPrincipal();
        return principal instanceof LoginUser lu ? lu : null;
    }
}
