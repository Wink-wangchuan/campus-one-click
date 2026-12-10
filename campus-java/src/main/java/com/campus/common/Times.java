package com.campus.common;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;

/** 统一时间格式（与 Python 版一致，便于排查日志） */
public final class Times {

    private static final DateTimeFormatter FMT = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");

    private Times() {
    }

    public static String now() {
        return LocalDateTime.now().format(FMT);
    }

    public static String today() {
        return LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd"));
    }
}
