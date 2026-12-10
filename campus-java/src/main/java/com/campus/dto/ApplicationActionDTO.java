package com.campus.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/**
 * 事项流转动作
 *
 * <p>action 取值：approve（审批通过）/ reject（审批驳回）/
 * complete（办结）/ return（办理退回）/ cancel（申请人撤销）。</p>
 */
public record ApplicationActionDTO(
        @NotBlank(message = "请指定操作")
        String action,
        @Size(max = 500, message = "说明最多 500 个字符")
        String note
) {
}
