package com.campus.controller;

import com.campus.common.Result;
import com.campus.dto.ApplicationActionDTO;
import com.campus.dto.ApplicationCreateDTO;
import com.campus.security.SecurityUtils;
import com.campus.service.ApplicationService;
import com.campus.vo.ApplicationVO;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/**
 * 事项申请：发起、列表、详情、流转
 */
@RestController
@RequestMapping("/api/applications")
@RequiredArgsConstructor
public class ApplicationController {

    private final ApplicationService applicationService;

    @GetMapping
    public Result<List<ApplicationVO>> list(@RequestParam(required = false) String status,
                                            @RequestParam(required = false) String category) {
        return Result.success(applicationService.list(SecurityUtils.current(), status, category));
    }

    @PostMapping
    public Result<ApplicationVO> create(@Valid @RequestBody ApplicationCreateDTO dto) {
        return Result.success("事项已提交，等待辅导员审批",
                applicationService.create(SecurityUtils.current(), dto));
    }

    @GetMapping("/{appNo}")
    public Result<ApplicationVO> detail(@PathVariable String appNo) {
        return Result.success(applicationService.get(appNo, SecurityUtils.current()));
    }

    @PostMapping("/{appNo}/resubmit")
    public Result<ApplicationVO> resubmit(@PathVariable String appNo, @Valid @RequestBody ApplicationCreateDTO dto) {
        return Result.success(applicationService.resubmit(appNo, SecurityUtils.current(), dto));
    }

    @PostMapping("/{appNo}/action")
    public Result<ApplicationVO> action(@PathVariable String appNo,
                                        @Valid @RequestBody ApplicationActionDTO dto) {
        return Result.success("操作成功",
                applicationService.action(appNo, dto, SecurityUtils.current()));
    }
}
