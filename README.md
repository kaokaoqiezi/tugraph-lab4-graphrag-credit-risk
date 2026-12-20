# 实验4：企业信用风险知识图谱 + GraphRAG 智能问答系统

> 面向实际业务场景的 GraphRAG 智能应用系统设计与实现

## 选题

**基于企业信用风险知识图谱的 GraphRAG 智能问答系统（金融风控方向）**

对应参考选题：基于企业关联图谱的风险分析与智能问答系统

## 业务场景约束（选择 2 项）

- **场景 A：内部知识与数据安全** —— 数据不传外部服务、脱敏处理
- **场景 F：复杂关联分析与辅助决策** —— 图算法（最短路径、中心性、社区发现）+ 大模型解释

## 数据集介绍

### 数据来源

MCRLS 数据集（Manufacturing Credit Risk Labeled Sentences，制造业信用风险标注句子数据集），取自中国 **2,593 家 A 股制造业上市公司**的 **19,479 份年度报告**（2013–2022 年）。

原文抽取自年报"重要风险提示""管理层讨论与分析（MD&A）""董事会报告"等章节，并经 396 个金融风险关键词过滤。

- **源数据出处**：https://github.com/1313rzt/A-Domain-Specific-Text-Dataset-for-Credit-Risk-Assessment-in-China-s-Manufacturing-Sector-
- **协议**：CC BY 4.0（可自由使用、改造、共享，需注明出处）

### 数据集内容

| 文件 | 规模 | 内容 |
|------|------|------|
| `待检测句典.xlsx` | 27,027 行 | 年报原文句子 + 风险标注（sign：2=风险 / 1=正面 / 0=中性） |
| `待检测句典后续.xlsx` | 9,811 行 | 更多年报句子 + 风险标注 |
| `最终回归.xlsx` | 8,525 行 | 公司财务指标（资产负债率、流动比率、净资产收益率、权益乘数、现金比率、现金营运指数、安全评分） |
| `cidian.xlsx` | 390 词 | 金融风险关键词词典 |

### 数据规模（抽取后）

| 类别 | 数量 |
|------|------|
| 实体 | 3,082 个（公司 2991 + 风险因子 37 + 行业 48 + 指标 6） |
| 关系 | 19,610 条（has_indicator 17946 + has_risk 810 + belongs_to 854） |

## 知识图谱 Schema

### 顶点（4 类）

| 标签 | 主键 | 说明 |
|------|------|------|
| `Company` | name | 上市公司 |
| `RiskFactor` | name | 风险因子（如信用风险、坏账、违约、诉讼） |
| `Industry` | name | 行业 |
| `Indicator` | name | 财务指标（如资产负债率、流动比率） |

### 边（3 种）

| 标签 | 方向 | 属性 | 说明 |
|------|------|------|------|
| `has_indicator` | Company → Indicator | value | 公司拥有某财务指标 |
| `has_risk` | Company → RiskFactor | — | 公司面临某风险 |
| `belongs_to` | Company → Industry | — | 公司属于某行业 |

## 项目结构

```
tugraph-lab4/
├── raw_text/              # 原始数据（MCRLS 数据集，4 个 xlsx）
├── data/                  # 抽取后的标准 CSV（供 TuGraph 导入）
├── scripts/
│   ├── extract_kg.py      # 自主实体抽取 + 关系抽取脚本
│   ├── import_tugraph.py  # TuGraph 导入脚本
│   ├── verify_cypher.py   # Cypher 验证查询脚本（含图算法）
│   ├── schema.py          # 知识图谱 Schema 定义
│   ├── llm_api.py         # 大模型 API 封装（Key 走环境变量，已 gitignore）
│   ├── llm_api.example.py # 大模型配置脱敏模板
│   ├── graph_rag.py       # GraphRAG 主链路（检索增强生成）
│   └── graph_algo.py      # 场景F：图算法 + 大模型解读
├── webapp/                # Flask 后端 + 前端页面 + ECharts
├── docs/
│   ├── 操作步骤.md         # 分阶段操作步骤
│   ├── 实验报告.md         # 综合实践报告（含可视化问题复盘）
│   ├── 场景A数据安全说明.md
│   ├── 场景F关联分析说明.md
│   ├── 系统测试30题.md
│   └── 演示与提交清单.md
└── README.md              # 本文件
```

## 技术流程

```
① 领域数据资源     → MCRLS 年报文本数据集
② 知识图谱构建     → 自主实体抽取 + 关系抽取 + Schema设计 + 数据校验 + TuGraph存储
③ 用户问题理解     → DeepSeek大模型 实体识别 + Text2Cypher
④ GraphRAG        → 图谱检索 + 上下文组织 + LLM生成 + 证据溯源
⑤ 前后端系统      → Python后端 + Web前端（问答 + 图谱可视化）
```

## 大模型

- DeepSeek API（用于用户问题理解、Text2Cypher、答案生成与证据溯源）
