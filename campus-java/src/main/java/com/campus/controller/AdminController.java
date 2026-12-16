package com.campus.controller;

import com.campus.common.Result;
import com.campus.entity.AccountRequest;
import com.campus.security.LoginUser;
import com.campus.security.Roles;
import com.campus.security.SecurityUtils;
import com.campus.service.UserAdminService;
import com.campus.vo.UserVO;
import lombok.RequiredArgsConstructor;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.time.LocalDate;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * 管理员：账号审批、角色分配、忘记密码处理、登录审计
 */
@RestController
@RequestMapping("/api/admin")
@RequiredArgsConstructor
@PreAuthorize("hasAuthority('user:manage')")
public class AdminController {

    private final UserAdminService userAdminService;
    private final JdbcTemplate db;

    @GetMapping("/efficiency")
    public Result<Map<String,Object>> efficiency() {
        LocalDate today = LocalDate.now();
        var rows = db.queryForList("""
                WITH records AS (
                  SELECT substr(created_at,1,10) AS day, status,
                    CASE WHEN app_no LIKE 'SQ-DEMO-%' OR owner_id IN ('student','admin','staff01','counselor01')
                         THEN 1 ELSE 0 END AS demo,
                    CASE WHEN status='已完成' AND completed_at>=created_at
                         THEN unixepoch(completed_at)-unixepoch(created_at) END AS seconds
                  FROM application WHERE created_at>=? AND created_at<?
                )
                SELECT day, demo, count(*) AS total, sum(status='已完成') AS done,
                       sum(status IN ('待审批','办理中')) AS pending, sum(status='已驳回') AS rejected,
                       sum(status='已撤销') AS canceled, count(seconds) AS samples,
                       coalesce(sum(seconds),0) AS seconds
                FROM records GROUP BY day, demo ORDER BY day
                """, today.minusDays(29).toString(), today.plusDays(1).toString());
        return Result.success(Map.of("today", today.toString(), "rows", rows));
    }

    @GetMapping("/roles")
    public Result<List<String>> roles() {
        return Result.success(List.of(Roles.STUDENT, Roles.COUNSELOR, Roles.STAFF, Roles.ADMIN));
    }

    @GetMapping("/users")
    public Result<List<UserVO>> users(@RequestParam(required = false) String status) {
        return Result.success(userAdminService.listUsers(status));
    }

    @PostMapping("/users/{username}/approve")
    public Result<Void> approve(@PathVariable String username,
                                @RequestBody Map<String, String> body) {
        userAdminService.approve(username, body.get("role"));
        return Result.success("已通过审批", null);
    }

    @PostMapping("/users/{username}/role")
    public Result<Void> changeRole(@PathVariable String username,
                                   @RequestBody Map<String, String> body) {
        userAdminService.changeRole(username, body.get("role"));
        return Result.success("角色已更新", null);
    }

    @PostMapping("/users/{username}/reject")
    public Result<Void> reject(@PathVariable String username,
                               @RequestBody(required = false) Map<String, String> body) {
        userAdminService.reject(username, body == null ? null : body.get("reason"));
        return Result.success("已驳回", null);
    }

    @GetMapping("/requests")
    public Result<List<Map<String, Object>>> requests() {
        List<Map<String, Object>> list = userAdminService.listPendingRequests().stream()
                .map(AdminController::requestView)
                .toList();
        return Result.success(list);
    }

    @PostMapping("/requests/{id}/resolve")
    public Result<Map<String, Object>> resolve(@PathVariable Long id,
                                               @RequestBody Map<String, String> body) {
        LoginUser actor = SecurityUtils.current();
        return Result.success(userAdminService.resolveRequest(id, body.get("action"), actor));
    }

    @GetMapping("/login-events")
    public Result<List<Map<String, Object>>> loginEvents(
            @RequestParam(defaultValue = "30") int limit) {
        return Result.success(userAdminService.loginEvents(limit));
    }

    private static Map<String, Object> requestView(AccountRequest req) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", req.getId());
        m.put("username", req.getUsername());
        m.put("type", req.getType());
        m.put("note", req.getNote());
        m.put("status", req.getStatus());
        m.put("created_at", req.getCreatedAt());
        return m;
    }
}
