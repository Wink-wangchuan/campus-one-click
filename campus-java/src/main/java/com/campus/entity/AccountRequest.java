package com.campus.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

/**
 * 账号申请（目前用于「忘记密码」：管理员重置后把临时密码告知本人）
 */
@Data
@TableName("account_request")
public class AccountRequest {

    @TableId(type = IdType.AUTO)
    private Long id;

    private String username;

    /** reset */
    private String type;

    private String note;

    /** pending / done / rejected */
    private String status;

    private String createdAt;

    private String handledBy;

    private String handledAt;
}
