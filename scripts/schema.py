# -*- coding: utf-8 -*-
"""
实验4 知识图谱 Schema 定义
==========================
企业信用风险知识图谱的 Schema（4 类实体 + 3 种关系），
供 Text2Cypher 的 Schema 感知 Prompt 使用。
"""

# ============ Schema 定义 ============

SCHEMA = {
    "vertex_labels": {
        "Company": {
            "中文": "公司",
            "主键": "name",
            "说明": "A股上市公司，属性 name 为公司简称",
        },
        "RiskFactor": {
            "中文": "风险因子",
            "主键": "name",
            "说明": "风险因子（如信用风险、坏账、违约、诉讼、价格下跌等），属性 name 为风险名称",
        },
        "Industry": {
            "中文": "行业",
            "主键": "name",
            "说明": "行业（如新能源、汽车、化工、光伏等），属性 name 为行业名称",
        },
        "Indicator": {
            "中文": "财务指标",
            "主键": "name",
            "说明": "财务指标（如资产负债率、流动比率、净资产收益率等），属性 name 为指标名称",
        },
    },
    "edge_labels": {
        "has_risk": {
            "中文": "面临风险",
            "方向": "Company -> RiskFactor",
            "说明": "公司面临某风险因子",
        },
        "has_indicator": {
            "中文": "拥有财务指标",
            "方向": "Company -> Indicator",
            "属性": "value",
            "说明": "公司拥有某财务指标，边的 value 属性为该指标的具体数值",
        },
        "belongs_to": {
            "中文": "属于行业",
            "方向": "Company -> Industry",
            "说明": "公司属于某行业",
        },
    },
}


def schema_to_prompt_text():
    """把 Schema 转成可注入 Prompt 的文本描述。"""
    lines = []
    lines.append("顶点（实体）类型：")
    for label, info in SCHEMA["vertex_labels"].items():
        lines.append("  - %s（%s）：%s，主键字段 %s" % (
            label, info["中文"], info["说明"], info["主键"]))
    lines.append("边（关系）类型：")
    for label, info in SCHEMA["edge_labels"].items():
        attr = "，边属性 %s" % info.get("属性", "") if "属性" in info else ""
        lines.append("  - %s（%s）：%s，方向 %s%s" % (
            label, info["中文"], info["说明"], info["方向"], attr))
    return "\n".join(lines)


if __name__ == "__main__":
    print(schema_to_prompt_text())
