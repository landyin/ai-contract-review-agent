"""LLM 调用层：真实 API 与 mock 双模式。

为什么这样设计？
    1. 面试官 clone 项目后，没有 API Key 也能一键跑通全流程 —— 降低演示门槛。
    2. mock 不是返回固定答案，而是内置了一套「规则抽取引擎」，
       因此评测脚本得到的准确率是真实计算出来的，不是写死的数字。
    3. 真实/ mock 对上层暴露完全相同的接口，切换只靠 .env 一行配置。
"""
from __future__ import annotations

import json
import re
from typing import Any

from .config import LLMConfig
from .prompts import BREACH_SUMMARY_LIMIT


# ---------------------------------------------------------------------------
# 工具：从 LLM 回复中稳健地解析 JSON
# ---------------------------------------------------------------------------
def parse_json_response(text: str) -> Any:
    """清理 ```json 包裹后解析 JSON；失败时抛出带原文提示的 ValueError。"""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    # 按首个有效字符判断是对象还是数组，再取对应边界。
    # 注意：不能先找 { 再找 }，否则 JSON 数组会被截断成第一个对象。
    first_obj, first_arr = cleaned.find("{"), cleaned.find("[")
    if first_arr != -1 and (first_obj == -1 or first_arr < first_obj):
        start, end = first_arr, cleaned.rfind("]")
    else:
        start, end = first_obj, cleaned.rfind("}")
    if start != -1 and end > start:
        cleaned = cleaned[start:end + 1]
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM 返回的不是合法 JSON：{text[:200]!r}") from exc


