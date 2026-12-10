package com.campus.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** 修改自己的密码 */
public record ChangePasswordDTO(
        @NotBlank(message = "请输入原密码") String oldPassword,
        @NotBlank(message = "请输入新密码")
        @Size(min = 6, max = 64, message = "新密码需为 6-64 位")
        String newPassword
) {
}
