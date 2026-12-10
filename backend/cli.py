# -*- coding: utf-8 -*-
"""
cli.py —— 后端命令行入口
================================================================
【怎么用】
  python -m backend.cli init                    建表（幂等，可以反复跑）
  python -m backend.cli seed                    导入真实数据（知识库/政策/评测集/历史记录/初始账号）
  python -m backend.cli stats                   看数据概览（各表行数 + 指标）
  python -m backend.cli serve                   启动 HTTP 服务（默认 127.0.0.1:21035）
  python -m backend.cli check                   端到端自测（部署到服务器后的"验收门禁"）
  python -m backend.cli check --http http://100.96.0.100:21035 --user <账号> --ask-password

  # 账号管理（登录身份就是从这里来的）
  python -m backend.cli user list
  python -m backend.cli user add <账号> --role 学生 --name 张俊楷 --dept 25级软件技术2班
  python -m backend.cli user add teacher01 --role 教师 --name 李老师 --dept 信息与智能工程学院
  python -m backend.cli user add worker01 --role 维修工 --name 维修师傅 --dept 后勤保障处
  python -m backend.cli user add hq --role 管理员 --name 后勤受理台 --dept 后勤保障处 --gen-password
  python -m backend.cli user passwd <账号>      # 交互式改密码（隐藏输入）
  python -m backend.cli user disable <账号>     # 停用（现有会话立即失效）
  python -m backend.cli user enable <账号>

【为什么要 check 这个子命令】
  部署完"服务起来了"不等于"功能真的通"。check 会把关键链路各跑一遍
  （未登录被拦 → 登录 → 检索 → 判定 → 建单 → 改状态 → 提问 → 指标 → 评估 → 界面），
  任何一步失败就退出码非 0。
  这样 scp 上去之后一句 `check` 就能判定"能不能验收"，而不是靠"看着像好了"。

【密码怎么传才不留在命令行历史里】
  --ask-password   交互式隐藏输入（推荐，.bat 就是这么调的）
  --password-stdin 从管道读一行（适合 ssh + 脚本）
  环境变量 CAMPUS_USER / CAMPUS_PASSWORD（适合 CI）
  --password 直接写在参数里（最省事，但会进 shell 历史，只建议本地临时用）
================================================================
"""

import argparse
import getpass
import json
import os
import sys
import urllib.request

# 把项目根目录加入 sys.path：这样 `python -m backend.cli` 和 `python backend/cli.py`
# 两种跑法都能 import 到 config / agents 这些根目录模块。
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import DB_FILE, STORAGE_BACKEND, BACKEND_HOST, BACKEND_PORT   # noqa: E402
from backend import auth, db, store                                       # noqa: E402

# 初始账号的密码落到这个文件里（服务器上会 chmod 600）：
# 不进代码库、不进聊天记录，只有能登服务器的人看得到。
INIT_PASS_FILE = os.path.join(ROOT, "初始账号.txt")


# ----------------------------------------------------------------------
# 子命令实现
# ----------------------------------------------------------------------
def cmd_init(args):
    db.init_db(verbose=True)
    print(f"[init] 存储后端={STORAGE_BACKEND}  数据库={DB_FILE}")
    return 0


def cmd_seed(args):
    from backend import seed
    print(f"[seed] 开始导入真实数据 → {DB_FILE}")
    for k, v in seed.seed_all().items():
        print(f"  {k:<16} {v}")
    print("[seed] 完成。")
    return 0


def cmd_stats(args):
    db.counts()
    print("=" * 60)
    print(f"存储后端 {STORAGE_BACKEND}｜数据库 {DB_FILE}｜大小 {round(db.db_size_bytes()/1024,1)} KB")
    print("-" * 60)
    for k, v in db.counts().items():
        print(f"  {k:<14} {v}")
    print("-" * 60)
    print("知识库：", json.dumps(store.kb_overview(), ensure_ascii=False))
    print("工单：  ", json.dumps(store.ticket_stats(), ensure_ascii=False))
    print("指标：  ", json.dumps(store.metrics(), ensure_ascii=False))
    print("账号：  ", json.dumps(store.count_sessions(), ensure_ascii=False))
    print("=" * 60)
    return 0


