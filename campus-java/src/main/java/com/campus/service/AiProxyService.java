package com.campus.service;

import com.campus.common.ResultCode;
import com.campus.exception.BizException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Service;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Map;

/**
 * AI 引擎代理
 *
 * <p>Python 侧只监听内网回环地址，用内部令牌放行（不暴露给浏览器）。
 * 浏览器只认 Java 的 JWT，所有 AI 能力（问答、拍照识别、知识库、资格判定、
 * 观测与评测）都经这里转发，业务权限仍然由 Java 统一把关。</p>
 */
@Service
public class AiProxyService {

    private final HttpClient client = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(5))
            .build();

    private final ObjectMapper objectMapper;
    private final String baseUrl;
    private final String token;
    private final int timeoutSeconds;
    private final int chatTimeoutSeconds;

    public AiProxyService(ObjectMapper objectMapper,
                          @Value("${campus.ai.base-url}") String baseUrl,
                          @Value("${campus.ai.token}") String token,
                          @Value("${campus.ai.timeout-seconds:120}") int timeoutSeconds,
                          @Value("${campus.ai.chat-timeout-seconds:250}") int chatTimeoutSeconds) {
        this.objectMapper = objectMapper;
        this.baseUrl = baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
        this.token = token;
        this.timeoutSeconds = timeoutSeconds;
        this.chatTimeoutSeconds = chatTimeoutSeconds;
    }

    public ResponseEntity<byte[]> forward(String method, String pathAndQuery, byte[] body,
                                          boolean disableTicket) {
        return forward(method, pathAndQuery, body, disableTicket, null);
    }

    /**
     * @param actor 需要按"终端用户"判权的请求（如报修照片）带上 "账号|角色"，
     *              Python 侧据此做 owner 校验；为空则沿用内部管理员身份。
     */
    public ResponseEntity<byte[]> forward(String method, String pathAndQuery, byte[] body,
                                          boolean disableTicket, String actor) {
        try {
            byte[] payload = body == null ? new byte[0] : body;
            if (disableTicket && payload.length > 0) {
                payload = injectNoTicket(payload);
            }
            HttpRequest.Builder builder = HttpRequest.newBuilder(URI.create(baseUrl + pathAndQuery))
                    .timeout(Duration.ofSeconds("/api/chat".equals(pathAndQuery.split("\\?", 2)[0])
                            ? chatTimeoutSeconds : timeoutSeconds))
                    .header("X-Campus-Internal", token)
                    .header("Content-Type", "application/json; charset=utf-8");
            if (actor != null && !actor.isBlank()) {
                builder.header("X-Campus-Actor", actor);
            }
            if ("GET".equalsIgnoreCase(method)) {
                builder.GET();
            } else if ("POST".equalsIgnoreCase(method)) {
                builder.POST(HttpRequest.BodyPublishers.ofByteArray(payload));
            } else {
                builder.method(method.toUpperCase(),
                        HttpRequest.BodyPublishers.ofByteArray(payload));
            }
            HttpResponse<byte[]> resp = client.send(builder.build(),
                    HttpResponse.BodyHandlers.ofByteArray());
            MediaType type = resp.headers().firstValue("Content-Type")
                    .map(ct -> {
                        try {
                            return MediaType.parseMediaType(ct);
                        } catch (Exception e) {
                            return MediaType.APPLICATION_JSON;
                        }
                    })
                    .orElse(MediaType.APPLICATION_JSON);
            return ResponseEntity.status(resp.statusCode()).contentType(type).body(resp.body());
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new BizException(ResultCode.AI_UPSTREAM_ERROR);
        } catch (Exception e) {
            throw new BizException(ResultCode.AI_UPSTREAM_ERROR,
                    "AI 服务暂时不可用，请确认智能体引擎已启动");
        }
    }

    /** 健康检查：Java → Python 是否可达 */
    public Map<String, Object> ping() {
        try {
            HttpRequest request = HttpRequest.newBuilder(URI.create(baseUrl + "/api/health"))
                    .timeout(Duration.ofSeconds(3))
                    .header("X-Campus-Internal", token)
                    .GET()
                    .build();
            HttpResponse<String> resp = client.send(request,
                    HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            boolean up = resp.statusCode() == 200;
            return Map.of("up", up, "status", resp.statusCode());
        } catch (Exception e) {
            return Map.of("up", false, "status", 0);
        }
    }

    /** 对话接口在 Java 侧统一打上 no_ticket：建单只走报修页，避免两套工单表产生分歧 */
    private byte[] injectNoTicket(byte[] payload) {
        try {
            var node = objectMapper.readTree(payload);
            if (node instanceof ObjectNode obj) {
                obj.put("no_ticket", true);
                return objectMapper.writeValueAsBytes(obj);
            }
            return payload;
        } catch (Exception e) {
            return payload;
        }
    }
}
