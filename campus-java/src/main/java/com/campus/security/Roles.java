package com.campus.security;

import java.util.List;
import java.util.Set;

/**
 * 角色与权限点（校园办事通 · 一句话办事）
 *
 * <p>四类角色：学生发起事项、辅导员审批、办事员办理、管理员治理。
 * 页面藏按钮只是界面礼貌，真正的越权拦截必须落在服务端：
 * 每个接口校验权限点。</p>
 */
public final class Roles {

    public static final String STUDENT = "学生";
    public static final String COUNSELOR = "辅导员";
    public static final String STAFF = "办事员";
    public static final String ADMIN = "管理员";

    public static final Set<String> ALL = Set.of(STUDENT, COUNSELOR, STAFF, ADMIN);

    /** 查看全校事项 */
    public static final String APP_VIEW_ALL = "application:viewall";
    /** 审批（通过 / 驳回） */
    public static final String APP_APPROVE = "application:approve";
    /** 办理（办结 / 退回） */
    public static final String APP_HANDLE = "application:handle";
    /** 账号审批与角色分配 */
    public static final String USER_MANAGE = "user:manage";
    /** 观测与评估 */
    public static final String OPS_VIEW = "ops:view";

    private static final List<String> STUDENT_PERMS = List.of();
    private static final List<String> COUNSELOR_PERMS = List.of(APP_VIEW_ALL, APP_APPROVE);
    private static final List<String> STAFF_PERMS = List.of(APP_VIEW_ALL, APP_HANDLE);
    private static final List<String> ADMIN_PERMS = List.of(
            APP_VIEW_ALL, APP_APPROVE, APP_HANDLE, USER_MANAGE, OPS_VIEW);

    private Roles() {
    }

    public static boolean valid(String role) {
        return role != null && ALL.contains(role);
    }

    public static List<String> permissions(String role) {
        return switch (role == null ? "" : role) {
            case COUNSELOR -> COUNSELOR_PERMS;
            case STAFF -> STAFF_PERMS;
            case ADMIN -> ADMIN_PERMS;
            default -> STUDENT_PERMS;
        };
    }

    /** Spring Security 角色代码 */
    public static String code(String role) {
        return switch (role == null ? "" : role) {
            case COUNSELOR -> "COUNSELOR";
            case STAFF -> "STAFF";
            case ADMIN -> "ADMIN";
            default -> "STUDENT";
        };
    }

    /** 旧角色迁移：教师 → 辅导员，维修工 → 办事员 */
    public static String migrate(String oldRole) {
        if (oldRole == null) {
            return STUDENT;
        }
        return switch (oldRole) {
            case "教师" -> COUNSELOR;
            case "维修工" -> STAFF;
            default -> oldRole;
        };
    }
}
