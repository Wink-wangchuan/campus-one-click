package com.campus.controller;

import com.campus.common.Result;
import com.campus.dto.AvatarDTO;
import com.campus.security.SecurityUtils;
import com.campus.service.ProfileService;
import com.campus.vo.UserVO;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 个人中心：头像
 */
@RestController
@RequestMapping("/api/profile")
@RequiredArgsConstructor
public class ProfileController {

    private final ProfileService profileService;

    @PostMapping("/avatar")
    public Result<UserVO> upload(@Valid @RequestBody AvatarDTO dto) {
        return Result.success("头像已更新",
                profileService.updateAvatar(SecurityUtils.current(), dto.dataB64()));
    }

    @DeleteMapping("/avatar")
    public Result<UserVO> remove() {
        return Result.success("头像已移除",
                profileService.removeAvatar(SecurityUtils.current()));
    }
}
