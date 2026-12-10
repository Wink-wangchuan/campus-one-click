package com.campus.security;

import java.util.List;

/**
 * 当前登录用户（只保留界面与鉴权需要的字段，绝不含密码材料）
 */
public record LoginUser(Long id, String username, String name, String role, String dept) {

    public boolean can(String permission) {
        return Roles.permissions(role).contains(permission);
    }

    public List<String> permissions() {
        return Roles.permissions(role);
    }
}
