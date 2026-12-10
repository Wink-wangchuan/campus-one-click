package com.campus.exception;

import com.campus.common.ResultCode;
import lombok.Getter;

/**
 * 业务异常：由全局异常处理器转成统一响应
 */
@Getter
public class BizException extends RuntimeException {

    private final int code;

    public BizException(String message) {
        this(ResultCode.BUSINESS_ERROR.getCode(), message);
    }

    public BizException(ResultCode rc) {
        this(rc.getCode(), rc.getMessage());
    }

    public BizException(ResultCode rc, String message) {
        this(rc.getCode(), message);
    }

    public BizException(int code, String message) {
        super(message);
        this.code = code;
    }
}
