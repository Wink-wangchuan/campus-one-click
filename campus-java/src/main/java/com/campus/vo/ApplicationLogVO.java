package com.campus.vo;

import com.campus.entity.ApplicationLog;

/**
 * 申请单流转记录
 */
public record ApplicationLogVO(
        String fromStatus,
        String toStatus,
        String action,
        String note,
        String operator,
        String createdAt
) {
    public static ApplicationLogVO from(ApplicationLog log) {
        return new ApplicationLogVO(log.getFromStatus(), log.getToStatus(),
                log.getAction(), log.getNote(), log.getOperator(), log.getCreatedAt());
    }
}
