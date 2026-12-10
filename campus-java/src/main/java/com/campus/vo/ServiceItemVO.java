package com.campus.vo;

import java.util.List;
import java.util.Map;

/**
 * 事项模板（办事大厅卡片）
 */
public record ServiceItemVO(
        String code,
        String name,
        String category,
        String department,
        String summary,
        String description,
        String sla,
        List<String> keywords,
        List<Map<String, Object>> fields,
        List<Map<String, Object>> materials
) {
}
