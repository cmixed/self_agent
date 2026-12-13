"""输出方式自动判定（工作台「自动」档）。

**为什么要有这一层**：生成内容与直接输出原文是两条完全不同的执行路径——
前者进 Agent Graph（Planner → Writer → Validator），后者是确定性的「选文档 + 读原文件」，
不经过模型改写。两条路径在建任务前就分岔，没有「跑到一半再换」的可能，所以判定必须
发生在派发之前。

**判定交给模型，而不是关键词**：用户说的是「把那份文档一字不改给我」，规则表永远
补不全同义说法；而判错一次的代价相反且不对称——该给原文却写了长文，用户要重跑一遍
（几万 token）；该生成却给了原文，用户还得再提一次。模型读一遍任务描述的成本（约
60 token 出参）远低于一次误判，因此这里**每次都判**，不做规则前置。

判定失败不阻断任务：回退「生成内容」，并把理由写进 profile，前端能看见发生了什么。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.core.logging import get_logger
from app.llm.base import ChatMessage, LLMProvider
from app.prompts import render_prompt

logger = get_logger(__name__)

ResolvedOutputMode = Literal["generate", "verbatim"]

# 「自动」档的三种来源：模型判定、前置守卫改判、模型失败回退。
# 回显给前端，便于解释「为什么这次走了另一条路」。
DecisionSource = Literal["llm", "guard", "fallback"]


class OutputModeChoice(BaseModel):
    """模型的判定结果（结构化输出，字段收敛到两个）。"""

    mode: ResolvedOutputMode = "generate"
    reason: str = Field(default="", max_length=80)


class OutputModeDecision(BaseModel):
    """对外暴露的判定结论。"""

    mode: ResolvedOutputMode
    reason: str = ""
    source: DecisionSource = "llm"


class OutputModeResolver:
    """把「自动」解析成具体的 generate / verbatim。

    无模型（未配置 provider）时永远判 generate——自动档不能把任务卡死。
    """

    def __init__(self, llm: LLMProvider | None = None) -> None:
        self._llm = llm

    async def decide(
        self,
        query: str,
        *,
        retrieval_mode: str = "all",
        has_documents: bool = True,
    ) -> OutputModeDecision:
        """判定本次应当走哪条路径。

        两个前置守卫优先于模型：不检索、范围内没有文档时，原文输出根本无从谈起，
        没必要花一次调用去问。
        """
        if retrieval_mode == "none":
            return OutputModeDecision(
                mode="generate",
                reason="本次不检索知识库，无法输出原文",
                source="guard",
            )
        if not has_documents:
            return OutputModeDecision(
                mode="generate",
                reason="检索范围内没有文档，改为生成内容",
                source="guard",
            )
        if self._llm is None:
            return OutputModeDecision(
                mode="generate",
                reason="未配置模型，自动判定按生成内容执行",
                source="guard",
            )

        messages = [
            ChatMessage(role="system", content=render_prompt("output_mode.md")),
            ChatMessage(role="user", content=f"用户的原始任务描述：\n{query}"),
        ]
        try:
            choice = await self._llm.chat_structured(
                messages,
                OutputModeChoice,
                temperature=0.0,
                max_retries=1,
            )
        except Exception as exc:  # 判定失败不阻断任务
            logger.warning(
                "输出方式自动判定失败，回退生成内容",
                extra={
                    "event": "output_mode_decide_failed",
                    "status": "warning",
                    "error": str(exc),
                },
            )
            return OutputModeDecision(
                mode="generate",
                reason="自动判定失败，按生成内容执行",
                source="fallback",
            )

        return OutputModeDecision(
            mode=choice.mode,
            reason=(choice.reason or "").strip()[:60],
            source="llm",
        )
