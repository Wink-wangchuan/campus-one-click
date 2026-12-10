package com.campus.controller;

import com.campus.common.Result;
import com.campus.service.ServiceCatalogService;
import com.campus.vo.ServiceItemVO;
import com.campus.vo.ServiceMatchVO;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/**
 * 办事大厅：事项目录与一句话匹配
 */
@RestController
@RequestMapping("/api/services")
@RequiredArgsConstructor
public class ServiceController {

    private final ServiceCatalogService catalogService;

    @GetMapping
    public Result<List<ServiceItemVO>> list(@RequestParam(required = false) String category) {
        return Result.success(catalogService.list(category));
    }

    @GetMapping("/match")
    public Result<List<ServiceMatchVO>> match(@RequestParam String q) {
        return Result.success(catalogService.match(q));
    }

    @GetMapping("/{code}")
    public Result<ServiceItemVO> detail(@PathVariable String code) {
        return Result.success(catalogService.get(code));
    }
}