class LLMClient:
    """统一 LLM 入口。"""

    def __init__(self, config: LLMConfig | None = None):
        from .config import load_config
        self.config = config or load_config()
        self._client = None
        if not self.config.mock_mode:
            try:
                from openai import OpenAI
                self._client = OpenAI(
                    api_key=self.config.api_key,
                    base_url=self.config.base_url,
                )
            except ImportError:
                # 装了 Key 但没装 openai 包 → 仍降级 mock，并在结果里标注
                self.config.api_key = ""

    @property
    def mode(self) -> str:
        return "mock" if self.config.mock_mode else "api"

    def chat(self, system: str, user: str, task: str = "") -> str:
        """调用 LLM。task 仅用于 mock 模式分发（extract/risk/compare/report）。"""
        if self.config.mock_mode:
            return _mock_response(task, user)
        response = self._client.chat.completions.create(
            model=self.config.model,
            temperature=self.config.temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return response.choices[0].message.content or ""


# ---------------------------------------------------------------------------
# Mock 规则引擎 —— 有真实逻辑，不是硬编码答案
# ---------------------------------------------------------------------------
# 注意：冒号后只允许空格/制表符，不能写成 \s（\s 包含换行，会跨行误匹配到下一行正文）。
_FIELD_PATTERNS: dict[str, list[str]] = {
    # 主体字段必须带冒号，否则会把正文里的「甲方将位于…」误当成公司名。
    "party_a": [r"甲方[：:][ \t]*([^\n，,。；;（(]{2,40})", r"出租方[：:][ \t]*([^\n，,。；;（(]{2,40})"],
    "party_b": [r"乙方[：:][ \t]*([^\n，,。；;（(]{2,40})", r"承租方[：:][ \t]*([^\n，,。；;（(]{2,40})"],
    "amount": [r"(人民币[^\n，,。；;]{0,20}?元整?)", r"([0-9][0-9,，]*\s*元(?:整)?)"],
    "sign_date": [r"签署日期[：: \t]*(\d{4}年\d{1,2}月\d{1,2}日)"],
    "effective_date": [r"(?:生效日期|自)[：: \t]*(\d{4}年\d{1,2}月\d{1,2}日)"],
    "expiry_date": [r"(?:到期日期|至)[：: \t]*(\d{4}年\d{1,2}月\d{1,2}日)"],
}

_RISK_RULES = [
    (("违约金", "每日", "千分之", "万分之", "无限责任", "连带责任"), "high",
     "违约金/责任条款可能显著失衡", "设定违约金上限（如不超过合同总额 20%）并明确计算基数"),
    (("单方", "无条件", "不可撤销", "自动续约", "视为同意"), "high",
     "单方权利条款，另一方缺乏对等保护", "改为双方协商一致生效，并增加书面确认环节"),
    (("知识产权归", "所有权归", "数据归"), "high",
     "权属条款不清可能导致核心资产流失", "明确权属边界与授权范围，区分背景知识产权与交付成果"),
    (("另行协商", "另行确定", "合理期限", "及时", "尽快"), "medium",
     "表述模糊，缺乏可执行的判断标准", "将模糊时限改为具体天数（如 5 个工作日内）"),
    (("争议", "协商", "仲裁", "管辖"), "medium",
     "争议解决条款需确认对己方是否便利", "明确管辖法院或仲裁机构，优先选择己方所在地"),
]


def _extract_field(text: str) -> dict[str, str | None]:
    """规则版字段抽取 —— 未命中返回 None，与真实 Prompt 的「禁止编造」规则一致。"""
    result: dict[str, str | None] = {}
    for field, patterns in _FIELD_PATTERNS.items():
        value = None
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                value = match.group(1).strip()
                break
        result[field] = value

    # 违约/管辖条款要抓「完整句子」，并跳过「四、违约责任」这类章节标题。
    # 这也是评测暴露的 badcase 之一：最初用简单关键词匹配，结果抓到了标题。
    sentences = re.split(r"(?<=[。])|\n", text)
    for field, keyword, limit in (
        ("breach_clause", "违约", BREACH_SUMMARY_LIMIT),
        ("governing_law", "争议", 80),
    ):
        value = None
        for sentence in sentences:
            sentence = sentence.strip()
            if keyword not in sentence or len(sentence) < 12:
                continue
            if re.match(r"^[一二三四五六七八九十]+、", sentence):  # 跳过章节标题
                continue
            value = sentence[:limit]
            break
        result[field] = value
    return result


def _annotate_risks(text: str) -> list[dict[str, str]]:
    """按关键词规则扫描合同，输出风险标注。"""
    sentences = re.split(r"(?<=[。；;\n])", text)
    risks: list[dict[str, str]] = []
    seen: set[str] = set()
    for sentence in sentences:
        sentence = sentence.strip()
        if len(sentence) < 8:
            continue
        for keywords, level, reason, suggestion in _RISK_RULES:
            if any(word in sentence for word in keywords):
                key = sentence[:30]
                if key in seen:
                    break
                seen.add(key)
                risks.append({
                    "clause": sentence[:120],
                    "risk_level": level,
                    "reason": reason,
                    "suggestion": suggestion,
                })
                break
        if len(risks) >= 5:
            break
    order = {"high": 0, "medium": 1, "low": 2}
    risks.sort(key=lambda item: order[item["risk_level"]])
    return risks


def _mock_response(task: str, user: str) -> str:
    """根据任务类型分发到对应规则引擎，返回 JSON 字符串。"""
    if task == "extract":
        # user 中合同正文位于两个标记之间
        match = re.search(r"--- 合同文本开始 ---\n(.*?)\n--- 合同文本结束 ---", user, re.S)
        text = match.group(1) if match else user
        return json.dumps(_extract_field(text), ensure_ascii=False)

    if task == "risk":
        match = re.search(r"--- 合同文本开始 ---\n(.*?)\n--- 合同文本结束 ---", user, re.S)
        text = match.group(1) if match else user
        return json.dumps(_annotate_risks(text), ensure_ascii=False)

    if task == "compare":
        v1_raw, v2_raw = _split_sections(user, "【原版关键条款】", "【新版关键条款】")
        try:
            v1, v2 = parse_json_response(v1_raw), parse_json_response(v2_raw)
        except ValueError:
            return "[]"
        diffs = []
        for field, before in v1.items():
            after = v2.get(field)
            if before != after:
                diffs.append({
                    "field": field,
                    "before": before,
                    "changed_to": after,
                    "impact": _diff_impact(field),
                })
        return json.dumps(diffs, ensure_ascii=False)

    if task == "report":
        return ""  # 报告由 pipeline 用模板渲染，无需 mock LLM

    raise ValueError(f"未知的 mock 任务类型：{task}")


def _split_sections(text: str, start_marker: str, end_marker: str) -> tuple[str, str]:
    start = text.find(start_marker)
    end = text.find(end_marker)
    if start == -1 or end == -1:
        return "{}", "{}"
    body1 = text[start + len(start_marker):end].strip()
    body2 = text[end + len(end_marker):].strip()
    return body1, body2


def _diff_impact(field: str) -> str:
    impacts = {
        "party_a": "合同主体变更，需重新评估履约主体资质",
        "party_b": "合同主体变更，需重新评估履约主体资质",
        "amount": "金额变更，直接影响预算与审批流程",
        "effective_date": "生效时间变更，影响履约起算点",
        "expiry_date": "终止时间变更，影响续约安排",
        "breach_clause": "违约条款变更，需重点复核责任边界",
        "governing_law": "争议解决条款变更，影响维权成本",
        "sign_date": "签署日期变更，影响用印与归档",
    }
    return impacts.get(field, "字段变更，需人工复核")
