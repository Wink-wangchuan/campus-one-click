package com.campus.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.CacheControl;
import org.springframework.web.servlet.config.annotation.ResourceHandlerRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;
import org.springframework.web.servlet.resource.PathResourceResolver;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.Duration;

/**
 * 前端静态资源托管
 *
 * <p>生产环境只上传 Vue 构建产物 dist/，由 Java 服务直接托管（同源，无跨域）。
 * 找不到的路径回退到 index.html，交给 vue-router 处理（history 模式）。</p>
 */
@Configuration
public class WebConfig implements WebMvcConfigurer {

    private final Path webDir;

    public WebConfig(@Value("${campus.web-dir:../campus-web/dist}") String webDir) {
        this.webDir = Paths.get(webDir).toAbsolutePath().normalize();
    }

    @Override
    public void addResourceHandlers(ResourceHandlerRegistry registry) {
        if (!Files.isDirectory(webDir)) {
            return;   // 只跑接口（开发阶段前端用 Vite 热更新）
        }
        String location = webDir.toUri().toString();
        // 只缓存 Vite 生成的带内容指纹的文件，排除入口和独立发布的安装包。
        registry.addResourceHandler("/assets/*-????????.js", "/assets/*-????????.css",
                        "/assets/*-????????.mjs", "/assets/*-????????.webp")
                .addResourceLocations(location + "assets/")
                .setCacheControl(CacheControl.maxAge(Duration.ofDays(365)).cachePublic().immutable());
        registry.addResourceHandler("/**")
                .addResourceLocations(location)
                .resourceChain(true)
                .addResolver(new PathResourceResolver() {
                    @Override
                    protected Resource getResource(String resourcePath, Resource location)
                            throws IOException {
                        if (resourcePath.startsWith("api/")) {
                            return null;   // 接口路径交给 Controller
                        }
                        if (!resourcePath.isEmpty() && !resourcePath.endsWith("/")) {
                            Resource requested = location.createRelative(resourcePath);
                            if (requested.exists() && requested.isReadable()) {
                                try {
                                    if (!requested.getFile().isDirectory()) {
                                        return requested;
                                    }
                                } catch (Exception ignored) {
                                    return requested;
                                }
                            }
                        }
                        // 其余路径（含 "/"）回退到 index.html，交给 vue-router
                        return new FileSystemResource(webDir.resolve("index.html"));
                    }
                });
    }
}
