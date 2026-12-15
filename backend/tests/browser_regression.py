"""隔离浏览器回归。使用临时数据库和模拟运行时，要求已构建 Java 与 Vue。"""

import os, sys, socket, subprocess, threading, time, uuid, tempfile, urllib.request, json
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from playwright.sync_api import sync_playwright, expect


def main():
    project = Path(__file__).resolve().parents[2]
    os.chdir(project)
    sys.path.insert(0, str(project))
    assert (
        project / "campus-java/target/campus-server.jar"
    ).exists(), "请先构建 Java 项目"
    assert (project / "campus-web/dist/index.html").exists(), "请先构建前端"

    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    root = Path(tmp.name)

    class Fixture(BaseHTTPRequestHandler):
        def do_POST(self):
            q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))[
                "inputs"
            ]["query"]
            if "等待" in q:
                time.sleep(3)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            route = (
                "houqinzhushou"
                if "场地" in q
                else "xuegongzhushou" if "奖学金" in q else "jiaowuzhushou"
            )
            if "分段演示" in q:
                for piece in ("这是**第一段**回答，金额为 2350 元。", "第二段补充了办理依据。", "最后一段包含 👩‍💻 和百分比 12.5%。"):
                    event = dict(event="message", data=dict(text=piece))
                    self.wfile.write(("data: " + json.dumps(event) + "\n\n").encode())
                    self.wfile.flush()
                    if not piece.startswith("最后"):
                        time.sleep(1.6)
                return
            for e in [
                dict(event="workflow_start", data=dict(workflow_name=route)),
                dict(event="message", data=dict(text="测试回答。")),
            ]:
                self.wfile.write(("data: " + json.dumps(e) + "\n\n").encode())

        def log_message(self, *args):
            pass

    def start(handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    fixture = start(Fixture)
    os.environ.update(
        LLM_MODE="agentarts",
        AGENTARTS_ENDPOINT=f"http://127.0.0.1:{fixture.server_port}",
        AGENTARTS_API_KEY="fixture",
        CAMPUS_INTERNAL_TOKEN=uuid.uuid4().hex,
        CAMPUS_STORAGE="sqlite",
        CAMPUS_DB=str(root / "ai.db"),
    )
    import llm

    llm.OPENAI_API_KEY = ""
    from backend import service, db, seed, materials

    materials.VISION_BASE_URL = "http://127.0.0.1/v1"
    materials.VISION_MODEL = "fixture"
    materials._infer = lambda *args: dict(kind="transcript", readable=True, avg_score=86, grade=2)

    db.init_db()
    seed.seed_kb()
    seed.seed_policies()
    ai = start(service.Handler)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = dict(
        os.environ,
        PORT=str(port),
        SERVER_ADDRESS="127.0.0.1",
        CAMPUS_DB=str(root / "java.db"),
        CAMPUS_AI_BASE=f"http://127.0.0.1:{ai.server_port}",
        CAMPUS_WEB_DIR=str(Path("campus-web/dist").resolve()),
    )
    log = (root / "java.log").open("w")
    java = subprocess.Popen(
        ["java", "-jar", str(Path("campus-java/target/campus-server.jar").resolve())],
        cwd=root,
        env=env,
        stdout=log,
        stderr=log,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        for i in range(100):
            if java.poll() is not None:
                raise Exception((root / "java.log").read_text(errors="ignore")[-1300:])
            try:
                if urllib.request.urlopen(url + "/api/health", timeout=1).status == 200:
                    break
            except OSError:
                time.sleep(0.3)
        errors = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel=os.getenv("CAMPUS_BROWSER", "chrome") or None, headless=True
            )
            page = browser.new_page(viewport={"width": 1360, "height": 840})
            page.set_default_timeout(6000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "response",
                lambda r: print("HTTP", r.status, r.url) if r.status >= 400 else None,
            )

            def sign_in(name, target=None):
                target = target or page
                target.goto(url + "/chat")
                target.get_by_placeholder("请输入账号").fill(name)
                target.get_by_placeholder("请输入密码").fill("123456")
                target.locator(".submit-btn").click()
                target.locator(".chat-welcome").wait_for()
                target.wait_for_timeout(600)

            def ask(q):
                page.locator(".chat-input textarea").fill(q)
                page.locator(".chat-input textarea").press("Enter")

            try:
                sign_in("student")
                page.goto(url + "/dashboard")
                assert page.locator(".inbox .el-icon").evaluate("el => getComputedStyle(el).position !== 'absolute'")
                page.get_by_label("说出需求").fill("请假三天谁批？")
                page.get_by_label("发送需求").click()
                expect(page.locator(".origin")).to_contain_text("校内指南直答")
                page.get_by_text("新对话").click()
                ask("你好 👋")
                expect(page.locator(".bot .bubble")).to_contain_text("我是校园办事通助手")
                expect(page.locator(".bot .notice, .bot .refs, .bot .steps")).to_have_count(0)
                page.get_by_role("button", name="开在读证明", exact=True).click()
                expect(page.locator(".bot .bubble").last).to_contain_text("1 个工作日")
                ask("谢谢你！")
                expect(page.locator(".bot .bubble").last).to_contain_text("不客气")
                ask("那要多久？")
                expect(page.locator(".bot .context").last).to_contain_text("在读证明")
                expect(page.locator(".bot .bubble").last).to_contain_text("1 个工作日")
                page.get_by_text("新对话").click()
                ask("你好。请假三天谁批？在读证明多久能开出来？")
                expect(page.locator(".part")).to_have_count(2)
                expect(page.locator(".part").first).to_contain_text("学工")
                page.get_by_text("新对话").click()
                page.get_by_text("跨部门咨询", exact=True).click()
                expect(page.locator(".part")).to_have_count(2)
                expect(page.locator(".part").first).to_contain_text("教务")
                page.get_by_text("新对话").click()
                ask("分段演示")
                stream = page.locator(".msg.bot .answer-text")
                expect(stream).to_contain_text("第一段回答")
                expect(page.locator(".origin")).to_contain_text("正在回答")
                first_node = stream.element_handle()
                expect(stream).to_contain_text("第二段补充")
                expect(stream).to_have_text("这是第一段回答，金额为 2350 元。第二段补充了办理依据。最后一段包含 👩‍💻 和百分比 12.5%。")
                assert first_node.evaluate("el => el.isConnected")
                expect(page.locator(".msg.bot .bubble")).to_have_count(1)
                page.get_by_text("新对话").click()
                ask("分段演示，测试中止")
                expect(stream).to_contain_text("第一段回答")
                page.get_by_role("button", name="停止等待", exact=True).click()
                expect(stream).to_have_count(0)
                expect(page.locator(".bot .bubble")).to_contain_text("已停止等待")
                expect(page.locator(".msg.bot .bubble")).to_have_count(1)
                page.get_by_text("新对话").click()
                ask("按后勤办事指南，校内机动车限速为多少公里每小时？请注明出处。")
                page.get_by_role("button", name="显示全文", exact=True).click(timeout=3000)
                expect(page.locator(".answer-text")).to_have_attribute("aria-busy","false")
                expect(page.locator(".origin")).to_contain_text("校内指南直答")
                expect(page.locator(".bot .bubble")).to_contain_text("20 公里/小时")
                page.locator(".refs summary").click()
                expect(page.locator(".refs")).to_contain_text("校园交通")
                page.get_by_text("新对话").click()
                page.emulate_media(reduced_motion="reduce")
                ask("校内机动车限速多少？")
                expect(page.locator(".answer-text")).to_contain_text("禁止鸣笛")
                expect(page.locator(".answer-text.writing")).to_have_count(0)
                page.emulate_media(reduced_motion="no-preference")
                page.get_by_text("新对话").click()
                ask("等待，场地预约需要提前多久提交？请假三天谁批？")
                expect(page.locator(".part")).to_have_count(1)
                expect(page.locator(".part").first).to_contain_text("学工")
                page.get_by_text("停止等待", exact=True).click()
                expect(page.locator(".part")).to_have_count(2)
                expect(page.locator(".bot .bubble").first).to_contain_text("辅导员")
                expect(page.get_by_text("重新提问", exact=True)).to_have_count(1)
                page.get_by_text("新对话").click()
                ask("等待，场地预约需要提前多久提交？")
                page.get_by_text("保留摘录并停止等待", exact=True).click()
                expect(page.locator(".bot .bubble")).to_contain_text("提前 1 天")
                expect(page.locator(".origin")).to_contain_text("指南摘录")
                page.get_by_text("新对话").click()
                ask("等待，场地预约需要提前多久提交？")
                expect(page.locator(".preview")).to_contain_text("提前 1 天")
                expect(page.locator(".steps .running")).to_contain_text("生成回答")
                page.locator(".origin").wait_for()
                page.locator(".steps summary").click()
                expect(page.locator(".steps")).to_contain_text("检索校内指南")
                page.get_by_text("新对话").click()
                ask("我大二，成绩前8%，能申请国家奖学金吗？")
                expect(page.locator(".bot .bubble").last).to_contain_text("综合")
                ask("综测前9%，没有挂科，无违纪")
                expect(page.locator(".bot .bubble").last).to_contain_text("初步符合")
                expect(page.locator(".bot .context").last).to_contain_text("国家奖学金")
                ask("更正，综测前12%")
                expect(page.locator(".bot .bubble").last).to_contain_text("暂不符合")
                expect(page.locator(".preview")).to_have_count(0)
                page.get_by_text("带入已填条件核对").click()
                expect(page.locator('input[aria-label="综合考评排名"]')).to_have_value("12")
                expect(page.locator('input[aria-label="学习成绩排名"]')).to_have_value("8")
                assert "12" not in page.url.split("/decision")[-1]
                page.goto(url + "/chat")
                page.locator(".suggestion").first.click()
                plan = page.locator(".plan")
                plan.wait_for()
                expect(page.locator(".origin")).to_contain_text("校内指南直答")
                feedback = page.locator(".feedback").first
                expect(feedback).to_contain_text("演示反馈")
                feedback.get_by_text("已解决", exact=True).click()
                expect(feedback).to_contain_text("已记录")
                feedback.get_by_text("撤回", exact=True).click()
                expect(feedback).not_to_contain_text("已记录")
                page.get_by_text("请 AgentArts 详细解答", exact=True).click()
                expect(page.locator(".origin").last).to_contain_text("华为云 AgentArts")
                plan = page.locator(".plan").first
                plan.get_by_text("实习", exact=True).click()
                plan.get_by_text("2", exact=True).click()
                expect(plan).to_contain_text("份数 · 2")
                page.get_by_text("办理在读证明").first.click()
                dialog = page.locator(".el-dialog").filter(visible=True).first
                expect(dialog).to_contain_text("实习")
                expect(dialog.locator("input[type=number]")).to_have_value("2")
                page.keyboard.press("Escape")
                page.get_by_text("新对话").click()
                ask("成绩单每学期免费几份？")
                plan = page.locator(".plan")
                plan.get_by_text("升学", exact=True).click()
                plan.get_by_text("中英文", exact=True).click()
                plan.get_by_text("3", exact=True).click()
                plan.get_by_text("修改", exact=True).last.click()
                plan.get_by_text("1", exact=True).click()
                page.get_by_text("办理成绩单打印").click()
                expect(dialog).to_contain_text("升学")
                expect(dialog).to_contain_text("中英文")
                expect(dialog.locator("input[type=number]")).to_have_value("1")
                page.keyboard.press("Escape")
                page.get_by_text("新对话").click()
                ask("国家奖学金一年多少钱？")
                page.get_by_text("先核对资格").click()
                page.locator(".decision").wait_for()
                expect(page.locator(".decision .fields .el-form-item")).to_have_count(7)
                example = page.get_by_role("button", name="填入示例")
                style = """el => {
                  const s = getComputedStyle(el)
                  return [s.color, s.backgroundColor, s.borderColor, s.boxShadow]
                }"""
                page.mouse.move(0, 0)
                resting = example.evaluate(style)
                example.hover()
                page.wait_for_timeout(350)
                assert example.evaluate(style) == resting
                example.click()
                for selector in (
                    ".el-form-item__label",
                    ".el-input__inner",
                    ".el-textarea__inner",
                    ".el-select__selected-item",
                ):
                    expect(page.locator(".intake " + selector).first).to_have_css(
                        "text-align", "center"
                    )
                assert page.locator(".intake .el-form-item__label").evaluate_all(
                    """labels => labels.every(label => {
                      const range = document.createRange()
                      range.selectNodeContents(label)
                      const text = range.getBoundingClientRect()
                      const item = label.closest('.el-form-item').getBoundingClientRect()
                      return Math.abs(text.left + text.right - item.left - item.right) < 4
                    })"""
                )
                score = page.locator('input[aria-label="学习成绩排名"]')
                box = score.bounding_box()
                score.hover()
                expect(page.locator(".fields .unit").first).to_be_visible()
                assert score.bounding_box() == box
                expect(page.locator(".decision .fields").last.locator(".el-form-item")).to_have_count(1)
                assert page.locator(".decision .fields").last.evaluate(
                    "row => row.firstElementChild.clientWidth === row.clientWidth"
                )

                def run():
                    page.get_by_text("开始判定", exact=True).click()
                    page.locator("article").first.wait_for()

                run()
                expect(page.locator(".result aside")).to_contain_text("不可同时获得")
                expect(page.locator("article")).to_have_count(2)
                expect(page.locator(".result")).not_to_contain_text("[object")
                for w, h in [(1360, 840), (902, 901), (390, 844), (320, 640)]:
                    page.set_viewport_size({"width": w, "height": h})
                    page.wait_for_timeout(350)
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth+1"
                    )
                    assert page.locator(".decision").evaluate(
                        "el=>el.scrollWidth <= el.clientWidth+1"
                    ), w
                page.set_viewport_size({"width": 1360, "height": 840})
                rank = page.locator('input[aria-label="综合考评排名"]')
                rank.fill("")
                expect(page.locator("article")).to_have_count(0)
                run()
                page.locator(".fill button").first.click()
                expect(rank).to_be_focused()
                rank.fill("10.01")
                run()
                expect(page.locator(".result")).to_contain_text("未达条件")
                expect(page.locator(".result aside")).to_have_count(0)
                rank.fill("0")
                page.get_by_text("开始判定", exact=True).click()
                page.locator(".el-form-item__error").wait_for()
                page.goto(url + "/decision")
                page.locator(".decision textarea").fill(
                    "我大二，成绩前8%，综测前9%，无违纪，无挂科，能申请国家奖学金吗？"
                )
                run()
                expect(page.locator("article")).to_have_count(1)
                expect(page.locator("article")).to_contain_text("初步符合")
                page.locator(".pin button").click()
                expect(page.locator(".policies")).to_contain_text("初步符合")
                page.locator(".policies").get_by_text("填写申请").click()
                expect(page.locator(".apply .el-select").first).to_contain_text("国家奖学金")
                expect(page.locator(".apply .material-row")).to_have_count(4)
                page.locator(".apply .el-select").first.click()
                page.locator(".el-select-dropdown__item:visible").filter(has_text="国家助学金").click()
                expect(page.locator(".apply .material-row")).to_have_count(1)
                expect(page.locator(".apply .material-row")).to_contain_text("家庭经济困难认定证明")
                page.get_by_text("保存草稿", exact=True).click()
                page.get_by_text("已保存，可从顶部消息与草稿箱继续填写").wait_for()
                page.keyboard.press("Escape")
                page.get_by_text("移除推荐").click()
                expect(page.locator(".policies")).not_to_contain_text("初步符合")
                page.locator(".policies").get_by_text("材料预审").click()
                photo = page.locator(".decision .intro").screenshot()
                page.locator(".review input[type=file]").set_input_files(
                    {"name": "sample.png", "mimeType": "image/png", "buffer": photo})
                score = page.locator('input[aria-label="学年平均成绩"]')
                page.locator(".review canvas").wait_for()
                with browser.new_page(viewport={"width": 390, "height": 840}) as mobile:
                    mobile.set_default_timeout(8000)
                    sign_in("student", mobile)
                    mobile.get_by_role("button", name="消息与草稿箱").click()
                    mobile.get_by_role("tab").filter(has_text="草稿箱").click()
                    mobile.get_by_text("继续填写", exact=True).click()
                    expect(mobile.locator(".apply .el-select").first).to_contain_text("国家助学金")
                    mobile.set_content('<p style="break-after:page">First</p><p>Second</p>')
                    pdf = mobile.pdf()
                page.locator(".review input[type=file]").set_input_files(
                    {"name": "sample.pdf", "mimeType": "application/pdf", "buffer": pdf})
                expect(page.locator(".review canvas")).to_have_count(2, timeout=12000)
                page.locator(".review").get_by_text("下一页", exact=True).click()
                expect(page.locator(".review")).to_contain_text("2/2")
                page.locator(".review").get_by_text("上一页", exact=True).click()
                expect(page.locator(".review")).to_contain_text("1/2")
                sheet = page.locator(".review .sheet").last
                canvas = sheet.locator("canvas")
                canvas.scroll_into_view_if_needed()
                box = canvas.bounding_box()
                page.mouse.move(box["x"] + 10, box["y"] + 10)
                page.mouse.down()
                page.mouse.move(box["x"] + 60, box["y"] + 30)
                page.mouse.up()
                expect(sheet).to_contain_text("已遮挡 1 处")
                sheet.get_by_text("下一页", exact=True).click()
                expect(sheet).to_contain_text("已遮挡 0 处")
                sheet.get_by_text("上一页", exact=True).click()
                expect(sheet).to_contain_text("已遮挡 1 处")
                page.locator(".review").get_by_text("确认发送预审").click()
                page.locator(".review label").filter(has_text="学年平均成绩").locator("input").check()
                expect(score).to_have_value("")
                page.locator(".review").get_by_text("确认填入 1 项").click()
                expect(score).to_have_value("86")
                page.goto(url + "/dashboard")
                page.get_by_role("button", name="消息与草稿箱").click()
                page.get_by_role("tab").filter(has_text="草稿箱").click()
                page.get_by_text("继续填写", exact=True).click()
                expect(page.locator(".apply .el-select").first).to_contain_text("国家助学金")
                page.locator(".apply .el-input__inner").first.fill("2025-2026")
                page.locator(".apply input[type=file].file-input").set_input_files(
                    {"name":"sample.png","mimeType":"image/png","buffer":photo})
                page.get_by_text("提交申请", exact=True).click()
                page.locator(".applications, .app-list, .app-meta").first.wait_for()
                page.locator(".detail-head").wait_for()
                app_no = page.locator(".detail-head .mono").inner_text()
                def local_post(path, data, token=None):
                    headers = {"Content-Type":"application/json"}
                    if token:
                        headers["Authorization"] = "Bearer " + token
                    with urllib.request.urlopen(urllib.request.Request(url+"/api/"+path, headers=headers,
                            data=json.dumps(data).encode()), timeout=8) as res:
                        return json.load(res)["data"]
                counselor = local_post("auth/login", dict(username="counselor01",password="123456"))["token"]
                local_post("applications/"+app_no+"/action", dict(action="reject", note="请更正学年"), counselor)
                page.reload()
                page.get_by_text("修改并补交", exact=True).click()
                expect(page.locator(".revision")).to_contain_text("请更正学年")
                expect(page.locator(".apply .material-row")).to_contain_text("已保留")
                page.locator(".apply .el-input__inner").first.fill("2026-2027")
                page.get_by_text("确认补交", exact=True).click()
                expect(page.locator(".timeline")).to_contain_text("补交申请")
                expect(page.locator(".detail-head")).to_contain_text(app_no)
                expect(page.locator(".detail-head")).to_contain_text("待审批")
                page.goto(url + "/assistant")
                page.locator(".composer textarea").fill("你好")
                page.locator(".composer textarea").press("Enter")
                expect(page.locator(".bot .bubble")).to_contain_text("我是校园办事通助手")
                page.goto(url + "/assistant")
                page.locator(".composer textarea").fill("你好，我要开两份在读证明用于实习")
                page.locator(".composer textarea").press("Enter")
                page.locator(".match-item").first.get_by_text("去办理").click()
                expect(page.locator(".apply")).to_contain_text("实习")
                expect(page.locator(".apply input[type=number]")).to_have_value("2")
                page.keyboard.press("Escape")
                page.goto(url + "/knowledge")
                page.locator(".registry header button").click()
                expect(page.locator(".registry details")).to_have_count(6)
                page.locator(".guide-card .links button").nth(1).click()
                page.goto(url + "/profile")
                page.locator(".user-chip").click()
                page.get_by_text("开启匿名演示").click()
                expect(page.locator(".role-card-info")).to_have_count(0)
                expect(page.locator(".profile-card")).to_have_count(0)
                page.get_by_role("button", name="退出匿名演示", exact=True).first.click()
                expect(page.locator(".profile-main")).to_contain_text("在读证明与成绩单")
                if os.environ.get("CAMPUS_UI_AUDIT"):
                    for path in ["dashboard", "decision", "assistant", "knowledge", "chat"]:
                        page.goto(url + "/" + path)
                        page.wait_for_timeout(350)
                        for width in (390, 1280):
                            page.set_viewport_size({"width": width, "height": 844})
                            page.wait_for_timeout(350)
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), path
                            page.screenshot(path=str(Path(os.environ["CAMPUS_UI_AUDIT"]) / f"audit-{path}{width}.jpg"))
                page.goto(url + "/decision?topic=全部项目")
                page.locator(".decision textarea").fill("国家奖学金")
                run()
                expect(page.locator("article")).to_have_count(6)
                page.goto(url + "/services")
                lab = page.get_by_role("link", name="实验室机房预约（在新标签页打开）")
                expect(lab).to_have_attribute("href", "https://lab.nebulark.me/")
                expect(lab).to_have_attribute("rel", "noopener noreferrer")
                page.get_by_role("button", name="后勤服务").click()
                search = page.locator(".search input")
                for keyword in ("机房", "实验室预约", "LAB"):
                    search.fill(keyword)
                    expect(lab).to_be_visible()
                    expect(page.locator(".service-card")).to_have_count(1)
                page.context.route(
                    "https://lab.nebulark.me/**",
                    lambda route: route.fulfill(status=200, body="lab"),
                )
                with page.expect_popup() as popup:
                    lab.click()
                expect(popup.value).to_have_url("https://lab.nebulark.me/")
                popup.value.close()
                expect(page).to_have_url(url + "/services")
                expect(page.locator(".el-drawer:visible")).to_have_count(0)
                search.fill("")
                page.get_by_role("button", name="教务服务").click()
                expect(lab).to_have_count(0)
                page.locator(".service-card").filter(has_text="在读证明").first.click()
                expect(page.locator(".el-drawer:visible")).to_contain_text("在读证明")
                # 三个入口都走同一个外链。模拟目标站，校验跳转时不携带提问或身份。
                requests = []
                page.on("request", lambda r: requests.append(r.url.split("?")[0]))
                for path, selector, shortcut in (
                    ("/assistant", ".composer textarea", ".tip-item:has-text('我想预约机房')"),
                    ("/chat", ".chat-input textarea", ".lab-shortcut"),
                ):
                    page.goto(url + path)
                    box = page.locator(selector)
                    box.wait_for()
                    requests.clear()
                    with page.expect_popup() as popup:
                        page.locator(shortcut).click()
                    expect(popup.value).to_have_url("https://lab.nebulark.me/")
                    popup.value.close()
                    entry = page.locator(".lab-entry")
                    expect(entry).to_have_count(1)
                    expect(entry.locator("a")).to_have_attribute("href", "https://lab.nebulark.me/")
                    box.fill("怎么预约实验室？")
                    box.press("Enter")
                    expect(entry).to_have_count(2)
                    expect(entry.last).to_contain_text("在新标签页打开")
                    assert len(page.context.pages) == 1
                    for text in ("那就帮我打开", "我想预约明天下午的机房"):
                        box.fill(text)
                        with page.expect_popup() as popup:
                            box.press("Enter")
                        expect(popup.value).to_have_url("https://lab.nebulark.me/")
                        popup.value.close()
                    expect(entry).to_have_count(4)
                    expect(page).to_have_url(url + path)
                    assert not any(req.endswith(("/ai/chat", "/services/match")) for req in requests)
                    expect(page.locator(".el-dialog:visible")).to_have_count(0)
                    box.fill("我想预约教室")
                    with page.expect_request(
                        lambda r: r.url.split("?")[0].endswith(("/ai/chat", "/services/match"))
                    ):
                        box.press("Enter")
                    expect(entry).to_have_count(4)
                    assert len(page.context.pages) == 1
                page.close()
                page = browser.new_page(viewport={"width": 1280, "height": 860})
                page.set_default_timeout(6000)
                page.on("pageerror", lambda e: errors.append(str(e)))
                sign_in("admin")
                page.goto(url + "/admin/ops")
                expect(page.locator(".pilot")).to_contain_text("师生试用反馈")
                expect(page.locator(".pilot")).to_contain_text("指南直答")
                expect(page.locator(".registry > details")).to_have_count(6)
                expect(page.locator(".registry .issue")).to_have_count(0)
                page.get_by_text("运行离线回归").click()
                expect(page.locator(".eval-result .rate")).to_have_text("100%")
                expect(page.locator(".eval-result")).to_contain_text("材料字段校验")
                assert not errors, errors
                print(
                    "PASS browser: greetings, follow-ups, live steps, dialogue, recommendations, review, offline suite, forms, 4 widths, lab link"
                )
            except Exception:
                print(errors, page.locator("body").inner_text()[-450:])
                raise
            finally:
                browser.close()
    finally:
        java.terminate()
        java.wait(timeout=12)
        log.close()
        ai.shutdown()
        ai.server_close()
        fixture.shutdown()
        fixture.server_close()
        db.close_connection()
        tmp.cleanup()


if __name__ == "__main__":
    main()
