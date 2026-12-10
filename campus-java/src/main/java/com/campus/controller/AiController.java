package com.campus.controller;

import com.campus.security.SecurityUtils;
import com.campus.service.AiProxyService;
import com.campus.service.ApplicationService;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.io.IOException;
import java.util.Set;

/**
 * AI 能力透明代理：/api/ai/** → Python 智能体引擎（内部令牌）
 *
 * <p>前端不直接接触 Python 端口，也不需要知道 Python 的鉴权方式。</p>
 */
@RestController
@RequestMapping("/api/ai")
@RequiredArgsConstructor
public class AiController {

    private final AiProxyService aiProxyService;
    private final ApplicationService applicationService;

    /** Python 侧仅管理员可见的观测类接口：Java 端必须再挡一次 */
    private static final Set<String> ADMIN_PATHS = Set.of(
            "/api/traces", "/api/metrics", "/api/eval/runs", "/api/decisions",
            "/api/uploads", "/api/health", "/api/sessions", "/api/login_events"
    );

    @RequestMapping("/**")
    public ResponseEntity<byte[]> proxy(HttpServletRequest request) throws IOException {
        // /api/ai/chat → Python 的 /api/chat
        String path = "/api" + request.getRequestURI().substring("/api/ai".length());
        if ("/api".equals(path)) {
            path = "/api/health";
        }
        boolean adminOnly = ADMIN_PATHS.contains(path)
                || ("/api/eval".equals(path) && "POST".equalsIgnoreCase(request.getMethod()));
        if (adminOnly && !SecurityUtils.current().can("ops:view")) {
            throw new org.springframework.security.access.AccessDeniedException("需要管理员身份");
        }

        // 材料照片：Python 的实际路径是 /uploads/<name>，Java 对外是 /api/ai/uploads/<name>
        if (path.startsWith("/api/uploads/")) {
            String filename = path.substring("/api/uploads/".length());
            if (!applicationService.canReadImage(filename, SecurityUtils.current())) {
                throw new org.springframework.security.access.AccessDeniedException("无权查看该材料");
            }
            path = "/uploads/" + filename;
        }
        String query = request.getQueryString();
        String target = query == null ? path : path + "?" + query;
        byte[] body = request.getInputStream().readAllBytes();
        boolean disableTicket = "/api/chat".equals(path);
        return aiProxyService.forward(request.getMethod(), target, body, disableTicket);
    }
}
