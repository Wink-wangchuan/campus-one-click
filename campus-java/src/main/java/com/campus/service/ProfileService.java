package com.campus.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.campus.entity.SysUser;
import com.campus.exception.BizException;
import com.campus.mapper.SysUserMapper;
import com.campus.security.LoginUser;
import com.campus.vo.UserVO;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import javax.imageio.ImageIO;
import java.awt.Color;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.util.Base64;

/**
 * 个人中心：头像保存与清除
 *
 * <p>头像统一裁成 256×256 的 JPEG data URL 存入数据库，避免额外文件服务，
 * 同时控制体积（约 15–30 KB），管理端列表也不会被大图拖慢。</p>
 */
@Service
@RequiredArgsConstructor
public class ProfileService {

    private static final int SIZE = 256;
    private static final int MAX_BYTES = 5 * 1024 * 1024;

    private final SysUserMapper userMapper;

    public UserVO updateAvatar(LoginUser user, String dataB64) {
        SysUser dbUser = requireUser(user);
        dbUser.setAvatar(buildAvatar(dataB64));
        userMapper.updateById(dbUser);
        return UserVO.from(dbUser);
    }

    public UserVO removeAvatar(LoginUser user) {
        SysUser dbUser = requireUser(user);
        dbUser.setAvatar("");
        userMapper.updateById(dbUser);
        return UserVO.from(dbUser);
    }

    private SysUser requireUser(LoginUser user) {
        SysUser dbUser = userMapper.selectOne(new LambdaQueryWrapper<SysUser>()
                .eq(SysUser::getUsername, user.username()));
        if (dbUser == null) {
            throw new BizException("账号不存在");
        }
        return dbUser;
    }

    private String buildAvatar(String dataB64) {
        String raw = dataB64 == null ? "" : dataB64;
        int comma = raw.indexOf(',');
        if (comma >= 0) {
            raw = raw.substring(comma + 1);
        }
        byte[] bytes;
        try {
            bytes = Base64.getDecoder().decode(raw);
        } catch (IllegalArgumentException e) {
            throw new BizException("头像图片编码无效，请重新选择");
        }
        if (bytes.length == 0 || bytes.length > MAX_BYTES) {
            throw new BizException("头像图片需小于 5 MB");
        }
        BufferedImage source;
        try {
            source = ImageIO.read(new ByteArrayInputStream(bytes));
        } catch (Exception e) {
            throw new BizException("无法读取头像图片，请选择 JPG 或 PNG");
        }
        if (source == null) {
            throw new BizException("无法读取头像图片，请选择 JPG 或 PNG");
        }

        int side = Math.min(source.getWidth(), source.getHeight());
        int x = (source.getWidth() - side) / 2;
        int y = (source.getHeight() - side) / 2;

        BufferedImage out = new BufferedImage(SIZE, SIZE, BufferedImage.TYPE_INT_RGB);
        Graphics2D g = out.createGraphics();
        try {
            g.setRenderingHint(RenderingHints.KEY_INTERPOLATION,
                    RenderingHints.VALUE_INTERPOLATION_BICUBIC);
            g.setRenderingHint(RenderingHints.KEY_RENDERING,
                    RenderingHints.VALUE_RENDER_QUALITY);
            g.setColor(Color.WHITE);
            g.fillRect(0, 0, SIZE, SIZE);
            g.drawImage(source, 0, 0, SIZE, SIZE, x, y, x + side, y + side, null);
        } finally {
            g.dispose();
        }

        try (ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
            ImageIO.write(out, "jpg", bos);
            return "data:image/jpeg;base64," + Base64.getEncoder().encodeToString(bos.toByteArray());
        } catch (Exception e) {
            throw new BizException("头像处理失败，请换一张图片重试");
        }
    }
}