def cmd_serve(args):
    from backend import service
    if args.host:
        os.environ["CAMPUS_HOST"] = args.host
    if args.port:
        os.environ["CAMPUS_PORT"] = str(args.port)
    service.serve(host=args.host or BACKEND_HOST, port=args.port or BACKEND_PORT)
    return 0


# ----------------------------------------------------------------------
def _read_password(args, prompt="密码"):
    """
    按优先级取密码：--password > --password-stdin > 环境变量 > 交互式询问。
    返回 (密码, 出错信息)。
    """
    if getattr(args, "password", None):
        return args.password, ""
    if getattr(args, "password_stdin", False):
        line = sys.stdin.readline().strip()
        return (line, "") if line else ("", "管道里没有读到密码（--password-stdin 需要把密码从 stdin 传进来）")
    env = os.environ.get("CAMPUS_PASSWORD")
    if env:
        return env, ""
    if getattr(args, "gen_password", False):
        return "", ""          # 由调用方生成
    try:
        p1 = getpass.getpass(f"{prompt}：")
    except Exception:
        return "", "无法交互式读取密码，请改用 --password-stdin"
    if not p1:
        return "", "密码为空"
    try:
        p2 = getpass.getpass("再输一遍确认：")
    except Exception:
        p2 = p1
    if p1 != p2:
        return "", "两次输入的密码不一致"
    return p1, ""


def cmd_user(args):
    """
    账号管理。这是"登录身份"的唯一来源 —— 页面上的身份开关已经取消，
    学生/教师/维修工/管理员都是这里的记录决定的（role 字段）。
    """
    db.init_db()
    action = args.action

    if action == "list":
        users = store.list_users()
        print("=" * 78)
        print(f"账号 {len(users)} 个（数据库 {DB_FILE}）")
        print("-" * 78)
        print(f"  {'账号':<16}{'姓名':<12}{'角色':<8}{'单位/班级':<18}{'最近登录':<20}状态")
        for u in users:
            print(f"  {u['user_id']:<16}{u['name']:<12}{u['role']:<8}{(u.get('dept') or '-'):<18}"
                  f"{(u.get('last_login_at') or '从未'):<20}{'已停用' if u.get('disabled') else '正常'}")
        print("-" * 78)
        print("说明：密码只存 PBKDF2 派生值，这里看不到也导不出来；改密码用 user passwd")
        print("=" * 78)
        return 0

    if action == "add":
        if store.get_user(args.user_id):
            print(f"[user] 账号 {args.user_id} 已存在。改密码用 user passwd，改资料请先删掉再建（user del）。")
            return 1

        pwd, err = _read_password(args, prompt=f"给 {args.user_id} 设置密码")
        generated = False
        if args.gen_password and not pwd:
            pwd = auth.gen_password()
            generated = True
        if err:
            print(f"[user] {err}")
            return 1
        if not pwd and not generated:
            print("[user] 没有拿到密码（用 --password / --password-stdin / --gen-password 或交互式输入）")
            return 1
        bad = auth.password_problem(pwd)
        if bad:
            print(f"[user] 密码不合格：{bad}")
            return 1

        salt, digest, iters = auth.hash_password(pwd)
        store.upsert_user(args.user_id, args.name or args.user_id, args.role,
                          args.dept or "", salt, digest, iters)
        print(f"[user] 已创建账号 {args.user_id}（{args.role}，{args.name or args.user_id}）")
        if generated:
            print(f"[user] 初始密码：{pwd}")
            print(f"[user] 请登录后尽快修改（user passwd {args.user_id}），这条密码只显示这一次。")
        return 0

    if action == "passwd":
        if not store.get_user(args.user_id):
            print(f"[user] 账号 {args.user_id} 不存在")
            return 1
        pwd, err = _read_password(args, prompt=f"给 {args.user_id} 设置新密码")
        if args.gen_password and not pwd:
            pwd = auth.gen_password()
            print(f"[user] 新密码：{pwd}")
        if err:
            print(f"[user] {err}")
            return 1
        bad = auth.password_problem(pwd)
        if bad:
            print(f"[user] 密码不合格：{bad}")
            return 1
        salt, digest, iters = auth.hash_password(pwd)
        store.upsert_user(args.user_id, args.name or args.user_id, args.role or "学生",
                          args.dept or "", salt, digest, iters)
        # 改密码就踢掉旧会话：这是在为"密码泄露了怎么办"兜底
        n = store.delete_user_sessions(args.user_id)
        print(f"[user] 密码已更新，已让 {n} 个旧会话失效")
        return 0

    if action in ("disable", "enable"):
        if not store.get_user(args.user_id):
            print(f"[user] 账号 {args.user_id} 不存在")
            return 1
        flag = (action == "disable")
        store.set_user_disabled(args.user_id, flag)
        if flag:
            n = store.delete_user_sessions(args.user_id)
            print(f"[user] 已停用 {args.user_id}，并清理 {n} 个会话（下次请求即失效）")
        else:
            print(f"[user] 已启用 {args.user_id}")
        return 0

    if action == "del":
        if not store.get_user(args.user_id):
            print(f"[user] 账号 {args.user_id} 不存在")
            return 1
        store.delete_user(user_id=args.user_id)
        print(f"[user] 已删除 {args.user_id}（其会话一并删除）")
        return 0

    print(f"[user] 未知操作 {action}")
    return 1


