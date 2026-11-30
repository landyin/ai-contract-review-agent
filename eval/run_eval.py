"""评测入口：python eval/run_eval.py

输出：
    1) 控制台打印三维度指标与 badcase 摘要
    2) eval/results/latest.json 保存完整结果（可进版本库做迭代追踪）
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# 允许从项目根目录直接运行：python eval/run_eval.py
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from eval.evaluator import run_evaluation  # noqa: E402


def print_summary(data: dict) -> None:
    """在终端输出人类可读的评测摘要。"""
    accuracy = data["accuracy"]
    efficiency = data["efficiency"]
    comparison = data["comparison"]

    print("=" * 60)
    print(f"AI 合同审查助手 · 评测报告（运行模式：{data['mode']}）")
    print("=" * 60)
    print(f"样本数：{data['case_count']} 份合同")
    print()
    print("【维度 1 · 审查准确性】")
    print(f"  字段精确准确率：{accuracy['field_exact_accuracy']:.1%}")
    print(f"  字段覆盖率：    {accuracy['field_coverage']:.1%}")
    print(f"  风险关键词召回：{accuracy['risk_keyword_recall']:.1%}")
    print(f"  （共 {accuracy['field_total']} 个字段标注，精确 {accuracy['field_exact']}，部分 {accuracy['field_partial']}）")
    print()
    print("【维度 2 · 内容提取效率】")
    if efficiency["speedup_times"] is None:
        print("  未测量：mock 模式为本地规则引擎，耗时不代表真实 API 表现。")
        print("  配置 .env 中的 API Key 后重跑，即可获得真实提速数据。")
    else:
        print(f"  平均处理耗时：  {efficiency['avg_elapsed_seconds']:.3f} 秒/份")
        print(f"  人工基线：      {efficiency['human_baseline_seconds']} 秒/份")
        print(f"  相对提速：      {efficiency['speedup_times']:.1f} 倍")
    print()
    print("【维度 3 · 比对一致性】")
    print(f"  Precision：{comparison['precision']:.1%}  Recall：{comparison['recall']:.1%}  F1：{comparison['f1']:.1%}")
    print()
    print(f"【Badcase 清单】共 {len(data['badcases'])} 条")
    for index, case in enumerate(data["badcases"][:10], 1):
        print(f"  {index}. [{case['case_id']}] {case['dimension']} / {case['field']}")
        print(f"     期望：{case['expected'][:50]}")
        print(f"     实际：{case['actual'][:50]}")
    if len(data["badcases"]) > 10:
        print(f"  ... 另有 {len(data['badcases']) - 10} 条，详见 latest.json")
    print("=" * 60)


def main() -> None:
    report = run_evaluation()
    data = report.as_dict()
    print_summary(data)

    results_dir = PROJECT_ROOT / "eval" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    output = results_dir / "latest.json"
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n完整结果已写入：{output.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
