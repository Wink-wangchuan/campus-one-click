# -*- coding: utf-8 -*-
"""
server.py —— 本地 Demo 服务（可在线交互 Demo 的本地版）
================================================================
【这个文件干什么】
赛题2 的硬性要求之一是"提供可在线交互的 Demo"。在 AgentArts 上，这一步用平台的
"提交应用 → 渠道管理"就能发布出一个可访问的页面；但在开发阶段，你需要一个本地
服务来调试前端。本文件就是那个本地服务——**只用 Python 标准库**，零依赖，双击就能跑。

【接口设计（与平台上的调用方式保持一致）】
  GET  /                → 返回演示页面（demo/index.html）
  POST /api/chat        → {"question": "...", "contact": "..."}  → 回答 + 引用 + 工单 + trace
  GET  /api/metrics     → 观测指标（请求数、时延、命中率、token、成本）
  GET  /api/tools       → 已注册的工具清单（对应平台上"插件"列表）
  GET  /api/health      → 健康检查（上线时给运维看的）

【在 AgentArts 上怎么对应】
  这个 HTTP 服务的角色 = 平台里的"运行时（Runtime）"；
  /api/chat 的角色      = 平台的"运行时执行接口"（官方最佳实践里有 IAM 认证和 API Key 认证两种调用示例）；
  前端的角色            = 平台"渠道管理"发布出来的页面，或者你自己写的网页/小程序。
================================================================
"""

import base64
import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from config import SERVER_HOST, SERVER_PORT, BASE_DIR, DATA_DIR
from agents import build_router
from knowledge_base import kb_stats
from observability import summary
from plugins import tool_manifest
from llm import llm_mode_desc
from vision_plugin import vision_backend_desc
from decision import PROFILE_FIELDS

# 上传照片的保存目录（演示用；正式项目应放对象存储，如华为云 OBS）
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")

# 全局单例：主控智能体（进程启动时构建一次，之后所有请求复用）
ROUTER = None
_router_lock = threading.Lock()


def get_router():
    """线程安全地获取主控智能体（第一次请求时构建）。"""
    global ROUTER
    with _router_lock:
        if ROUTER is None:
            ROUTER = build_router()
    return ROUTER


class Handler(BaseHTTPRequestHandler):
    """HTTP 请求处理器。每个方法对应一类请求。"""

    # ---------- 工具方法 ----------
    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8"):
        """统一发送响应，并加上 CORS 头（方便前端在别的端口调试）。"""
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _read_json(self) -> dict:
        """读取请求体并解析成 dict（容错：空 body 返回空 dict）。"""
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return {}

    # ---------- 路由 ----------
    def do_OPTIONS(self):
        """浏览器的预检请求：直接放行。"""
        self._send(204, b"")

    def do_GET(self):
        path = self.path.split("?")[0]

        if path in ("/", "/index.html", "/demo", "/demo/"):
            # 返回演示页面
            html_path = os.path.join(BASE_DIR, "demo", "index.html")
            if os.path.exists(html_path):
                self._send(200, open(html_path, "rb").read(), "text/html; charset=utf-8")
            else:
                self._send(404, "演示页面不存在".encode("utf-8"), "text/plain; charset=utf-8")

        elif path == "/assets/typewriter.js":
            with open(os.path.join(BASE_DIR, "backend", "ui", "assets", "typewriter.js"), "rb") as asset:
                self._send(200, asset.read(), "text/javascript; charset=utf-8")

        elif path == "/api/health":
            # 健康检查：上线后给监控用的
            self._json({"status": "ok", "llm": llm_mode_desc()})

        elif path == "/api/tools":
            # 工具清单：演示页面"能力"标签页用
            self._json({"tools": tool_manifest()})

        elif path == "/api/profile_fields":
            # 决策表单的字段定义（前端按这个自动生成表单，不用写死）
            self._json({"fields": PROFILE_FIELDS})

        elif path == "/api/metrics":
            # 观测指标：演示页面右侧面板用
            self._json({"metrics": summary(), "kb": kb_stats(),
                        "llm": llm_mode_desc(), "vision": vision_backend_desc()})

        else:
            self._send(404, b'{"error":"not found"}')

    def do_POST(self):
        path = self.path.split("?")[0]

        # ---------- 照片上传：前端把图片 base64 传上来，服务端存成文件并返回路径 ----------
        # 为什么要有这一步：视觉模型需要能读到图片文件；
        # 正式项目里应该上传到对象存储（华为云 OBS），返回 URL。
        if path == "/api/upload":
            data = self._read_json()
            b64 = data.get("data_b64") or ""
            name = re.sub(r"[^\w.\-]", "_", data.get("filename") or "photo.jpg")
            if not b64:
                self._json({"error": "缺少 data_b64"}, 400)
                return
            try:
                os.makedirs(UPLOAD_DIR, exist_ok=True)
                # 文件名加时间戳，避免同名覆盖
                import time as _t
                path_on_disk = os.path.join(UPLOAD_DIR, f"{int(_t.time())}_{name}")
                with open(path_on_disk, "wb") as f:
                    f.write(base64.b64decode(b64))
                self._json({"ok": True, "image_path": path_on_disk})
            except Exception as e:
                self._json({"error": f"保存失败：{e}"}, 500)
            return

        if path == "/api/chat":
            data = self._read_json()
            question = (data.get("question") or "").strip()
            image_path = (data.get("image_path") or "").strip()
            profile = data.get("profile") or None
            # 允许"只发照片不写字"：这时给一个默认问题
            if not question and image_path:
                question = "宿舍设施坏了，帮我看看"
            if not question:
                self._json({"error": "question 不能为空"}, 400)
                return
            try:
                resp = get_router().answer(question, contact=data.get("contact", ""),
                                           image_path=image_path, profile=profile)
                self._json(resp)
            except Exception as e:
                # 出错也要有明确返回（观测里会记失败率，前端能提示重试）
                self._json({"error": f"处理失败：{e}"}, 500)
        else:
            self._send(404, b'{"error":"not found"}')

    def log_message(self, fmt, *args):
        """把默认的访问日志改成简洁格式（控制台更干净）。"""
        print("[HTTP] " + fmt % args)


def serve(host: str = SERVER_HOST, port: int = SERVER_PORT):
    """启动服务（阻塞）。Ctrl+C 停止。"""
    get_router()   # 预热：先把知识库索引建好，避免第一次请求慢
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"演示服务已启动： http://{host}:{port}/")
    print(f"模型：{llm_mode_desc()}")
    print("按 Ctrl+C 停止")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    serve()
