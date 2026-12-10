package com.campus;

import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

import java.nio.file.Files;
import java.nio.file.Path;

/**
 * 校园办事通 · 业务后端启动类
 *
 * <p>业务数据（账号 / 工单 / 审计）由本服务负责；AI 能力（问一问、拍照识别、
 * 知识库、资格判定、评测观测）以内部接口形式转发给 Python 智能体引擎。</p>
 */
@SpringBootApplication
@MapperScan("com.campus.mapper")
public class CampusApplication {

    public static void main(String[] args) {
        // SQLite 只建文件不建目录，启动前先确保数据目录存在
        try {
            Files.createDirectories(Path.of("data"));
        } catch (Exception ignored) {
            // 目录不可创建时交给数据源报错，避免吞掉真实原因
        }
        SpringApplication.run(CampusApplication.class, args);
    }
}
