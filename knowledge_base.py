# -*- coding: utf-8 -*-
"""
knowledge_base.py —— 知识库（RAG 的检索端）
================================================================
【这个文件干什么】
把 data/kb/*.md 里的办事指南文档，变成可以"按问题检索"的知识库。三件事：
  1) 加载与切分：读文档 → 按标题分节 → 按长度切块（带重叠）→ 每块一个 Chunk
  2) 建索引：对每块做中文分词，统计词频/文档频率（BM25 需要的两个量）
  3) 检索与命中测试：给一个问题，返回最相关的 TopK 片段 + 最高分

【为什么用 BM25 而不是向量检索】
向量检索需要 embedding 模型（要联网、要算力）。BM25 是纯统计的检索算法，
零依赖、可解释（能说清楚"为什么这一块被检索到"），对"办事指南"这种
关键词明确的场景效果足够好。在 AgentArts 上，这一层被平台的"知识库"替代，
但"分段策略、TopK、命中阈值"这三个参数是相通的，答辩时可以直接讲。

【和 AgentArts 的对应关系】
  层级分段切分  <->  load_documents() + split_into_chunks()
  命中测试      <->  hit_test()
  知识库节点    <->  workflow.py 里的 RetrieveNode
================================================================
"""

import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field

from config import KB_DIR, CHUNK_SIZE, CHUNK_OVERLAP, TOP_K, HIT_THRESHOLD


# ----------------------------------------------------------------------
# 一、数据结构
# ----------------------------------------------------------------------
@dataclass
class Chunk:
    """知识库里的一个片段（检索的最小单位）。"""
    chunk_id: str        # 片段编号，如 "jw-01#2"
    doc_id: str          # 所属文档，如 "jw-01"
    title: str           # 文档标题，如《教务处办事指南》
    category: str        # 业务分类（教务/学工/后勤/图书馆/校园卡），多智能体路由时用
    section: str         # 所属小节标题，如 "一、选课与退课"
    text: str            # 片段正文
    score: float = 0.0   # 检索得分（检索后填充）


