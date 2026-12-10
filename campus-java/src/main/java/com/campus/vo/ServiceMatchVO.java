package com.campus.vo;

/**
 * 智能匹配结果：事项 + 匹配分
 */
public record ServiceMatchVO(ServiceItemVO service, int score) {
}
