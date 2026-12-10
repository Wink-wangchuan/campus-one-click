package com.campus.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

/**
 * 申请单流转日志
 */
@Data
@TableName("application_log")
public class ApplicationLog {

    @TableId(type = IdType.AUTO)
    private Long id;

    private String appNo;

    private String fromStatus;

    private String toStatus;

    private String action;

    private String note;

    private String operator;

    private String createdAt;
}
