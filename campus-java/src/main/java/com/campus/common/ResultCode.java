package com.campus.common;

import lombok.Getter;

/**
 * 统一返回状态码（与 LabWise 的约定一致：200 表示业务成功）
 */
@Getter
public enum ResultCode {

    SUCCESS(200, "操作成功"),
    ERROR(500, "操作失败"),
    PARAM_ERROR(40000, "参数校验失败"),

    UNAUTHORIZED(40100, "未登录或登录已过期"),
    LOGIN_FAILED(40101, "账号或密码错误"),
    ACCOUNT_PENDING(40103, "账号待管理员审批，暂无法登录"),
    ACCOUNT_REJECTED(40108, "账号注册未通过审批，请联系管理员"),
    LOGIN_LOCKED(40107, "登录失败次数过多，请 5 分钟后再试"),
    FORBIDDEN(40300, "无权限访问该资源"),

    NOT_FOUND(40400, "数据不存在"),

    BUSINESS_ERROR(50000, "业务处理失败"),
    SYSTEM_ERROR(50050, "系统内部异常"),
    AI_UPSTREAM_ERROR(50502, "AI 服务暂时不可用，请稍后重试");

    private final int code;
    private final String message;

    ResultCode(int code, String message) {
        this.code = code;
        this.message = message;
    }
}
