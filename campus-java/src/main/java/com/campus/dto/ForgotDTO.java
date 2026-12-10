package com.campus.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** 忘记密码：只登记申请，不泄露账号是否存在 */
public record ForgotDTO(
        @NotBlank(message = "请填写账号") String username,
        @Size(max = 300, message = "备注最多 300 个字符") String note
) {
}
