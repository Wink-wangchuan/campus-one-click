package com.campus.controller;

import com.campus.common.Result;
import com.campus.common.Times;
import com.campus.security.SecurityUtils;
import com.campus.service.AiProxyService;
import com.campus.service.ApplicationService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 数据概览与健康检查（按角色返回不同口径）
 */
@RestController
@RequiredArgsConstructor
public class StatsController {

    private final ApplicationService applicationService;
    private final AiProxyService aiProxyService;

    @GetMapping("/api/stats")
    public Result<Map<String, Object>> stats() {
        Map<String, Object> data = new LinkedHashMap<>(
                applicationService.stats(SecurityUtils.current()));
        data.put("ai", aiProxyService.ping());
        return Result.success(data);
    }

    @GetMapping("/api/health")
    public Result<Map<String, Object>> health() {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("status", "ok");
        data.put("service", "校园办事通 · 一句话办事");
        data.put("time", Times.now());
        data.put("ai", aiProxyService.ping());
        return Result.success(data);
    }
}
