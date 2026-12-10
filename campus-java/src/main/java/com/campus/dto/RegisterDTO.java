package com.campus.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/** 公开注册：账号先进入待审批状态，管理员分配角色后才能登录 */
public record RegisterDTO(
        @NotBlank(message = "请填写账号")
        @Pattern(regexp = "[A-Za-z0-9_.\\-]{4,32}", message = "账号需为 4-32 位字母、数字、下划线或点")
        String username,

        @NotBlank(message = "请填写姓名")
        @Size(max = 40, message = "姓名最多 40 个字符")
        String name,

        @Size(max = 80, message = "部门最多 80 个字符")
        String dept,

        @NotBlank(message = "请填写密码")
        @Size(min = 6, max = 64, message = "密码需为 6-64 位")
        String password
) {
}