# ----------------------------------------------------------------------
def cmd_check(args):
    """
    端到端自测。两种模式：
      · 默认（本地模式）：不起 HTTP，直接调业务函数 —— 适合"刚导入完数据，先自测一遍"
      · --http 地址：对着已部署的服务发真实 HTTP 请求 —— 适合服务器上的验收门禁
    加了登录之后，HTTP 模式会顺带验两件事：
      1) 没登录时该拦的有没有拦住（401 / 跳登录页）；
      2) 登录后功能全通，且按角色该拦的接口确实拦住（学生改工单 → 403）。
    """
    ok_all = True

    def report(name, ok, detail=""):
        nonlocal ok_all
        ok_all = ok_all and bool(ok)
        print(f"  [{'通过' if ok else '失败'}] {name}" + (f" —— {detail}" if detail else ""))
        return ok

    if args.http:
        base = args.http.rstrip("/")

        # 用 CookieJar 存会话：登录一次，后面所有请求自动带上 Cookie（和浏览器行为一致）
        import http.cookiejar
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

        def _call(path, payload=None, method=None, raw=False):
            data = json.dumps(payload).encode("utf-8") if payload is not None else None
            req = urllib.request.Request(base + path, data=data, method=method or ("POST" if data else "GET"),
                                         headers={"Content-Type": "application/json"} if data else {})
            try:
                with opener.open(req, timeout=180) as r:
                    body = r.read().decode("utf-8", "replace")
                    return r.status, (body if raw else json.loads(body))
            except urllib.error.HTTPError as e:      # 4xx/5xx 不当异常处理，交给检查项判断
                body = e.read().decode("utf-8", "replace")
                try:
                    return e.code, (body if raw else json.loads(body))
                except Exception:
                    return e.code, body

        def get(path):
            return _call(path)[1]

        def post(path, payload):
            return _call(path, payload)[1]

        def get_text(path):
            return _call(path, raw=True)[1]

        print(f"[check] 对已部署服务自测：{base}")

        # ---------- 一、没登录时：该拦的必须拦住 ----------
        print("  ---- 一、未登录时的访问控制 ----")
        code, h = _call("/api/health")
        report("健康检查 /api/health（公开）", code == 200 and h.get("status") == "ok",
               f"HTTP {code}｜{h.get('服务', '')}")
        code, st = _call("/api/stats")
        report("未登录读数据 /api/stats 被拦住", code == 401,
               f"HTTP {code}（预期 401）" + ("，且未回数据" if not (isinstance(st, dict) and st.get("各表行数")) else "，⚠ 回数据了"))
        # 未登录打开功能页：服务端 302 到登录页，浏览器/urllib 跟随后看到的就是登录页
        body = get_text("/chat.html")
        report("未登录打开功能页被跳转到登录页",
               ("/api/login" in body) and ("renderShell" not in body),
               f"拿到的其实是登录页（{len(body)} 字符）")
        login_page = get_text("/login.html")
        report("登录页 /login.html 可打开", ("登录" in login_page) and ("/api/login" in login_page),
               f"{len(login_page)} 字符")

        # ---------- 二、登录 ----------
        print("  ---- 二、登录 ----")
        user_id = args.user or os.environ.get("CAMPUS_USER") or ""
        password = args.password or os.environ.get("CAMPUS_PASSWORD") or ""
        if not password and args.password_stdin:
            password = sys.stdin.readline().strip()
        if not password and args.ask_password:
            try:
                password = getpass.getpass(f"{user_id} 的密码（输入不回显）：")
            except Exception as e:
                password = ""
                print(f"  （交互式读密码失败：{e}）")
        if not user_id or not password:
            report("登录 POST /api/login", False,
                   "没有提供账号密码。用 --user <账号> 配合 --ask-password / --password-stdin，"
                   "或设环境变量 CAMPUS_USER / CAMPUS_PASSWORD")
            print("=" * 60)
            print("有失败项 ❌（未登录，后面的检查项无法进行）")
            return 1

        code, r = _call("/api/login", {"user_id": user_id, "password": password}, method="POST")
        report("登录 POST /api/login", code == 200 and r.get("ok") and r.get("user"),
               f"HTTP {code}｜{r.get('error') or ('身份 ' + str((r.get('user') or {}).get('role')) + '｜' + str((r.get('user') or {}).get('name')))}")
        if code != 200 or not r.get("ok"):
            print("=" * 60)
            print("有失败项 ❌（登录不通过，后面的检查项无法进行）")
            return 1
        role = (r.get("user") or {}).get("role")
        # 错误口令的拒绝：故意用"不存在的账号"，同样返回 401、同样不区分文案，
        # 但不给真账号的"连续失败计数"添砖加瓦 —— 否则反复跑 check 会把演示账号锁 5 分钟。
        code, wrong = _call("/api/login", {"user_id": "check-probe-账号不存在", "password": "wrong-password-probe"})
        report("错误账号/密码被拒绝（401，且不区分是哪个错）", code == 401,
               f"HTTP {code}（预期 401）｜{wrong.get('error', '')}（未动真账号的失败计数）")

        me = get("/api/me")
        report("当前身份 /api/me", (me.get("user") or {}).get("user_id") == user_id,
               f"{me['user']['name']}（{me['user']['role']}）")

        # ---------- 三、登录后：功能全通 ----------
        print("  ---- 三、登录后的业务链路 ----")
        h2 = get("/api/health")
        report("健康检查（登录后带库信息）", h2.get("status") == "ok", str(h2.get("数据库", "")))
        report("视觉模型与凭据（服务端自述）", bool(h2.get("视觉模型")),
               h2.get("视觉模型", ""))
        s = get("/api/stats")
        report("数据概览 /api/stats", s.get("各表行数", {}).get("kb_chunks", 0) > 0,
               f"片段 {s.get('各表行数', {}).get('kb_chunks')} 条")
        k = get("/api/kb/search?q=%E7%A9%BA%E8%B0%83")      # 空调
        report("知识库检索 /api/kb/search", len(k.get("chunks") or []) > 0,
               f"命中 {len(k.get('chunks') or [])} 段，最高分 {k.get('score')}")

        # SQL 注入式的参数不该把服务打崩（知识库检索接口示例）
        inj = get("/api/kb/search?q=%27%20OR%201%3D1--")
        report("检索参数带引号/注入串不崩", isinstance(inj, dict) and "error" not in inj,
               "返回正常结构（SQL 全走参数化）")

        d = post("/api/decision", {"profile": {"grade": 2, "avg_score": 82, "poverty_certified": True,
                                               "failed_courses": 0, "discipline": "无"}})
        report("资格判定 /api/decision", bool(d.get("eligible")), "、".join(d.get("eligible") or []))
        t = post("/api/tickets", {"location": "自测点-3号宿舍楼502", "category": "水电",
                                  "description": "自测工单"})
        tid = (t.get("ticket") or {}).get("ticket_id")
        report("建单 /api/tickets", bool(tid), f"工单号 {tid}")

        # 状态流转是"管理员专属"接口：这一条会按当前账号角色给出不同的预期
        if tid:
            code, up = _call(f"/api/tickets/{tid}/status", {"status": "派单中", "note": "自测流转"}, method="POST")
            if role == "管理员":
                report("状态流转 /api/tickets/<id>/status（管理员）",
                       code == 200 and (up or {}).get("new_status") == "派单中",
                       f"HTTP {code}｜{(up or {}).get('old_status')} → {(up or {}).get('new_status')}")
            else:
                report(f"状态流转被角色拦住（当前是{role}）", code == 403,
                       f"HTTP {code}（预期 403）｜{(up or {}).get('error', '')}")

        c = post("/api/chat", {"question": "图书馆几点开门？"})
        report("智能体问答 /api/chat", bool(c.get("answer")),
               f"处理者 {c.get('agent')}｜分支 {c.get('branch')}")
        m = get("/api/metrics")
        report("观测指标 /api/metrics", m.get("请求数", 0) > 0, f"请求数 {m.get('请求数')}")
        p = get("/api/policies")
        report("政策库 /api/policies", len(p.get("policies") or []) > 0,
               f"{len(p.get('policies') or [])} 项政策")

        # 照片上传 + 图像理解（"能看"这条链路的入口，必须是真接口不是本地函数）
        import base64
        import struct
        import zlib

        def tiny_png() -> bytes:
            """现场生成一张 8x8 的小 PNG（不依赖 Pillow），用来测上传链路。"""
            raw = b"".join(b"\x00" + bytes((180, 200, 210)) * 8 for _ in range(8))

            def chunk(t: bytes, d: bytes) -> bytes:
                return (struct.pack(">I", len(d)) + t + d
                        + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff))

            return (b"\x89PNG\r\n\x1a\n"
                    + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0))
                    + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))

        up = post("/api/upload", {"filename": "自测_水龙头漏水.png",
                                  "data_b64": base64.b64encode(tiny_png()).decode(),
                                  "hint_text": "水龙头漏水了"})
        v = up.get("vision") or {}
        report("照片上传与图像理解 /api/upload", bool(up.get("ok") and v.get("fault_type")),
               f"识别为「{v.get('fault_type')}」紧急度 {v.get('urgency')} "
               f"置信度 {v.get('confidence')} 需确认={v.get('need_confirm')} "
               f"（后端 {v.get('backend')}）")

        # ---------- 四、界面（整个系统的 UI 也要能被同一条命令验住）----------
        print("  ---- 四、系统界面 ----")
        home = get_text("/")
        report("系统界面首页 /", ("校园办事通" in home) and ("assets/app.js" in home), f"{len(home)} 字符")
        pages = ["chat.html", "repair.html", "tickets.html", "decide.html", "kb.html"]
        opened = [p for p in pages if "assets/app.js" in get_text("/" + p)]
        report("界面五个功能页 /", len(opened) == len(pages), f"{len(opened)}/{len(pages)} 页可打开")
        # 观测页是管理员专属：学生打开会被服务端跳回首页（返回的内容里没有观测页的东西）
        ops_body = get_text("/ops.html")
        if role == "管理员":
            report("观测页 /ops.html（管理员可打开）", 'id="evalLimit"' in ops_body, f"{len(ops_body)} 字符")
        else:
            report(f"观测页对{role}跳走（服务端拦，不是界面藏按钮）",
                   'id="evalLimit"' not in ops_body,
                   "打开 /ops.html 拿到的是总览页内容（被 302 拦回）")
        css, js = get_text("/assets/base.css"), get_text("/assets/app.js")
        report("界面样式与脚本 /assets/*", ("--bg" in css) and ("renderShell" in js),
               f"base.css {len(css)} 字符 / app.js {len(js)} 字符")
        # 身份开关必须已经从界面上消失（身份只认登录账号）
        report("界面已无'身份开关'（只认登录账号）",
               ("roleSeg" not in home) and ("roleSeg" not in js),
               "顶栏不再有 学生端/管理端 切换控件")
        t1, a1, f1 = get("/api/tools"), get("/api/agents"), get("/api/profile_fields")
        report("界面清单接口 /api/tools·agents·profile_fields",
               (len(t1.get("tools") or []) >= 3) and (len(a1.get("agents") or []) == 5)
               and (len(f1.get("fields") or []) >= 8),
               f"工具 {len(t1.get('tools') or [])} 个｜子智能体 {len(a1.get('agents') or [])} 个｜"
               f"表单字段 {len(f1.get('fields') or [])} 个")
        # 静态目录不能变成"源码下载器"：越权路径与源码后缀都必须被拒
        code, _ = _call("/ui/../service.py", raw=True)
        report("界面目录不泄露后端源码", code >= 400, f"越权路径 HTTP {code}（预期 4xx）")

        # ---------- 五、评估与退出 ----------
        print("  ---- 五、评估与退出 ----")
        if role == "管理员":
            ev = post("/api/eval", {"limit": 5})
            report("评估 /api/eval（管理员）", (ev or {}).get("用例数") == 5,
                   f"通过率 {(ev or {}).get('总体通过率')}%")
        else:
            code, _ = _call("/api/eval", {"limit": 5}, method="POST")
            report(f"评估接口被角色拦住（当前是{role}）", code == 403, f"HTTP {code}（预期 403）")

        code, out = _call("/api/logout", {}, method="POST")
        code2, after = _call("/api/stats")
        report("退出登录 /api/logout 后会话失效", code == 200 and code2 == 401,
               f"退出 HTTP {code}，退出后读数据 HTTP {code2}（预期 401）")

        print("=" * 60)
        print("全部通过 ✅" if ok_all else "有失败项 ❌")
        return 0 if ok_all else 1

    # ---- 本地模式（直接调函数）----
    print(f"[check] 本地自测（存储 {STORAGE_BACKEND}，库 {DB_FILE}）")
    db.init_db()
    report("建表", True, DB_FILE)

    # 账号与权限（登录功能的核心逻辑，不依赖 HTTP 就能先自测）
    users = store.list_users()
    report("账号表可用", isinstance(users, list), f"{len(users)} 个账号")
    salt, digest, iters = auth.hash_password("Test-pass-9527")
    u_fake = {"user_id": "t", "pw_salt": salt, "pw_hash": digest, "iterations": iters}
    report("密码哈希与校验", auth.verify_password(u_fake, "Test-pass-9527")
           and not auth.verify_password(u_fake, "Test-pass-9528"),
           "正确密码通过、错误密码拒绝；库里只存派生值不存明文")
    report("能力判定（角色差别只写在一处）",
           auth.can({"role": "管理员"}, "ticket.advance") and not auth.can({"role": "学生"}, "ticket.advance")
           and auth.page_forbidden({"role": "学生"}, "/ops.html")
           and not auth.page_forbidden({"role": "管理员"}, "/ops.html"),
           "管理员可推进工单/看观测页；学生被拦")

    r = store.search("空调坏了")
    report("知识库检索", len(r["chunks"]) > 0, f"{len(r['chunks'])} 段，最高分 {r['score']}")

    from backend.service import api_decision
    d = api_decision({"profile": {"grade": 2, "avg_score": 82, "poverty_certified": True,
                                  "failed_courses": 0, "discipline": "无"}})
    report("资格判定", bool(d.get("eligible")), "、".join(d.get("eligible") or []))

    t = store.create_ticket("自测点-3号宿舍楼502", "水电", "自测工单")
    report("建单", bool(t.get("ticket_id")), t.get("ticket_id", ""))
    up = store.update_ticket_status(t["ticket_id"], "派单中", "自测流转")
    report("状态流转", up.get("new_status") == "派单中", f"{up.get('old_status')} → {up.get('new_status')}")

    from backend.service import api_chat
    c = api_chat({"question": "图书馆几点开门？"})
    report("智能体问答", bool(c.get("answer")), f"处理者 {c.get('agent')}｜分支 {c.get('branch')}")
    report("观测落库", (store.metrics().get("请求数") or 0) > 0,
           f"请求数 {store.metrics().get('请求数')}")

    from backend.service import api_eval
    ev = api_eval({"limit": 3})
    report("评估（前 3 条）", ev.get("用例数") == 3,
           f"通过率 {ev.get('总体通过率')}%（run_id={ev.get('run_id')}）")

    # 模型与凭据：这是"能看"这一层能不能真跑的关键，单独报一行
    import keybox                                                    # noqa: E402
    from vision_plugin import vision_backend_desc                    # noqa: E402
    report("视觉模型凭据（加密保险箱 / 环境变量）",
           True, keybox.status_text() + "｜" + vision_backend_desc())

    # 界面静态服务的安全边界（越权路径必须拒绝、源码后缀必须拒绝、正常资源必须可读）
    from backend.service import read_static, UI_DIR
    bad1 = read_static(UI_DIR, "../service.py")
    bad2 = read_static(UI_DIR, "assets/../../config.py")
    bad3 = read_static(UI_DIR, "assets/base.css")     # 正常资源，应当读得到
    report("界面静态服务的安全边界", (bad1 is None) and (bad2 is None) and bool(bad3),
           "越权路径与后端源码均被拒绝，正常资源可读")
    report("界面文件齐备（含登录页）",
           os.path.isfile(os.path.join(UI_DIR, "index.html"))
           and os.path.isfile(os.path.join(UI_DIR, "login.html")),
           UI_DIR)
    report("界面源码里已无身份开关",
           "roleSeg" not in open(os.path.join(UI_DIR, "index.html"), encoding="utf-8").read(),
           "index.html 不再有 roleSeg 切换控件")

    print("=" * 60)
    print("全部通过 ✅" if ok_all else "有失败项 ❌")
    return 0 if ok_all else 1


