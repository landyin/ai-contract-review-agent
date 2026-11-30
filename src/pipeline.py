"""端到端流程编排：把四个模块串成一条可演示的产品链路。

产品视角：
    这就是「AI 合同助理」的产品主流程：
      上传合同 → 关键条款提取 → 风险分级标注 → （可选）版本比对 → 审查报告
    面试时可以直接画这条链路讲「我设计的功能架构」。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .comparator import compare_versions
from .extractor import extract_clauses
from .llm_client import LLMClient
from .report import render_report
from .risk_analyzer import analyze_risks


@dataclass
class ReviewResult:
    """一次审查的完整产出，同时也是评测脚本的输入。"""
    contract_name: str
    clauses: dict[str, str | None]
    risks: list[dict[str, str]]
    diffs: list[dict[str, Any]] = field(default_factory=list)
    report: str = ""
    elapsed_seconds: float = 0.0
    mode: str = "mock"


class ContractReviewPipeline:
    """合同审查流水线。"""

    def __init__(self, llm: LLMClient | None = None):
        self.llm = llm or LLMClient()

    def review(
        self,
        contract_text: str,
        contract_name: str = "未命名合同",
        compare_text: str | None = None,
    ) -> ReviewResult:
        """执行完整审查流程。

        Args:
            contract_text: 待审合同全文
            contract_name: 合同名称，用于报告标题
            compare_text:  可选，对比版本全文
        """
        started = time.perf_counter()

        # Step 1 关键条款提取
        clauses = extract_clauses(contract_text, self.llm)

        # Step 2 风险分级标注
        risks = analyze_risks(contract_text, self.llm)

        # Step 3 版本比对（可选）
        diffs: list[dict[str, Any]] = []
        if compare_text:
            clauses_v2 = extract_clauses(compare_text, self.llm)
            diffs = compare_versions(clauses, clauses_v2, self.llm)

        # Step 4 报告生成
        report = render_report(contract_name, clauses, risks, diffs)

        return ReviewResult(
            contract_name=contract_name,
            clauses=clauses,
            risks=risks,
            diffs=diffs,
            report=report,
            elapsed_seconds=round(time.perf_counter() - started, 3),
            mode=self.llm.mode,
        )
