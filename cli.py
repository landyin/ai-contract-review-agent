"""命令行入口 —— 无需安装任何第三方包即可运行。

常用命令：
    python cli.py demo                               # 演示单份合同审查全流程
    python cli.py review data/samples/lease_contract_01.txt
    python cli.py compare data/samples/lease_contract_01.txt data/samples/lease_contract_02.txt
    python cli.py eval                                # 跑三维度评测
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.llm_client import LLMClient  # noqa: E402
from src.pipeline import ContractReviewPipeline  # noqa: E402


def _read(path: str) -> str:
    file_path = Path(path)
    if not file_path.is_absolute():
        file_path = PROJECT_ROOT / file_path
    return file_path.read_text(encoding="utf-8")


def show_result(result) -> None:
    """在终端打印审查结果摘要。"""
    print("=" * 60)
    print(f"合同：{result.contract_name}   [运行模式：{result.mode}]")
    print(f"耗时：{result.elapsed_seconds} 秒")
    print()
    print("【关键条款】")
    labels = {
        "party_a": "甲方", "party_b": "乙方", "amount": "金额",
        "sign_date": "签署日", "effective_date": "生效日",
        "expiry_date": "到期日", "breach_clause": "违约条款", "governing_law": "争议解决",
    }
    for field, label in labels.items():
        value = result.clauses.get(field) or "未提及"
        print(f"  {label:<8} {value}")
    print()
    print("【风险标注】")
    level_names = {"high": "高", "medium": "中", "low": "低"}
    if not result.risks:
        print("  未识别到风险")
    for index, risk in enumerate(result.risks, 1):
        print(f"  {index}. [{level_names.get(risk['risk_level'], '?')}] {risk['clause'][:60]}")
        print(f"     建议：{risk['suggestion']}")
    if result.diffs:
        print()
        print("【版本差异】")
        for diff in result.diffs:
            print(f"  {diff['field']}: {diff['before']} → {diff['changed_to']}")
    print()
    print("【报告预览】（完整版见 report 字符串）")
    print("\n".join(result.report.splitlines()[:12]))
    print("=" * 60)


def main() -> None:
    parser = argparse.ArgumentParser(description="AI 合同审查助手命令行工具")
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="演示单份合同审查")
    demo.add_argument("--file", default="data/samples/labor_contract_01.txt")

    review = sub.add_parser("review", help="审查指定合同")
    review.add_argument("file")

    compare = sub.add_parser("compare", help="对比两版合同")
    compare.add_argument("base")
    compare.add_argument("revised")

    sub.add_parser("eval", help="运行三维度评测")

    args = parser.parse_args()
    llm = LLMClient()
    pipeline = ContractReviewPipeline(llm)

    if args.command in ("demo", "review"):
        path = args.file if args.command == "demo" else args.file
        result = pipeline.review(_read(path), Path(path).stem)
        show_result(result)

    elif args.command == "compare":
        result = pipeline.review(
            _read(args.base),
            f"{Path(args.base).stem} vs {Path(args.revised).stem}",
            compare_text=_read(args.revised),
        )
        show_result(result)

    elif args.command == "eval":
        from eval.run_eval import main as eval_main
        eval_main()


if __name__ == "__main__":
    main()
