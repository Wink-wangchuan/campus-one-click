"""限定到单个小节的常见咨询。只从当前知识库提取完整原句。"""
import re
import unicodedata

# 文档、小节、原句开头和问法。答案随入库资料变化，不另存金额、时限等数值。
_HOURS = r"(?:的)?(?:几点(?:开门|关门|开|关|营业|打烊)|什么时候(?:开门|关门|营业)|营业时间|开放时间)"
_RULES = (
    ("hq-03", "校园交通、停车与安全", "校园内机动车限速",
     r"(?:在)?(?:学校内?|校内|校园内?|校区内)(?:的)?(?:机动车|汽车|车辆|开车)(?:在校内)?(?:的)?"
     r"(?:限速|最高限速|最高时速|车速限制|最高车速)(?:为|是)?(?:多少|几)?(?:公里每小时|公里/小时|公里|码)?"
     r"|机动车(?:(?:在)?(?:校内|校园内))?(?:的)?限速(?:为|是)?多少"),
    ("hq-03", "快递、超市、浴室与洗衣", "快递驿站位于",
     r"(?:学校|校园|校内)?快递驿站(?:在哪里|在哪|位置|取件需要什么|" + _HOURS + ")"),
    ("hq-03", "快递、超市、浴室与洗衣", "快递到站后一般保留",
     r"(?:学校|校园|校内)?快递(?:驿站|到站后)?(?:可以|能)?(?:保留|放|存放)(?:几天|多久)"),
    ("hq-03", "快递、超市、浴室与洗衣", "校内超市营业时间",
     r"(?:学校|校园|校内)超市" + _HOURS),
    ("hq-03", "食堂与生活服务", "第一食堂开放时间",
     r"(?:学校|校内)?(?:第?[一二12])?食堂" + _HOURS),
    ("xk-05", "补办与临时卡", "补办期间可申请临时卡",
     r"(?:校园卡)?(?:补办期间)?临时(?:校园)?卡(?:的)?(?:有效期(?:是|为|有)?(?:多久|几天|多少天)?"
     r"|(?:能|可以)(?:用|使用)(?:几天|多久|多少天)|有效期和消费用途)"),
    ("xk-05", "补办与临时卡", "临时卡需交押金",
     r"临时(?:校园)?卡(?:要交|需交|要|需要)?(?:多少(?:钱)?押金|押金(?:是|为)?多少(?:钱)?)"),
    ("xk-06", "宿舍水电计费", "学校每月公布各宿舍水电用量",
     r"(?:宿舍)?水电(?:费|明细公布后对费用)(?:有异议|存在异议)(?:几天|多少天|多久)内(?:可以|可|能)?(?:向后勤)?申请复核"),
    ("xk-06", "校园网缴费", "缴费后一般",
     r"校园网(?:缴费|充值)后(?:一般)?(?:多久|多长时间|几分钟)(?:能|可以|才能)?开通"),
    ("ts-04", "借阅规则", "本科生每次最多借阅",
     r"(?:图书馆)?本科生(?:在图书馆)?(?:每次|一次)?(?:最多)?(?:能|可|可以)?(?:最多)?借(?:阅)?(?:几|多少)(?:册|本)(?:书)?(?:普通借期多久)?"),
    ("ts-06", "查收查引", "论文收录引用证明",
     r"(?:图书馆的?)?(?:论文)?查收查引(?:一般|通常)?(?:多久|几天)(?:能|可以)?出结果"),
    ("jw-06", "转专业与转学", "转专业一般在第一学年",
     r"转专业(?:对)?(?:第一学期)?(?:平均学分|平均)?绩点(?:的)?(?:要求|下限|最低要求)?(?:是|为|要|需要)?(?:多少|几点|多高)"),
    ("jw-06", "毕业资格审核", "毕业审核在第",
     r"(?:三年制)?毕业(?:资格)?审核(?:一般)?(?:什么时候|第几周)(?:开始|启动)"),
)


def match(question, kb):
    if len(question) > 100:
        return None
    q = unicodedata.normalize("NFKC", question)
    q = re.sub(r"\s+", "", q).rstrip("。?!")
    q = re.sub(r"^(?:你好,?)?(?:请问一下|请问|我想知道|想问一下)?[,]?", "", q)
    q = re.sub(r"[。?,]?(?:请)?(?:附上?|注明|列出|给出)(?:指南|资料)?出处$", "", q).rstrip("。?")
    if re.search(r"[?。!]", q):
        return None
    named = re.match(r"^(?:请)?(?:按|根据|依据|查|查询)《?([\u4e00-\u9fff]{2,16}?指南)》?,?", q)
    stem = (q[named.end():] if named else q).replace(",", "").rstrip("呢呀啊")
    for doc, section, anchor, pattern in _RULES:
        if not re.fullmatch(pattern, stem):
            continue
        matches = set()
        for chunk in kb.chunks:
            if not chunk.doc_id.startswith(doc + "_") or not chunk.section.endswith(section):
                continue
            filename = chunk.doc_id.split("_", 1)[1]
            if named and named[1] not in (filename, chunk.title):
                continue
            content = chunk.text.removeprefix(f"【{chunk.section}】")
            for sentence in re.findall(r"[^。！？\n]+。", content):
                if sentence.strip().startswith(anchor):
                    matches.add((filename, chunk.section, sentence.strip()))
        if len(matches) == 1:
            title, heading, answer = matches.pop()
            return dict(answer=answer, doc=title, doc_id=doc, section=heading)
    return None


def directed_query(question, guide):
    """提供路由线索，不发送答案或本地检索正文。"""
    if not guide or guide["doc_id"].split("-")[0] not in ("hq", "ts", "xk"):
        return question
    return f"请后勤助手查阅《{guide['doc']}》{guide['section']}，回答并注明出处。\n{question}"


def missing_answer(answer):
    return bool(re.search(r"未(?:能)?(?:查到|找到|检索到|提及|提供|查询到)|没有(?:检索到|查到|找到|提及)|无法(?:确认|提供|给出)", answer))
