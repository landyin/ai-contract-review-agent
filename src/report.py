"""模块 4：审查报告生成。

产品视角：
    报告是「AI 输出交付给用户」的最后一环，决定了用户是否信任这个产品。
    设计要点：分级呈现 + 免责声明（toB 法务场景的合规必需项）。
    这里用模板渲染而非再调一次 LLM —— 减少一次调用、结果完全可复现。
    面试可讲：「我把报告生成从 LLM 改成模板渲染，省了一次调用且消除了格式漂移」。
"""
from __future__ import annotations

from typing import Any

FIELD_LABELS = {
    "party_a": "甲方", "party_b": "乙方", "amount": "合同金额",
    "sign_date": "签署日期", "effective_date": "生效日期",
    "expiry_date": "到期日期", "breach_clause": "违约条款",
    "governing_law": "争议解决",
}

LEVEL_LABELS = {"high": "高风险", "medium": "中风险", "low": "低风险"}


def render_report(
    contract_name: str,
    clauses: dict[str, str | None],
    risks: list[dict[str, str]],
    diffs: list[dict[str, Any]],
) -> str:
    """把结构化审查结果渲染为 Markdown 报告。"""
    lines = [f"# {contract_name} · AI 审查报告", ""]

    lines.append("## 一、基本信息")
    lines.append("")
    lines.append("| 字段 | 内容 |")
    lines.append("|---|---|")
    for field, label in FIELD_LABELS.items():
        value = clauses.get(field) or "未提及"
        lines.append(f"| {label} | {value} |")
    lines.append("")

    lines.append("## 二、风险提示")
    lines.append("")
    if not risks:
        lines.append("未识别到明显风险条款（建议仍由人工复核）。")
    else:
        for level in ("high", "medium", "low"):
            group = [item for item in risks if item.get("risk_level") == level]
            if not group:
                continue
            lines.append(f"### {LEVEL_LABELS[level]}（{len(group)} 条）")
            lines.append("")
            for index, item in enumerate(group, 1):
                lines.append(f"{index}. **原文**：{item.get('clause', '')}")
                lines.append(f"   - 原因：{item.get('reason', '')}")
                lines.append(f"   - 建议：{item.get('suggestion', '')}")
            lines.append("")

    lines.append("## 三、版本差异")
    lines.append("")
    if not diffs:
        lines.append("未提供对比版本，或两版关键条款无差异。")
    else:
        for item in diffs:
            field = item.get("field", "")
            label = FIELD_LABELS.get(field, field)
            lines.append(
                f"- **{label}**：{item.get('before')} → {item.get('changed_to')}"
                f"（{item.get('impact', '')}）"
            )
    lines.append("")

    lines.append("## 四、修改建议汇总")
    lines.append("")
    suggestions = [item.get("suggestion") for item in risks if item.get("suggestion")]
    if suggestions:
        for index, suggestion in enumerate(dict.fromkeys(suggestions), 1):
            lines.append(f"{index}. {suggestion}")
    else:
        lines.append("暂无。")
    lines.append("")
    lines.append("---")
    lines.append("> 本报告由 AI 辅助生成，仅供参考，不构成法律意见。")
    lines.append("")
    return "\n".join(lines)
