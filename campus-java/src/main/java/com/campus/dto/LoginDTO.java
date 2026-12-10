package com.campus.dto;

import jakarta.validation.constraints.NotBlank;

/** 登录请求 */
public record LoginDTO(
        @NotBlank(message = "请输入账号") String username,
        @NotBlank(message = "请输入密码") String password
) {
}
