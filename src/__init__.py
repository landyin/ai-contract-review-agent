"""AI 合同审查助手核心包。

模块划分（对应产品功能架构）：
    config       配置与环境变量
    llm_client    LLM 调用层（真实 API / mock 双模式）
    prompts       Prompt 模板集中管理（PM 的可调参资产）
    extractor     关键条款提取
    risk_analyzer 风险分级标注
    comparator    多版本比对
    report        审查报告生成
    pipeline      端到端流程编排
"""

__version__ = "1.0.0"