@dataclass
class KnowledgeBase:
    """知识库：片段集合 + BM25 索引。"""
    chunks: list = field(default_factory=list)
    df: Counter = field(default_factory=Counter)   # 词 -> 出现在多少个片段中（文档频率）
    avg_len: float = 0.0                            # 片段平均长度（BM25 归一化用）
    N: int = 0                                      # 片段总数

    # ---------- 构建 ----------
    def build(self, kb_dir: str = KB_DIR):
        """加载目录下所有 .md 文档并建立索引。"""
        self.chunks = []
        for fn in sorted(os.listdir(kb_dir)):
            if fn.endswith(".md"):
                self._load_one_doc(os.path.join(kb_dir, fn))
        self._build_index()
        return self

    def _load_one_doc(self, path: str):
        """
        读取一篇文档，按 markdown 标题切成"节"，再把每节切成"块"。
        文档约定格式（我们的语料都遵守）：
            # 文档标题
            <!-- category: 教务 -->
            ## 小节标题
            正文……
        """
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        doc_id = os.path.splitext(os.path.basename(path))[0]

        # 第一行 "# xxx" 作为文档标题
        m = re.search(r"^#\s+(.+)$", raw, re.M)
        title = m.group(1).strip() if m else doc_id

        # 文档里的分类标记 <!-- category: 教务 -->，用于多智能体路由
        mc = re.search(r"<!--\s*category:\s*([^\s]+)\s*-->", raw)
        category = mc.group(1).strip() if mc else "通用"

        # 按二级标题分节（保留标题文字，检索时标题也算内容的一部分）
        sections = re.split(r"^##\s+", raw, flags=re.M)
        for si, sec in enumerate(sections[1:], start=1):   # sections[0] 是文档头，跳过
            lines = sec.strip().split("\n")
            section_title = lines[0].strip()
            body = "\n".join(lines[1:]).strip()
            if not body:
                continue
            for ci, piece in enumerate(self._split(body), start=1):
                self.chunks.append(Chunk(
                    chunk_id=f"{doc_id}#{si}-{ci}",
                    doc_id=doc_id, title=title, category=category,
                    section=section_title,
                    text=f"【{section_title}】{piece}",   # 把小节标题拼进正文，提升召回
                ))

    @staticmethod
    def _split(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list:
        """
        按长度切块，块与块之间保留 overlap 个字符的重叠。
        为什么要重叠？——如果答案正好跨在两块的交界处，不重叠就会两边都答不全。
        （这就是官方文档里强调的"分段策略影响检索质量"。）

        另一条踩过的坑：源文档里为了排版好看，把一句话折成了好几行。
        如果保留这些换行，后面按"行"挑句子时就会把一句话切成碎片，导致答案选不全。
        所以这里先把段内的单个换行去掉，把整节拼成连贯的一段文字。
        """
        text = re.sub(r"[ \t]*\n[ \t]*", "", text)   # 去掉段内折行（中文段落内换行无意义）
        text = re.sub(r"\n{2,}", "\n", text).strip()
        if len(text) <= size:
            return [text]
        pieces, start = [], 0
        while start < len(text):
            pieces.append(text[start:start + size])
            if start + size >= len(text):
                break
            start += size - overlap
        return pieces

    def _build_index(self):
        """统计文档频率与平均长度，为 BM25 打分做准备。"""
        self.df = Counter()
        total_len = 0
        for ch in self.chunks:
            terms = set(tokenize(ch.text))
            for t in terms:
                self.df[t] += 1
            total_len += len(tokenize(ch.text))
        self.N = len(self.chunks)
        self.avg_len = (total_len / self.N) if self.N else 1.0

    # ---------- 检索 ----------
    def search(self, query: str, top_k: int = TOP_K, category: str = None) -> list:
        """
        BM25 检索。参数：
          query    —— 用户问题
          top_k    —— 返回前几个片段
          category —— 只在这个分类里检索（多智能体场景：教务助手只查教务库）
        返回：按得分从高到低排序的 Chunk 列表（每个 Chunk 的 .score 已填好）
        """
        q_terms = tokenize(query)
        if not q_terms:
            return []

        candidates = self.chunks
        if category:
            candidates = [c for c in candidates if c.category == category] or self.chunks

        k1, b = 1.5, 0.75        # BM25 的两个经验参数：k1 控制词频饱和，b 控制长度归一化
        scored = []
        for ch in candidates:
            tf = Counter(tokenize(ch.text))
            dl = sum(tf.values()) or 1
            score = 0.0
            for t in q_terms:
                if t not in tf:
                    continue
                idf = math.log(1 + (self.N - self.df.get(t, 0) + 0.5) / (self.df.get(t, 0) + 0.5))
                score += idf * (tf[t] * (k1 + 1)) / (tf[t] + k1 * (1 - b + b * dl / self.avg_len))
            if score > 0:
                ch.score = round(score, 4)
                scored.append(ch)

        scored.sort(key=lambda c: c.score, reverse=True)
        return scored[:top_k]

    def hit_test(self, query: str, category: str = None) -> dict:
        """
        命中测试：这是 AgentArts 知识库里真实存在的功能名。
        返回结构：
          {"hit": 是否命中, "score": 最高分, "chunks": [命中的片段...]}
        判断规则：最高分 >= HIT_THRESHOLD 才算命中；否则工作流走"未命中分支"。
        为什么要有这个判断？——避免模型在没有依据时瞎编（幻觉的主要来源）。
        """
        chunks = self.search(query, TOP_K, category)
        top = chunks[0].score if chunks else 0.0
        return {"hit": top >= HIT_THRESHOLD, "score": top, "chunks": chunks}


# ----------------------------------------------------------------------
# 二、中文分词（零依赖版）
# ----------------------------------------------------------------------
def tokenize(text: str) -> list:
    """
    极简中文分词器：把句子切成"单字 + 双字组合"，并保留英文/数字词。
    例："选课流程" -> ['选','选课','课','课流','流','流程',...,'选课流程'? 不，不含整词]
    这样做的好处：不用装 jieba（零依赖），对中文检索效果也够用；
    坏处：词表会比较大，但对几千个片段的知识库完全没压力。
    """
    text = text.lower()
    tokens = []
    # 英文/数字词整体保留（如 "wifi"、"2026"、"a1"）
    for w in re.findall(r"[a-z0-9_]+", text):
        tokens.append(w)
    # 中文字符做单字 + 双字切分
    zh = re.findall(r"[\u4e00-\u9fff]", text)
    for i, ch in enumerate(zh):
        tokens.append(ch)
        if i + 1 < len(zh):
            tokens.append(ch + zh[i + 1])
    return tokens


# ----------------------------------------------------------------------
# 三、模块级快捷函数
# ----------------------------------------------------------------------
_default_kb = None


def get_kb() -> KnowledgeBase:
    """全局单例知识库（第一次调用时构建，之后复用）。"""
    global _default_kb
    if _default_kb is None:
        _default_kb = KnowledgeBase().build()
    return _default_kb


def kb_stats() -> dict:
    """知识库统计信息，给观测面板/答辩材料用。"""
    kb = get_kb()
    cats = Counter(c.category for c in kb.chunks)
    return {
        "文档数": len({c.doc_id for c in kb.chunks}),
        "片段数": kb.N,
        "分类分布": dict(cats),
        "平均片段长度": round(kb.avg_len, 1),
        "词表大小": len(kb.df),
    }
