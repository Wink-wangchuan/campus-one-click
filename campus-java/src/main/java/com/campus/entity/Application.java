package com.campus.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

/**
 * 申请单：学生发起的一次办事
 */
@Data
@TableName("application")
public class Application {

    @TableId(type = IdType.AUTO)
    private Long id;

    private String appNo;

    private String serviceCode;

    private String serviceName;

    private String category;

    private String department;

    private String ownerId;

    private String ownerName;

    private String ownerDept;

    /** 表单填写内容 JSON 对象 */
    private String formJson;

    /** 材料列表 JSON 数组：[{label,imagePath}] */
    private String materialsJson;

    /** 待审批 / 办理中 / 已完成 / 已驳回 / 已撤销 */
    private String status;

    private String handler;

    private String result;

    private String rejectReason;

    private String createdAt;

    private String updatedAt;

    private String completedAt;
}
