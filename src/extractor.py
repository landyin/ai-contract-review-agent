"""模块 1：关键条款提取。

产品视角：
    对应 e签宝 JD 的「智能提取」能力。核心不是调一次 LLM，
    而是「输出结构稳定 + 不编造」—— 这是 toB 场景能不能用的前提。
    所以我们在 Prompt 里强制 null 表达缺失，并在代码层再兜一次字段补全。
"""
from __future__ import annotations

from .llm_client import LLMClient, parse_json_response
from .prompts import EXTRACT_SYSTEM, EXTRACT_USER

REQUIRED_FIELDS = [
    "party_a", "party_b", "amount", "sign_date",
    "effective_date", "expiry_date", "breach_clause", "governing_law",
]


def extract_clauses(contract_text: str, llm: LLMClient) -> dict[str, str | None]:
    """从合同文本抽取关键条款，返回结构固定的字典。

    Args:
        contract_text: 合同全文（建议先脱敏）
        llm:           LLM 客户端（自动判断真实/mock 模式）

    Returns:
        键为 REQUIRED_FIELDS 的字典，缺失字段值为 None。
    """
    prompt = EXTRACT_USER.format(contract_text=contract_text)
    raw = llm.chat(EXTRACT_SYSTEM, prompt, task="extract")
    data = parse_json_response(raw)

    # 代码层兜底：LLM 偶尔会漏字段，补齐为 None，保证下游结构稳定
    if not isinstance(data, dict):
        raise ValueError("条款提取结果应为 JSON 对象")
    return {field: data.get(field) for field in REQUIRED_FIELDS}
