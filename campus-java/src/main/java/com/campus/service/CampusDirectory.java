package com.campus.service;

import com.campus.entity.ServiceItem;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Component;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

/** 每个独立部署可覆盖本地办理部门、时限和说明，保留已有申请快照。 */
@Component
public class CampusDirectory {
    private final JsonNode services;

    public CampusDirectory(ObjectMapper mapper) throws IOException {
        String dir = System.getenv("CAMPUS_SCHOOL_DIR");
        Path file = dir == null || dir.isBlank() ? null : Path.of(dir, "services.json");
        services = file != null && Files.exists(file) ? mapper.readTree(file.toFile()) : mapper.createObjectNode();
    }

    public ServiceItem apply(ServiceItem item) {
        JsonNode custom = services.path(item.getName());
        if (custom.isObject()) {
            item.setDepartment(custom.path("department").asText(item.getDepartment()));
            item.setSla(custom.path("sla").asText(item.getSla()));
            item.setDescription(custom.path("description").asText(item.getDescription()));
        }
        return item;
    }
}
