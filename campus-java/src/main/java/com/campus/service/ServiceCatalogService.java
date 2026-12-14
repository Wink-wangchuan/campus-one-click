package com.campus.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.campus.entity.ServiceItem;
import com.campus.exception.BizException;
import com.campus.mapper.ServiceItemMapper;
import com.campus.vo.ServiceItemVO;
import com.campus.vo.ServiceMatchVO;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 事项模板：办事大厅目录 + 一句话智能匹配
 */
@Service
@RequiredArgsConstructor
public class ServiceCatalogService {

    private final ServiceItemMapper serviceItemMapper;
    private final ObjectMapper objectMapper;

    public List<ServiceItemVO> list(String category) {
        LambdaQueryWrapper<ServiceItem> qw = new LambdaQueryWrapper<ServiceItem>()
                .eq(ServiceItem::getActive, 1);
        if (category != null && !category.isBlank()) {
            qw.eq(ServiceItem::getCategory, category);
        }
        qw.orderByAsc(ServiceItem::getSortNo).orderByAsc(ServiceItem::getId);
        return serviceItemMapper.selectList(qw).stream().map(this::toVO).toList();
    }

    public ServiceItemVO get(String code) {
        return toVO(require(code));
    }

    /**
     * 一句话找事项：名称、关键词、摘要、分类四路打分。
     * 规则匹配足够快，也能避免模型抖动导致“点了半天找不到入口”。
     */
    public List<ServiceMatchVO> match(String query) {
        String q = query == null ? "" : query.trim().toLowerCase();
        if (q.isEmpty()) {
            return List.of();
        }
        List<ServiceMatchVO> hits = new ArrayList<>();
        for (ServiceItem item : serviceItemMapper.selectList(
                new LambdaQueryWrapper<ServiceItem>().eq(ServiceItem::getActive, 1))) {
            int score = score(item, q);
            if (score > 0) {
                hits.add(new ServiceMatchVO(toVO(item), score));
            }
        }
        hits.sort(Comparator.comparingInt(ServiceMatchVO::score).reversed());
        return hits.stream().limit(4).toList();
    }

    public ServiceItem require(String code) {
        ServiceItem item = serviceItemMapper.selectOne(new LambdaQueryWrapper<ServiceItem>()
                .eq(ServiceItem::getCode, code == null ? "" : code.trim()));
        if (item == null || item.getActive() == null || item.getActive() != 1) {
            throw new BizException("事项不存在或已下线");
        }
        return directory.apply(item);
    }

    public long count() {
        return serviceItemMapper.selectCount(
                new LambdaQueryWrapper<ServiceItem>().eq(ServiceItem::getActive, 1));
    }

    private final AwardChecklist awards;
    private final CampusDirectory directory;

    public List<Map<String, Object>> materials(ServiceItem item) {
        return "奖助学金申请".equals(item.getName()) ? awards.materials() : readArray(item.getMaterialsJson());
    }

    public ServiceItemVO toVO(ServiceItem item) {
        directory.apply(item);
        return new ServiceItemVO(item.getCode(), item.getName(), item.getCategory(),
                item.getDepartment(), item.getSummary(), item.getDescription(), item.getSla(),
                splitKeywords(item.getKeywords()),
                readArray(item.getFieldsJson()), materials(item));
    }

    private int score(ServiceItem item, String q) {
        String name = lower(item.getName());
        int score = 0;
        if (name.equals(q)) {
            score += 100;
        } else if (name.contains(q) || q.contains(name)) {
            score += 60;
        }
        for (String kw : splitKeywords(item.getKeywords())) {
            String k = kw.toLowerCase();
            if (q.contains(k) || k.contains(q)) {
                score += 30;
            }
        }
        if (lower(item.getSummary()).contains(q)) {
            score += 12;
        }
        if (lower(item.getCategory()).contains(q) || lower(item.getDepartment()).contains(q)) {
            score += 18;
        }
        return score;
    }

    private static String lower(String value) {
        return value == null ? "" : value.toLowerCase();
    }

    private static List<String> splitKeywords(String keywords) {
        if (keywords == null || keywords.isBlank()) {
            return List.of();
        }
        return Arrays.stream(keywords.split("[,，]"))
                .map(String::trim)
                .filter(s -> !s.isEmpty())
                .toList();
    }

    private List<Map<String, Object>> readArray(String json) {
        if (json == null || json.isBlank()) {
            return List.of();
        }
        try {
            return objectMapper.readValue(json, new TypeReference<List<Map<String, Object>>>() {
            });
        } catch (Exception e) {
            return List.of();
        }
    }

    /** 供其他服务复用的 JSON 读取 */
    public List<Map<String, Object>> parseArray(String json) {
        return readArray(json);
    }

    public Map<String, Object> parseObject(String json) {
        if (json == null || json.isBlank()) {
            return new LinkedHashMap<>();
        }
        try {
            return objectMapper.readValue(json, new TypeReference<Map<String, Object>>() {
            });
        } catch (Exception e) {
            return new LinkedHashMap<>();
        }
    }
}
