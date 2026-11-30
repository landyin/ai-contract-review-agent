"""Streamlit Web 界面（可选依赖：pip install streamlit）

启动：streamlit run app.py
无 API Key 时自动走 mock 模式，界面右上角会显示当前运行模式。
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

try:
    import streamlit as st
except ImportError:
    sys.exit("请先安装 streamlit：pip install streamlit")

from src.pipeline import ContractReviewPipeline  # noqa: E402

LEVEL_COLORS = {"high": "🔴", "medium": "🟡", "low": "🟢"}
LEVEL_LABELS = {"high": "高风险", "medium": "中风险", "low": "低风险"}
FIELD_LABELS = {
    "party_a": "甲方", "party_b": "乙方", "amount": "合同金额",
    "sign_date": "签署日期", "effective_date": "生效日期",
    "expiry_date": "到期日期", "breach_clause": "违约条款", "governing_law": "争议解决",
}


def main() -> None:
    st.set_page_config(page_title="AI 合同审查助手", page_icon="📄", layout="wide")
    st.title("📄 AI 合同审查助手")
    st.caption("关键条款提取 · 风险分级标注 · 多版本比对 · 审查报告生成")

    pipeline = ContractReviewPipeline()
    st.sidebar.info(f"当前运行模式：**{pipeline.llm.mode}**\n\n"
                    + ("本地规则引擎，无需 API Key" if pipeline.llm.mode == "mock"
                       else "已接入真实大模型 API"))

    with st.sidebar.expander("📂 加载示例合同"):
        sample_files = sorted((PROJECT_ROOT / "data" / "samples").glob("*.txt"))
        for file in sample_files:
            if st.button(file.stem, key=str(file)):
                st.session_state["contract_text"] = file.read_text(encoding="utf-8")
                st.session_state["contract_name"] = file.stem

    contract_name = st.text_input("合同名称", value=st.session_state.get("contract_name", "未命名合同"))
    contract_text = st.text_area(
        "合同文本（建议使用脱敏文本）",
        value=st.session_state.get("contract_text", ""),
        height=240,
        placeholder="粘贴合同全文，或从左侧加载示例合同…",
    )

    with st.expander("🔀 版本比对（可选）"):
        compare_text = st.text_area("对比版本文本", height=120)

    if st.button("开始审查", type="primary", disabled=not contract_text.strip()):
        with st.spinner("正在审查…"):
            result = pipeline.review(
                contract_text,
                contract_name,
                compare_text=compare_text if compare_text.strip() else None,
            )

        st.success(f"审查完成 · 耗时 {result.elapsed_seconds} 秒 · {result.mode} 模式")

        tab1, tab2, tab3, tab4 = st.tabs(["关键条款", "风险标注", "版本差异", "审查报告"])

        with tab1:
            st.subheader("关键条款提取")
            st.caption("未提及的字段返回 null，禁止编造 —— toB 场景的核心约束")
            for field, label in FIELD_LABELS.items():
                value = result.clauses.get(field) or "未提及"
                st.markdown(f"**{label}**：{value}")

        with tab2:
            st.subheader("风险分级标注")
            if not result.risks:
                st.info("未识别到明显风险条款（建议仍由人工复核）")
            else:
                counts = {
                    level: sum(1 for r in result.risks if r["risk_level"] == level)
                    for level in LEVEL_LABELS
                }
                col1, col2, col3 = st.columns(3)
                for col, level in zip((col1, col2, col3), ("high", "medium", "low")):
                    col.metric(f"{LEVEL_COLORS[level]} {LEVEL_LABELS[level]}", counts[level])
                st.divider()
                for index, risk in enumerate(result.risks, 1):
                    level = risk["risk_level"]
                    with st.expander(f"{LEVEL_COLORS[level]} [{LEVEL_LABELS[level]}] {risk['clause'][:45]}…"):
                        st.markdown(f"**原文**：{risk['clause']}")
                        st.markdown(f"**原因**：{risk['reason']}")
                        st.markdown(f"**建议**：{risk['suggestion']}")

        with tab3:
            st.subheader("版本差异比对")
            if not result.diffs:
                st.info("无差异，或未提供对比版本")
            else:
                for diff in result.diffs:
                    label = FIELD_LABELS.get(diff.get("field", ""), diff.get("field", ""))
                    st.markdown(
                        f"**{label}**：`{diff.get('before')}` → `{diff.get('changed_to')}`  \n"
                        f"影响：{diff.get('impact', '')}"
                    )

        with tab4:
            st.subheader("审查报告")
            st.markdown(result.report)
            st.download_button(
                "下载报告 (.md)",
                data=result.report,
                file_name=f"{contract_name}_审查报告.md",
                mime="text/markdown",
            )


if __name__ == "__main__":
    main()
