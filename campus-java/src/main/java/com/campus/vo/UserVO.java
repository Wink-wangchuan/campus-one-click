package com.campus.vo;

import com.campus.entity.SysUser;

/** 对外可见的用户信息（绝不包含密码材料） */
public record UserVO(
        String username,
        String name,
        String dept,
        String role,
        String status,
        String rejectReason,
        String createdAt,
        String lastLoginAt,
        String avatar,
        String gender,
        String studentNo,
        String className
) {
    public static UserVO from(SysUser u) {
        return new UserVO(u.getUsername(), u.getName(), u.getDept(), u.getRole(),
                u.getStatus(), u.getRejectReason(), u.getCreatedAt(), u.getLastLoginAt(),
                u.getAvatar() == null ? "" : u.getAvatar(),
                u.getGender() == null ? "" : u.getGender(),
                u.getStudentNo() == null ? "" : u.getStudentNo(),
                u.getClassName() == null ? "" : u.getClassName());
    }
}
