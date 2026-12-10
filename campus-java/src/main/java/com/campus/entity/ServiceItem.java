package com.campus.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

/**
 * 事项模板：办事大厅中的一项服务
 */
@Data
@TableName("service_item")
public class ServiceItem {

    @TableId(type = IdType.AUTO)
    private Long id;

    private String code;

    private String name;

    /** 教务 / 学工 / 后勤 / 图书馆 / 校园卡 */
    private String category;

    private String department;

    private String summary;

    private String description;

    /** 表单字段定义 JSON 数组 */
    private String fieldsJson;

    /** 材料清单定义 JSON 数组 */
    private String materialsJson;

    private String sla;

    /** 智能匹配关键词，逗号分隔 */
    private String keywords;

    private Integer sortNo;

    private Integer active;

    private String createdAt;

    private String updatedAt;
}
