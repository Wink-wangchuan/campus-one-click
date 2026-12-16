package com.campus.service;

import com.campus.exception.BizException;
import org.junit.jupiter.api.Test;
import java.util.List;
import java.util.Map;
import static org.junit.jupiter.api.Assertions.*;

class ApplicationValuesTest {
    @Test void quantitiesArePositiveIntegers() {
        for (String key : List.of("copies", "people")) {
            var fields = List.of(Map.<String,Object>of("key", key, "label", key, "type", "number", "required", true));
            for (String value : List.of("-1", "1.5", "0", "", "2e3")) {
                assertThrows(BizException.class, () -> ApplicationService.validateValues(fields, Map.of(key, value)));
            }
            ApplicationService.validateValues(fields, Map.of(key, "1"));
        }
    }

    @Test void leaveDatesAreOrderedAndReal() {
        var fields = List.of(Map.<String,Object>of("key", "start", "type", "date"),
                Map.<String,Object>of("key", "end", "type", "date"));
        assertThrows(BizException.class, () -> ApplicationService.validateValues(fields,
                Map.of("start", "2026-03-02", "end", "2026-03-01")));
        assertThrows(BizException.class, () -> ApplicationService.validateValues(fields, Map.of("end", "2026-02-29")));
        ApplicationService.validateValues(fields, Map.of("start", "2026-03-01", "end", "2026-03-01"));
    }
}
