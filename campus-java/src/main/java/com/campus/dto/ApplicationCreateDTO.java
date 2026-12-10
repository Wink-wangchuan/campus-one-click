package com.campus.dto;

import jakarta.validation.constraints.NotBlank;

import java.util.List;
import java.util.Map;

/**
 * 发起事项申请
 *
 * @param serviceCode 事项模板编码
 * @param form        动态表单内容（key → value）
 * @param materials   已上传的材料（label + 图片文件名）
 */
public record ApplicationCreateDTO(
        @NotBlank(message = "请选择要办理的事项")
        String serviceCode,
        Map<String, String> form,
        List<Material> materials
) {
    public record Material(String label, String imagePath) {
    }
}
