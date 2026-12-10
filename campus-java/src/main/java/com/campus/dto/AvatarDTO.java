package com.campus.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** 头像上传：前端传 data URL 或纯 base64 */
public record AvatarDTO(
        @NotBlank(message = "请选择头像图片")
        @Size(max = 8_000_000, message = "头像图片过大，请控制在 5 MB 以内")
        String dataB64
) {
}
