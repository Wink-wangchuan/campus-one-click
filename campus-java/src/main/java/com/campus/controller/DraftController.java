package com.campus.controller;

import com.campus.common.Result;
import com.campus.common.Times;
import com.campus.exception.BizException;
import com.campus.security.Roles;
import com.campus.security.SecurityUtils;
import com.campus.service.ServiceCatalogService;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;
import java.time.Instant;
import java.util.*;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/drafts")
public class DraftController {
    private final JdbcTemplate db;
    private final ServiceCatalogService catalog;
    private final ObjectMapper mapper;

    public record Save(String serviceCode, Map<String,String> form, String revision) {}

    private String owner() {
        var user = SecurityUtils.current();
        if (!Roles.STUDENT.equals(user.role())) throw new BizException("仅学生可以使用申请草稿");
        return user.username();
    }

    private void purge() {
        db.update("DELETE FROM application_draft WHERE expires_at <= ?", Instant.now().getEpochSecond());
    }

    @GetMapping
    public Result<List<Map<String,Object>>> list(@RequestParam(required = false) String serviceCode) {
        String uid = owner();
        purge();
        return Result.success(db.query("SELECT * FROM application_draft WHERE owner_id=? "
                        + "AND (? IS NULL OR service_code=?) ORDER BY saved_at DESC",
                (rs, i) -> Map.<String,Object>of("form", catalog.parseObject(rs.getString("form_json")),
                        "serviceCode", rs.getString("service_code"), "revision", rs.getString("revision"),
                        "savedAt", rs.getString("saved_at"), "expiresAt", rs.getLong("expires_at")), uid, serviceCode, serviceCode));
    }

    @GetMapping("/expiring")
    public Result<List<Map<String,Object>>> expiring() {
        long now = Instant.now().getEpochSecond();
        return Result.success(db.query("SELECT service_code,revision,expires_at FROM application_draft "
                + "WHERE owner_id=? AND expires_at>? AND expires_at<=? ORDER BY expires_at",
                (rs, i) -> Map.<String,Object>of("serviceCode", rs.getString("service_code"),
                        "revision", rs.getString("revision"), "expiresAt", rs.getLong("expires_at")),
                owner(), now, now + 86400));
    }

    @PostMapping
    public Result<String> save(@RequestBody Save dto) throws JsonProcessingException {
        String uid = owner();
        var item = catalog.require(dto.serviceCode());
        var form = new LinkedHashMap<String,String>();
        for (var def : catalog.parseArray(item.getFieldsJson())) {
            String key = def.get("key").toString();
            String v = dto.form() == null ? null : dto.form().get(key);
            if (v != null && !v.isBlank()) {
                if (v.length() > 500) throw new BizException("单项草稿不能超过 500 字");
                form.put(key,v);
            }
        }
        if (form.isEmpty()) throw new BizException("请填写内容后再保存");
        purge();
        String revision = UUID.randomUUID().toString();
        String data = mapper.writeValueAsString(form);
        long expires = Instant.now().plusSeconds(7 * 86400).getEpochSecond();
        int changes;
        if (dto.revision() == null) {
            changes = db.update("INSERT OR IGNORE INTO application_draft VALUES(?,?,?,?,?,?)",
                    uid, item.getCode(), data, revision, Times.now(), expires);
        } else {
            changes = db.update("UPDATE application_draft SET form_json=?,revision=?,saved_at=?,expires_at=? "
                    + "WHERE owner_id=? AND service_code=? AND revision=?",
                    data, revision, Times.now(), expires, uid, item.getCode(), dto.revision());
        }
        if (changes != 1) throw new BizException("草稿已存在或已变化，请从草稿箱打开最新版本");
        return Result.success(revision);
    }

    @PostMapping("/remove")
    public Result<Integer> remove(@RequestBody Save dto) {
        return Result.success(db.update("DELETE FROM application_draft WHERE owner_id=? AND service_code=? AND revision=?",
                owner(), dto.serviceCode(), dto.revision()));
    }
}
