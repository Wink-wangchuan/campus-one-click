package com.campus.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

/**
 * 登录审计：成功与失败都记录，管理员可在观测页查看
 */
@Data
@TableName("login_log")
public class LoginLog {

    @TableId(type = IdType.AUTO)
    private Long id;

    private String username;

    private String role;

    /** 1 成功 / 0 失败 */
    private Integer success;

    private String reason;

    private String ip;

    private String userAgent;

    private String createdAt;
}
