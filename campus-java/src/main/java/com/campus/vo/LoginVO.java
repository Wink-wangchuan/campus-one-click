package com.campus.vo;

/** 登录结果：JWT + 当前用户 */
public record LoginVO(String token, UserVO user) {
}
