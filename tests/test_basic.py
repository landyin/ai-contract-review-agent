"""基础自测：python tests/test_basic.py

零依赖，用标准库 unittest。验证四个核心模块的输出结构稳定。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LLMConfig  # noqa: E402
from src.llm_client import LLMClient  # noqa: E402
from src.pipeline import ContractReviewPipeline  # noqa: E402

SAMPLE = PROJECT_ROOT / "data" / "samples" / "labor_contract_01.txt"


class BasicTest(unittest.TestCase):
    def setUp(self) -> None:
        self.llm = LLMClient(LLMConfig(api_key=""))  # 强制 mock
        self.pipeline = ContractReviewPipeline(self.llm)
        self.text = SAMPLE.read_text(encoding="utf-8")

    def test_extract_fields(self) -> None:
        result = self.pipeline.review(self.text, "测试合同")
        self.assertEqual(result.clauses["party_a"], "星海科技有限公司")
        self.assertEqual(result.clauses["amount"], "人民币25000元")
        self.assertEqual(result.clauses["sign_date"], "2026年3月1日")

    def test_missing_field_is_null(self) -> None:
        """挑战样本没有签署日期，必须返回 null 而不是编造。"""
        text = (PROJECT_ROOT / "data" / "samples" / "challenge_contract_01.txt").read_text(encoding="utf-8")
        result = self.pipeline.review(text, "挑战样本")
        self.assertIsNone(result.clauses["sign_date"])

    def test_risk_levels_valid(self) -> None:
        result = self.pipeline.review(self.text, "测试合同")
        self.assertGreater(len(result.risks), 0)
        levels = {risk["risk_level"] for risk in result.risks}
        self.assertTrue(levels <= {"high", "medium", "low"})

    def test_report_contains_disclaimer(self) -> None:
        result = self.pipeline.review(self.text, "测试合同")
        self.assertIn("不构成法律意见", result.report)
        self.assertIn("## 一、基本信息", result.report)

    def test_compare_detects_changes(self) -> None:
        base = (PROJECT_ROOT / "data" / "samples" / "lease_contract_01.txt").read_text(encoding="utf-8")
        revised = (PROJECT_ROOT / "data" / "samples" / "lease_contract_02.txt").read_text(encoding="utf-8")
        result = self.pipeline.review(base, "比对测试", compare_text=revised)
        changed_fields = {diff["field"] for diff in result.diffs}
        self.assertIn("amount", changed_fields)
        self.assertIn("breach_clause", changed_fields)


if __name__ == "__main__":
    unittest.main(verbosity=2)
