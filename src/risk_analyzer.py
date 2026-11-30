"""模块 2：风险分级标注。

产品视角：
    对应 e签宝 JD 的「智能审查」能力。风险分级（high/medium/low）
    是「让法务能在 30 秒内定位重点」的产品设计，而不是炫技。
    分级标准写死在 Prompt 里 = 业务规则可审计、可迭代。
"""
from __future__ import annotations

from .llm_client import LLMClient, parse_json_response
from .prompts import RISK_SYSTEM, RISK_USER

VALID_LEVELS = ("high", "medium", "low")


def analyze_risks(contract_text: str, llm: LLMClient) -> list[dict[str, str]]:
    """识别合同风险条款并分级，结果按严重程度排序。

    Returns:
        [{"clause", "risk_level", "reason", "suggestion"}, ...]
    """
    prompt = RISK_USER.format(contract_text=contract_text)
    raw = llm.chat(RISK_SYSTEM, prompt, task="risk")
    data = parse_json_response(raw)

    if not isinstance(data, list):
        raise ValueError("风险标注结果应为 JSON 数组")

    # 数据清洗：过滤掉等级非法的条目，保证下游渲染不崩
    cleaned = [
        item for item in data
        if isinstance(item, dict) and item.get("risk_level") in VALID_LEVELS
    ]
    order = {level: index for index, level in enumerate(VALID_LEVELS)}
    cleaned.sort(key=lambda item: order[item["risk_level"]])
    return cleaned
