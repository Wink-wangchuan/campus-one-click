package com.campus.controller;

import com.campus.security.LoginUser;
import com.campus.security.Roles;
import com.campus.service.ServiceCatalogService;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.SingleConnectionDataSource;
import org.springframework.security.authentication.TestingAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;

import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;

class ProgressTest {
    private final SingleConnectionDataSource source = new SingleConnectionDataSource("jdbc:sqlite::memory:", true);
    private final JdbcTemplate db = new JdbcTemplate(source);

    @AfterEach void clean() {
        SecurityContextHolder.clearContext();
        source.destroy();
    }

    @Test void draftWindowOnlyReturnsCurrentStudentsMetadata() {
        var user = new LoginUser(1L, "sample", "", Roles.STUDENT, "");
        SecurityContextHolder.getContext().setAuthentication(new TestingAuthenticationToken(user, null));
        db.execute("CREATE TABLE application_draft(owner_id,service_code,revision,expires_at INTEGER,form_json)");
        long now = Instant.now().getEpochSecond();
        for (String id : List.of("sample", "other")) {
            for (int offset : List.of(-60, 3600, 90000)) {
                db.update("INSERT INTO application_draft VALUES (?,?,?,?,?)", id, "S", "r", now + offset, "{}");
            }
        }
        var rows = new DraftController(db, null, null).expiring().getData();
        assertEquals(1, rows.size());
        assertEquals(Set.of("revision", "expiresAt", "serviceCode"), rows.getFirst().keySet());
        assertEquals(now + 3600, rows.getFirst().get("expiresAt"));
    }

    @Test void draftResumeIsScopedByOwnerAndService() {
        var user = new LoginUser(1L, "sample", "", Roles.STUDENT, "");
        SecurityContextHolder.getContext().setAuthentication(new TestingAuthenticationToken(user, null));
        db.execute("CREATE TABLE application_draft(owner_id,service_code,revision,expires_at INTEGER,form_json,saved_at)");
        long now = Instant.now().getEpochSecond();
        for (String id : List.of("sample", "other")) {
            for (String code : List.of("A", "B")) {
                db.update("INSERT INTO application_draft VALUES (?,?,?,?,?,?)", id, code, id + code,
                        now + 3000, "{\"copies\":\"2\"}", "2026-12-15 10:00:00");
            }
        }
        var mapper = new ObjectMapper();
        var controller = new DraftController(db, new ServiceCatalogService(null, mapper, null, null), mapper);
        assertEquals(2, controller.list(null).getData().size());
        var result = controller.list("A").getData();
        assertEquals(1, result.size());
        assertEquals("sampleA", result.getFirst().get("revision"));
        assertEquals(Map.of("copies", "2"), result.getFirst().get("form"));
        assertEquals(0, controller.list("C").getData().size());
    }

    @Test void reportSeparatesDemoAndExcludesBadDurations() {
        db.execute("CREATE TABLE application(app_no,owner_id,created_at,completed_at,status)");
        LocalDate day = LocalDate.now().minusDays(1);
        for (String id : List.of("student", "sample")) {
            for (String end : List.of("10:30:00", "09:00:00")) {
                db.update("INSERT INTO application VALUES (?,?,?,?,?)", "SQ-1", id,
                        day + " 10:00:00", day + " " + end, "已完成");
            }
        }
        db.update("INSERT INTO application VALUES ('SQ-DEMO-1','sample',?,'','办理中')", day.toString());
        db.update("INSERT INTO application VALUES ('SQ-2','sample',?,'','已撤销')", day.minusDays(31).toString());
        var result = new AdminController(null, db).efficiency().getData();
        List<?> rows = (List<?>) result.get("rows");
        assertEquals(2, rows.size());
        for (Object item : rows) {
            Map<?,?> row = (Map<?,?>) item;
            assertEquals(2 + (int) row.get("demo"), row.get("total"));
            assertEquals(1, row.get("samples"));
            assertEquals(1800, row.get("seconds"));
        }
    }
}
