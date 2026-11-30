# AI 合同审查助手 · Contract Review Agent

> 一个面向 toB 合同管理场景的 AI 产品原型：上传合同 → 关键条款提取 → 风险分级标注 → 多版本比对 → 生成审查报告，并用**人工标注的评测集**量化效果。
>
> 关键词：`AI 产品经理作品集` `LLM 应用` `合同智能审查` `评测体系` `Prompt 工程`

---

## 一、快速开始（60 秒跑通）

```bash
git clone <你的仓库地址>.git
cd contract-review-agent

# 无需安装任何依赖，Python 3.10+ 即可
python cli.py demo        # 演示单份合同审查
python cli.py eval        # 运行三维度评测
python cli.py compare data/samples/lease_contract_01.txt data/samples/lease_contract_02.txt
```

默认运行在 **mock 模式**（内置规则引擎），无需 API Key 也能看到完整流程和真实计算的评测分数。

接入真实大模型：

```bash
cp .env.example .env
# 编辑 .env 填入 OPENAI_API_KEY（支持 DeepSeek / 通义等 OpenAI 兼容端点）
pip install openai        # 仅真实模式需要
python cli.py eval        # 此时才会测量「内容提取效率」
```

Web 界面（可选）：

```bash
pip install streamlit
streamlit run app.py
```

---

## 二、它解决什么问题

toB 合同管理的三个高频痛点，对应产品的三个核心指标：

| 痛点 | 产品能力 | 量化指标 |
|---|---|---|
| 关键信息靠人工逐条找 | 关键条款提取（8 个字段） | 字段精确准确率 |
| 风险条款难识别、标准不统一 | 风险三级标注 + 修改建议 | 风险关键词召回率 |
| 多版本改动靠肉眼比对 | 关键字段级语义比对 | 差异识别 Precision / Recall / F1 |

**产品取舍说明**：比对做的是「关键字段级语义比对」，不是逐字 diff。牺牲全量信息，换法务真正需要的可读性——这是产品决策，不是技术偷懒。

---

## 三、功能架构

```
合同文本输入
    │
    ├─► [1] 关键条款提取  ──► 8 字段结构化 JSON（缺失填 null，禁止编造）
    │
    ├─► [2] 风险分级标注  ──► high/medium/low 三级 + 具体修改建议
    │
    ├─► [3] 版本比对（可选）──► 字段级差异 + 影响说明
    │
    └─► [4] 审查报告渲染  ──► Markdown 报告 + 免责声明
                                    │
                              评测模块（三维度）
                                    │
                              badcase 清单
```

代码结构与功能一一对应：

| 模块 | 文件 | 职责 |
|---|---|---|
| 流程编排 | `src/pipeline.py` | 串联四个环节，是产品主流程 |
| 条款提取 | `src/extractor.py` | 结构化输出 + 字段兜底 |
| 风险标注 | `src/risk_analyzer.py` | 分级标准 + 数据清洗 |
| 版本比对 | `src/comparator.py` | 语义比对 |
| 报告生成 | `src/report.py` | 模板渲染（不用 LLM，省一次调用且可复现） |
| Prompt 管理 | `src/prompts.py` | Prompt 集中配置，当作可调参的产品逻辑 |
| LLM 适配 | `src/llm_client.py` | 真实 API / mock 双模式 |
| 评测 | `eval/` | 三维度指标 + badcase 分析 |

---

## 四、当前评测结果

运行 `python cli.py eval` 可复现。数据由脚本真实计算，非硬编码。

| 维度 | 指标 | 结果 |
|---|---|---|
| 审查准确性 | 字段精确准确率 | 92.5%（37/40） |
| 审查准确性 | 风险关键词召回率 | 100% |
| 比对一致性 | Precision / Recall / F1 | 100% / 100% / 100% |
| 内容提取效率 | 提速倍数 | **mock 模式未测量**；配置 API Key 后可测 |

### 已知 Badcase（真实存在，未掩盖）

| 样本 | 字段 | 问题 | 下一版优化方向 |
|---|---|---|---|
| challenge_01 | party_a / party_b | 主体别名「出租人/承租人」未识别 | 在 Prompt 中补充主体别名枚举，或加同义词归一层 |
| challenge_01 | amount | `￥50,000元` 抽成 `50,000元` | 金额正则补充货币符号前缀保留规则 |

> 保留 badcase 不修饰，是为了让评测集真正驱动迭代——这也是「与算法团队协作优化核心指标」的起点。

---

## 五、项目致谢与原创声明

本项目由我个人独立设计与实现，代码、PRD、评测集与文档均为原创，采用 MIT 协议开源。

设计和学习过程中参考了以下优秀开源项目的方法论，在此致谢：

- **[Datawhale / hello-agents](https://github.com/datawhalechina/hello-agents)** —— 「从零开始构建智能体」教程，启发了本项目的 Agent 职责拆分与流程编排思路。
- **[Datawhale / llm-universe](https://github.com/datawhalechina/llm-universe)** —— 「动手学大模型应用开发」，启发了 Prompt 工程与 RAG 应用的产品化思路。
- **[Datawhale / llm-cookbook](https://github.com/datawhalechina/llm-cookbook)** —— Prompt 设计与结构化输出的最佳实践参考。

> 本项目**不是上述项目的 fork 或二次分发**，未复制其代码、文档或数据；仅参考公开教程中的方法论与产品设计思想。所有合同样本均为虚构脱敏文本，不含任何真实企业或个人信息。

---

## 六、产品文档

- `docs/PRD.md` —— mini-PRD：用户、场景、功能架构、交互设计、演进路径
- `docs/EVAL_REPORT.md` —— 评测报告：指标定义、数据、badcase 分析、迭代建议
- `docs/INTERVIEW_GUIDE.md` —— 面试讲述要点（给作者自己看的）

---

## 七、技术说明

- 核心流程（demo / eval）**零第三方依赖**，Python 3.10+ 即可运行
- LLM 层提供 OpenAI 兼容接口，可接 DeepSeek / 通义 / 智谱等国产模型
- mock 模式内置规则引擎（非硬编码答案），保证评测分数由真实计算得出
- `temperature` 默认 0.2：合同抽取场景优先稳定性

MIT License © 2026 黎雨佳
