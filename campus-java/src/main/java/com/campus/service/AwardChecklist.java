package com.campus.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.core.io.ClassPathResource;
import org.springframework.stereotype.Component;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

/** 资格预审和正式办理共用政策清单。申请表由在线字段生成。 */
@Component
public class AwardChecklist {
    private final List<Map<String, Object>> materials;

    public AwardChecklist(ObjectMapper mapper) throws IOException {
        var rows = new ArrayList<Map<String, Object>>();
        Set<String> missing = new HashSet<>(List.of("P1", "P2", "P3"));
        String dir = System.getenv("CAMPUS_SCHOOL_DIR");
        try (var input = dir == null || dir.isBlank() ? new ClassPathResource("policies.json").getInputStream()
                : Files.newInputStream(Path.of(dir, "policies.json"))) {
            for (var policy : mapper.readTree(input).path("policies")) {
                if (!missing.remove(policy.path("id").asText())) continue;
                String name = policy.path("name").asText();
                for (var entry : policy.path("materials")) {
                    String label = entry.asText();
                    if (label.endsWith("申请表")) continue;
                    String kind = label.contains("成绩单") ? "transcript" :
                            label.contains("困难") ? "hardship" : label.contains("获奖") ? "award" : "";
                    rows.add(Map.of("award", name, "label", label, "required", true,
                            "kind", kind, "desc", "请上传清晰完整的" + label));
                }
            }
        }
        if (!missing.isEmpty()) throw new IOException("奖助清单不完整");
        materials = List.copyOf(rows);
    }

    public List<Map<String, Object>> materials() { return materials; }
}
