package com.campus.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

/**
 * 系统用户（四类角色：学生 / 辅导员 / 办事员 / 管理员）
 */
@Data
@TableName("sys_user")
public class SysUser {

    @TableId(type = IdType.AUTO)
    private Long id;

    private String username;

    /** BCrypt 密文，任何接口都不得返回该字段 */
    private String password;

    private String name;

    private String dept;

    private String role;

    /** pending（待审批）/ active（正常）/ rejected（已驳回） */
    private String status;

    private String rejectReason;

    private String createdAt;

    private String lastLoginAt;
}
