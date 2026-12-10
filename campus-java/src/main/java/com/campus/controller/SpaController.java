package com.campus.controller;

import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.GetMapping;

/**
 * SPA 入口：根路径转发到 index.html
 *
 * <p>静态资源处理器用 {@code /**} 匹配不到空路径，单独补一个映射，
 * 否则访问 http://host:8094/ 会 404。</p>
 */
@Controller
public class SpaController {

    @GetMapping("/")
    public String index() {
        return "forward:/index.html";
    }
}
