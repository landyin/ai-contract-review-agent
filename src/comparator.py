"""模块 3：多版本比对。

产品视角：
    对应 e签宝 JD 的「智能比对」能力。比对不是逐字 diff，
    而是「关键字段级语义比对」—— 法务真正关心的是「金额/主体/期限/违约责任改了没」。
    这是一个典型的产品取舍：牺牲全量信息，换可读性。
"""
from __future__ import annotations

import json

from .llm_client import LLMClient, parse_json_response
from .prompts import COMPARE_SYSTEM, COMPARE_USER


def compare_versions(
    clauses_v1: dict[str, str | None],
    clauses_v2: dict[str, str | None],
    llm: LLMClient,
) -> list[dict[str, str]]:
    """对比两版合同的关键条款差异。

    Returns:
        [{"field", "before", "changed_to", "impact"}, ...]；无差异返回空列表。
    """
    prompt = COMPARE_USER.format(
        clauses_v1=json.dumps(clauses_v1, ensure_ascii=False),
        clauses_v2=json.dumps(clauses_v2, ensure_ascii=False),
    )
    raw = llm.chat(COMPARE_SYSTEM, prompt, task="compare")
    data = parse_json_response(raw)
    if not isinstance(data, list):
        raise ValueError("版本比对结果应为 JSON 数组")
    return data
