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

/**
 * 管理员：账号审批、角色分配、忘记密码处理、登录审计
 */
@RestController
@RequestMapping("/api/admin")
@RequiredArgsConstructor
@PreAuthorize("hasAuthority('user:manage')")
public class AdminController {

    private final UserAdminService userAdminService;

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
