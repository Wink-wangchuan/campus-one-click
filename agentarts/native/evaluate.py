"""真实运行时的只读回归。每题独立会话，绕开应用内的 FAQ 快速路径。"""

import argparse
import json
import re
import time

import llm

LOOKUP = "xiaoyuanzhinansucha"
CASES = [
    ("我想预约机房", LOOKUP, ("https://lab.nebulark.me/", "未创建预约")),
    (
        "专科国家助学金每学期分几档，分别多少钱？",
        LOOKUP,
        ("每学期", "特困2350元", "困难1850元", "一般困难1400元", "参考", "奖助学金"),
    ),
    ("图书馆几点开门？", LOOKUP, ("8:00", "22:00", "ts-04")),
    ("会议室预约要提前几天？", "houqinzhushou", ("提前", "1天", "场地")),
    (
        "请问图书馆国庆节也按平时的时间开门吗？",
        "houqinzhushou",
        ("节假日", "通知", "图书馆"),
    ),
    ("请假三天以内由谁审批？", "xuegongzhushou", ("辅导员", "学工")),
    ("机房电脑坏了怎么报修？", "houqinzhushou", ("报修", "后勤")),
]


def score(reply, route, facts):
    text = re.sub(r"[\s*,，]", "", reply["answer"]).replace("一天", "1天")
    urls = re.findall(r"https?://[^\s，。！？）)]+", reply["answer"])
    entry = "https://lab.nebulark.me/"
    return {
        "route": reply["workflow"] == route,
        "facts": all(part in text for part in facts),
        "entry": urls == [entry] if entry in facts else "lab.nebulark.me" not in text,
        "source": entry in facts or "出处" in text or "《" in text,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", required=True, action="store_true", help="将产生真实的云端推理调用"
    )
    options = parser.parse_args()
    runtime = llm.get_llm()
    if not options.live or not isinstance(runtime, llm.AgentArtsLLM):
        parser.error("请在配置好 AgentArts 的服务环境运行，设置 LLM_MODE=agentarts。")
    passed = 0
    for q, route, facts in CASES:
        start = time.monotonic()
        try:
            result = runtime.invoke(q)
            checks = score(result, route, facts)
            passed += int(all(checks.values()))
            print(
                json.dumps(
                    dict(
                        question=q,
                        workflow=result["workflow"],
                        checks=checks,
                        seconds=round(time.monotonic() - start, 2),
                    ),
                    ensure_ascii=False,
                ),
                flush=True,
            )
        except RuntimeError:
            print(q, "调用未成功", flush=True)
    print(f"通过 {passed}/{len(CASES)}")
    return int(passed != len(CASES))


if __name__ == "__main__":
    raise SystemExit(main())