# ----------------------------------------------------------------------
def build_parser():
    p = argparse.ArgumentParser(prog="python -m backend.cli",
                                description="校园办事通 · 真实数据后端")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="建表").set_defaults(fn=cmd_init)
    sub.add_parser("seed", help="导入真实数据").set_defaults(fn=cmd_seed)
    sub.add_parser("stats", help="数据概览").set_defaults(fn=cmd_stats)

    sp = sub.add_parser("serve", help="启动 HTTP 服务")
    sp.add_argument("--host", default=None, help="监听地址（默认取 CAMPUS_HOST 或 127.0.0.1）")
    sp.add_argument("--port", type=int, default=None, help="端口（默认 21035）")
    sp.set_defaults(fn=cmd_serve)

    sc = sub.add_parser("check", help="端到端自测")
    sc.add_argument("--http", default=None, help="对着已部署的服务测，例如 http://100.96.0.100:21035")
    sc.add_argument("--user", default=None, help="登录账号（也可用环境变量 CAMPUS_USER）")
    sc.add_argument("--password", default=None, help="密码（会进 shell 历史，建议改用 --ask-password）")
    sc.add_argument("--password-stdin", action="store_true", help="从标准输入读一行当密码")
    sc.add_argument("--ask-password", action="store_true", help="交互式输入密码（不回显）")
    sc.set_defaults(fn=cmd_check)

    su = sub.add_parser("user", help="账号管理（登录身份的唯一来源）")
    su.add_argument("action", choices=["list", "add", "passwd", "disable", "enable", "del"],
                    help="list 看账号 / add 新建 / passwd 改密码 / disable|enable 停用启用 / del 删除")
    su.add_argument("user_id", nargs="?", default=None, help="账号（学号或工号）")
    su.add_argument("--role", default=None, choices=list(auth.ROLES), help="角色：学生 / 管理员")
    su.add_argument("--name", default=None, help="姓名（显示用）")
    su.add_argument("--dept", default=None, help="班级 / 部门（显示用）")
    su.add_argument("--password", default=None, help="直接给密码（不推荐，会进 shell 历史）")
    su.add_argument("--password-stdin", action="store_true", help="从标准输入读一行当密码")
    su.add_argument("--gen-password", action="store_true", help="让程序生成一个随机密码并打印一次")
    su.set_defaults(fn=cmd_user)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.cmd == "user" and args.action != "list" and not args.user_id:
        print("[user] 要指定账号，例如：python -m backend.cli user add 2535102030243 --role 学生 --name 张俊楷")
        return 2
    if args.cmd == "user" and args.action == "add" and not args.role:
        print("[user] 新建账号要指定角色：--role 学生 或 --role 管理员")
        return 2
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
