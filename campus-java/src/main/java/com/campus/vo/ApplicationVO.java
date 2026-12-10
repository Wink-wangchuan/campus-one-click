package com.campus.vo;

import java.util.List;
import java.util.Map;

/**
 * 申请单详情 / 列表项
 */
public record ApplicationVO(
        String appNo,
        String serviceCode,
        String serviceName,
        String category,
        String department,
        String ownerName,
        String ownerDept,
        String status,
        String handler,
        String result,
        String rejectReason,
        Map<String, Object> form,
        List<Map<String, Object>> materials,
        String createdAt,
        String updatedAt,
        String completedAt,
        List<String> actions,
        List<ApplicationLogVO> logs
) {
}
