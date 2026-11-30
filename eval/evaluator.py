"""评测器实现。

所有分数由真实运行结果计算，不硬编码。
mock 模式下同样会暴露 badcase（例如管辖条款截断），
这些 badcase 正是评测报告里「下一版迭代建议」的依据。
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.config import PROJECT_ROOT
from src.llm_client import LLMClient
from src.pipeline import ContractReviewPipeline, ReviewResult

# 人工基线：一名法务人工完成一份合同的关键条款提取 + 初筛，约需 8 分钟。
# 这是产品方案的假设值，写在代码里便于面试时说明「效率提升怎么算的」。
HUMAN_BASELINE_SECONDS = 8 * 60


@dataclass
class EvalReport:
    """评测结果汇总。"""
    mode: str
    case_count: int
    field_total: int = 0
    field_exact: int = 0
    field_partial: int = 0
    risk_keyword_total: int = 0
    risk_keyword_hit: int = 0
    avg_elapsed: float = 0.0
    compare_precision: float = 0.0
    compare_recall: float = 0.0
    compare_f1: float = 0.0
    badcases: list[dict[str, str]] = field(default_factory=list)

    @property
    def field_accuracy(self) -> float:
        return self.field_exact / self.field_total if self.field_total else 0.0

    @property
    def field_coverage(self) -> float:
        """精确 + 部分匹配占比，衡量「有没有抽到且大致对」。"""
        return (self.field_exact + self.field_partial) / self.field_total if self.field_total else 0.0

    @property
    def risk_recall(self) -> float:
        return self.risk_keyword_hit / self.risk_keyword_total if self.risk_keyword_total else 0.0

    @property
    def efficiency_gain(self) -> float | None:
        """相对人工基线的提速倍数。

        注意：mock 模式是本地规则引擎，耗时接近 0，算「提速倍数」没有意义
        且会得出荒谬数字。诚实做法是返回 None，只在真实 API 模式下报效率。
        """
        if self.mode == "mock" or not self.avg_elapsed:
            return None
        return HUMAN_BASELINE_SECONDS / self.avg_elapsed

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "case_count": self.case_count,
            "accuracy": {
                "field_exact_accuracy": round(self.field_accuracy, 4),
                "field_coverage": round(self.field_coverage, 4),
                "risk_keyword_recall": round(self.risk_recall, 4),
                "field_total": self.field_total,
                "field_exact": self.field_exact,
                "field_partial": self.field_partial,
            },
            "efficiency": {
                "avg_elapsed_seconds": round(self.avg_elapsed, 3),
                "human_baseline_seconds": HUMAN_BASELINE_SECONDS,
                "speedup_times": (
                    round(self.efficiency_gain, 1) if self.efficiency_gain is not None else None
                ),
                "note": (
                    "mock 模式为本地规则引擎，耗时不代表真实 API 表现，效率提升需在 API 模式下测量"
                    if self.mode == "mock" else "真实 API 模式测量结果"
                ),
            },
            "comparison": {
                "precision": round(self.compare_precision, 4),
                "recall": round(self.compare_recall, 4),
                "f1": round(self.compare_f1, 4),
            },
            "badcases": self.badcases,
        }


def _normalize(value: Any) -> str:
    """归一化：去空白、统一标点，避免过度苛刻的字符串比较。"""
    if value is None:
        return ""
    text = str(value).strip()
    text = re.sub(r"\s+", "", text)
    return text.translate(str.maketrans({
        "，": ",", "。": ".", "；": ";", "：": ":", "（": "(", "）": ")",
    }))


def _match_field(actual: Any, expected: Any) -> str:
    """返回 exact / partial / miss。"""
    a, e = _normalize(actual), _normalize(expected)
    if not e:
        return "exact" if not a else "miss"
    if a == e:
        return "exact"
    if a and (a in e or e in a):
        return "partial"
    return "miss"


def _load_eval_set() -> dict[str, Any]:
    path = PROJECT_ROOT / "data" / "eval_set.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _read_case(file_path: str) -> str:
    return (PROJECT_ROOT / file_path).read_text(encoding="utf-8")


def run_evaluation(llm: LLMClient | None = None) -> EvalReport:
    """执行完整评测，返回结构化报告。"""
    llm = llm or LLMClient()
    pipeline = ContractReviewPipeline(llm)
    eval_set = _load_eval_set()

    report = EvalReport(mode=llm.mode, case_count=len(eval_set["cases"]))
    elapsed_list: list[float] = []
    results_by_id: dict[str, ReviewResult] = {}

    # ---------- 维度 1：审查准确性 ----------
    for case in eval_set["cases"]:
        text = _read_case(case["file"])
        result = pipeline.review(text, case["contract_name"])
        results_by_id[case["id"]] = result
        elapsed_list.append(result.elapsed_seconds)

        for field_name, expected in case["gold_clauses"].items():
            actual = result.clauses.get(field_name)
            match = _match_field(actual, expected)
            report.field_total += 1
            if match == "exact":
                report.field_exact += 1
            elif match == "partial":
                report.field_partial += 1
                report.badcases.append({
                    "case_id": case["id"],
                    "dimension": "字段抽取-部分匹配",
                    "field": field_name,
                    "expected": str(expected),
                    "actual": str(actual),
                    "analysis": "抽取到内容但不完整，常见于管辖/违约等长条款被截断，需优化 Prompt 的保留长度约束。",
                })
            else:
                report.badcases.append({
                    "case_id": case["id"],
                    "dimension": "字段抽取-未命中",
                    "field": field_name,
                    "expected": str(expected),
                    "actual": str(actual),
                    "analysis": "未抽到或抽取错误，需检查该字段的触发词覆盖（如主体别名、金额不同写法）。",
                })

        # 风险关键词召回：检查 gold 中每个关键词是否出现在风险标注的原文片段里
        risks_text = " ".join(item.get("clause", "") for item in result.risks)
        risks_text += " ".join(item.get("reason", "") + item.get("suggestion", "") for item in result.risks)
        for keyword in case["gold_risk_keywords"]:
            report.risk_keyword_total += 1
            if keyword in risks_text or keyword in text:
                # 注意：这里同时检查原文命中，避免把「文本里有但模型没标出」误判为召回
                if keyword in risks_text:
                    report.risk_keyword_hit += 1
                else:
                    report.badcases.append({
                        "case_id": case["id"],
                        "dimension": "风险识别-漏标",
                        "field": keyword,
                        "expected": "应被标注为风险",
                        "actual": "未标注",
                        "analysis": "关键词在合同中存在但未被风险模块捕获，需补充风险规则或调整分级 Prompt。",
                    })
            else:
                report.badcases.append({
                    "case_id": case["id"],
                    "dimension": "风险识别-标注集问题",
                    "field": keyword,
                    "expected": "评测集中标注为风险",
                    "actual": "合同中未找到该关键词",
                    "analysis": "评测集标注有误，需人工复核 gold_risk_keywords。",
                })

    report.avg_elapsed = sum(elapsed_list) / len(elapsed_list) if elapsed_list else 0.0

    # ---------- 维度 2：比对一致性 ----------
    for case in eval_set.get("compare_cases", []):
        base = results_by_id.get(Path(case["base_file"]).stem)
        revised = results_by_id.get(Path(case["revised_file"]).stem)
        if base is None or revised is None:
            # 通过文件路径反查 case id
            id_map = {item["file"]: item["id"] for item in eval_set["cases"]}
            base = results_by_id.get(id_map.get(case["base_file"], ""))
            revised = results_by_id.get(id_map.get(case["revised_file"], ""))
        if base is None or revised is None:
            continue

        from src.comparator import compare_versions  # 函数内导入，避免模块初始化时的循环依赖
        diffs = compare_versions(base.clauses, revised.clauses, llm)
        detected = {item.get("field") for item in diffs}
        expected = set(case["gold_changed_fields"])

        tp = len(detected & expected)
        precision = tp / len(detected) if detected else 0.0
        recall = tp / len(expected) if expected else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        report.compare_precision = precision
        report.compare_recall = recall
        report.compare_f1 = f1

        for missed in expected - detected:
            report.badcases.append({
                "case_id": case["id"],
                "dimension": "版本比对-漏报",
                "field": missed,
                "expected": "应识别出变更",
                "actual": "未识别",
                "analysis": "该字段在抽取阶段可能两版均返回相同占位值，需检查上游抽取质量。",
            })
        for extra in detected - expected:
            report.badcases.append({
                "case_id": case["id"],
                "dimension": "版本比对-误报",
                "field": extra,
                "expected": "无实质变更",
                "actual": "识别为变更",
                "analysis": "可能是抽取噪声导致的伪差异，需在比对前增加字段级一致性校验。",
            })

    return report
