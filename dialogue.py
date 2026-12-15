"""仅处理语义明确的整句短对话。包含业务条件的句子留给原有工作流。"""
import re
import unicodedata


ANSWERS = {
    "greeting": "你好！我是校园办事通助手。你可以问我奖助政策、办事材料和办理时间，也可以直接说想办什么事。",
    "presence": "在的！你想咨询哪件事？直接告诉我就好。",
    "identity": "我是校园办事通的 AI 助手，能帮你查校内指南、核对申请条件，也能带你找到办事入口。",
    "help": "你可以直接问“在读证明多久能开出来”，或告诉我年级和排名，核对奖助条件。想预约机房，说“我想预约机房”就能前往 LabWise。",
    "thanks": "不客气！有需要随时问我。",
    "ack": "好的，有其他问题也可以接着问。",
    "bye": "再见，祝你今天一切顺利！",
    "reset": "好的，接下来我们从新问题开始。你想了解什么？",
    "clarify": "你想办理哪件事？比如开在读证明、申请奖学金或补办校园卡。告诉我事项名称，我就能继续帮你。",
    "scope": "我主要帮你处理校园事务。你可以问我办事流程、奖助政策、宿舍报修或图书馆服务。",
}

# 只忽略常见寒暄标点与表情，不丢弃数字、否定词、金额和其他业务限定。
_DECORATION = re.compile(r"[\s,.!?:;、。~…👋🙏😊🙂😄🤝👍🏻-🏿\ufe0f]+")
_GREETING = r"(?:你好|您好|哈[喽啰罗]|嗨|嘿|早上好|上午好|中午好|下午好|晚上好|早安|早|hi+|hello+|hey|goodmorning|goodevening)"
_PREFIX = re.compile(
    r"^(?:(?:你好|您好|哈[喽啰罗]|嗨|在吗|在嘛|早上好|上午好|中午好|下午好|晚上好|谢谢[你您]?|多谢|辛苦了|"
    r"(?:hello|hi|hey)(?![a-z]))[呀啊哇啦]?[\s,，.。？?!！~～、👋🙏😊🙂\ufe0f]*){1,3}", re.I)
_RULES = (
    ("bye", r"(?:(?:谢谢你?|好[的嘞]?))?(?:再见|拜拜|再会|回头见|下次见|晚安|bye(?:bye)?|goodbye)(?:啦|了|谢谢你?)?"),
    ("reset", r"(?:重新开始|换个话题|换个问题|忘记之前的(?:话题|问题|对话)|不沿用上文)"),
    ("thanks", r"(?:好[的嘞]?|嗯嗯?)?(?:(?:非常|真的|太)?(?:谢谢(?:您|你)?|感谢(?:您|你)?|多谢|辛苦(?:你|您)?了|thanks?|thankyou)[啦啊呀了哈]*){1,3}"),
    ("ack", r"(?:好[的嘞哒]|好的好的|好|嗯嗯?|哦哦?|收到|明白了?|了解了?|我知道了|知道了|没问题|ok(?:ay)?|太棒了|真棒|真不错|你真棒|厉害了?|不用了|没事了)"),
    ("presence", r"(?:请问)?(?:你|您|有人|助手|小助手)?(?:在不在|在吗|在嘛|在么|在线吗|还在吗|能听到我吗)[呀啊]?"),
    ("identity", r"(?:请问)?(?:你是谁[呀啊呢]?|您是谁|你是干什么的|你叫什么(?:名字)?|你的名字(?:是什么)?|你是(?:机器人吗|真人吗|ai吗|什么助手)|介绍一下你自己|自我介绍(?:一下)?|whoareyou)"),
    ("help", r"(?:请问)?(?:你(?:都)?(?:能|可以|会)?(?:做什么|帮我(?:做)?什么|干什么|干嘛|办什么事|提供哪些服务|办理哪些业务)|"
             r"你(?:有什么用|有什么功能|有哪些功能|会什么)|有什么功能|怎么使用你|使用帮助|帮助|功能介绍|help|whatcanyoudo)[呀呢啊]?"),
    ("clarify", r"(?:请问|请问一下|(?:我想|我要|想)(?:办事|咨询一下|咨询|问一下|问个问题)|我有(?:一)?个问题|帮帮我|能帮我吗|有人能帮我吗|有个问题|怎么办理|需要哪些材料|需要什么材料|要多久|多少钱|怎么申请|在哪办|多久|几天)"),
    ("greeting", rf"(?:(?:小助手|助手|校园办事通|老师)?{_GREETING}[啊呀哇呐嘛]?){{1,3}}(?:小助手|助手|校园办事通)?|你好吗|最近好吗|你好不好|howareyou"),
    # 明确的校外请求才引导回校园服务，避免“天气影响考试吗”等真实问题被截走。
    ("scope", r"(?:(?:帮我|给我|请|可以|能不能|我想听)?(?:讲|说|写|来)(?:一个|一首|个|首|段)?(?:笑话|故事|诗|歌|冷笑话)|"
              r"(?:今天|明天|后天|最近|现在)?(?:的)?(?:天气|股市)(?:预报|如何|怎样|怎么样|好吗|好不好|是什么样的)?|"
              r"(?:今天|明天|后天)(?:会不会下雨|会下雨吗|下雨吗|几度)|聊聊天|陪我聊聊天|你会唱歌吗|推荐一部电影|tellmeajoke)(?:吧|吗|呀)?"),
)
_PATTERNS = [(kind, re.compile(pattern)) for kind, pattern in _RULES]


def classify(question):
    if len(question) > 100:
        return ""
    normalized = unicodedata.normalize("NFKC", question).casefold()
    text = _DECORATION.sub("", normalized)
    if not text:
        return "greeting" if "👋" in normalized else "clarify"
    # 先去掉分隔明确的寒暄，以兼容 “Hello, 你是谁” 和 “Hi, what can you do”。
    core = _DECORATION.sub("", _PREFIX.sub("", normalized))
    for candidate in dict.fromkeys((text, core)):
        for kind, pattern in _PATTERNS:
            if pattern.fullmatch(candidate):
                return kind
    return ""


def without_greeting(question):
    """把礼貌前缀和实际诉求分开，保留整句寒暄的原意。"""
    text = question.strip()
    match = _PREFIX.match(text)
    if not match or classify(text):
        return text
    return text[match.end():] or text
