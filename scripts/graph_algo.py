# -*- coding: utf-8 -*-
"""
实验4 场景F：复杂关联分析与辅助决策（图算法 + 大模型解读）
================================================================
在图数据库上执行图算法类查询，识别企业间的关联路径、风险聚集节点、
系统性风险因子、风险共同体与行业风险水平，并用大模型对结果进行解读，
输出面向业务的可读分析结论。

覆盖的图算法/分析方法：
  1. 最短路径 / 关联路径  —— 两家公司之间 ≤N 跳的关联路径（风险传染链）
  2. 度数中心性（公司）    —— 风险网络中关联最多的公司（核心风险节点）
  3. 度数中心性（风险因子）—— 被最多公司关联的风险因子（系统性风险）
  4. 共同风险分析          —— 与目标公司共享 ≥N 个风险因子的公司（风险共同体）
  5. 行业风险聚集          —— 各行业平均关联风险数（行业风险水平）
"""

from llm_api import llm_generate as _real_llm, is_configured

# ============ 图算法意图识别 ============

# 每种分析类型对应的关键词，按优先级排列（先匹配到的优先）
ALGO_INTENTS = [
    {
        "key": "common_risk",
        "名称": "共同风险分析（风险共同体）",
        "关键词": ["共同风险", "共享风险", "风险共同体", "同样风险", "相似风险", "风险相似"],
        "cypher_tpl": (
            "MATCH (a:Company {name:'{c}'})-[:has_risk]->(r:RiskFactor)<-[:has_risk]-(b:Company) "
            "WHERE a <> b WITH b, count(DISTINCT r) AS 共同风险数 "
            "WHERE 共同风险数 >= {n} "
            "RETURN b.name AS 公司, 共同风险数 ORDER BY 共同风险数 DESC LIMIT 10"
        ),
    },
    {
        "key": "path",
        "名称": "关联路径分析（风险传染链）",
        "关键词": ["关联路径", "路径", "怎么联系", "有什么关系", "关系链", "传染", "关联关系", "中间经过"],
        "cypher_tpl": (
            "MATCH p=(a:Company {name:'{c}'})-[*..{n}]-(b:Company {name:'{c2}'}) "
            "RETURN length(p) AS 跳数 LIMIT 5"
        ),
    },
    {
        "key": "industry_risk",
        "名称": "行业风险聚集分析",
        "关键词": ["行业风险", "哪个行业风险", "行业风险水平", "风险最高行业", "行业风险高"],
        "cypher_tpl": (
            "MATCH (i:Industry)<-[:belongs_to]-(c:Company)-[:has_risk]->(r:RiskFactor) "
            "WITH i, count(DISTINCT c) AS 公司数, count(DISTINCT r) AS 风险因子数 "
            "RETURN i.name AS 行业, 公司数, 风险因子数 ORDER BY 风险因子数 DESC LIMIT 10"
        ),
    },
    {
        "key": "systemic_risk",
        "名称": "系统性风险因子分析（度数中心性）",
        "关键词": ["系统性风险", "最普遍风险", "影响最广风险", "风险因子排行", "最常见风险", "风险因子中心"],
        "cypher_tpl": (
            "MATCH (rf:RiskFactor)-[r]-() "
            "RETURN rf.name AS 风险因子, count(r) AS 关联数 ORDER BY 关联数 DESC LIMIT 10"
        ),
    },
    {
        "key": "core_company",
        "名称": "核心风险节点分析（度数中心性）",
        "关键词": ["风险聚集", "核心公司", "风险最多", "风险最高公司", "核心风险", "风险聚集公司", "哪些公司风险最多"],
        "cypher_tpl": (
            "MATCH (c:Company)-[r]-() "
            "RETURN c.name AS 公司, count(r) AS 关联数 ORDER BY 关联数 DESC LIMIT 10"
        ),
    },
]


def detect_algo_intent(question):
    """检测问题是否属于图算法类，返回 (algo_dict, params) 或 (None, None)。"""
    for algo in ALGO_INTENTS:
        for kw in algo["关键词"]:
            if kw in question:
                params = _extract_params(question, algo["key"])
                return algo, params
    return None, None


def _extract_params(question, key):
    """从问题中提取图算法所需的参数（公司名、跳数等）。"""
    params = {"n": 3}  # 默认：路径 ≤3 跳 / 共同风险 ≥3 个

    # 提取公司名（借助实体识别结果传入，这里只做兜底）
    params["_question"] = question
    return params


# ============ 图算法结果解读 ============

ANALYSIS_SYSTEM = """你是一名金融风控领域的图分析专家。下面给出了一次「图算法/图分析」在知识图谱上的执行结果（Cypher 查询 + 返回记录）。

请基于这些结果，用中文写一段面向业务人员的分析解读，要求：
1. 先说明本次分析的目的；
2. 用通俗语言解释结果揭示的业务含义（例如：哪些公司是风险核心、哪些风险具有系统性、存在怎样的风险传染路径）；
3. 如果结果为空，请说明"在当前图谱数据范围内未发现明显关联"；
4. 保持客观、专业，不编造结果之外的事实；
5. 篇幅控制在 150~300 字。
"""


def interpret_result(algo, cypher, records):
    """用大模型对图算法结果进行解读；未配置大模型时返回规则解读。"""
    recs_text = _format_records(records)
    if is_configured():
        prompt = (
            "分析名称：%s\n\nCypher 查询：%s\n\n返回结果：\n%s\n\n"
            "请基于以上结果输出分析解读。" % (algo["名称"], cypher, recs_text)
        )
        answer = _real_llm(prompt, system=ANALYSIS_SYSTEM, temperature=0.3, max_tokens=800)
        if answer:
            return answer
    return _rule_interpret(algo, records)


def _format_records(records):
    if not records:
        return "  （无结果）"
    lines = []
    for i, rec in enumerate(records[:20]):
        lines.append("  %d. %s" % (i + 1, rec.values()))
    if len(records) > 20:
        lines.append("  ... 共 %d 条" % len(records))
    return "\n".join(lines)


def _rule_interpret(algo, records):
    if not records:
        return "在“%s”分析中，当前图谱数据范围内未发现明显关联。" % algo["名称"]
    return (
        "“%s”分析返回 %d 条结果（规则模式，未接入大模型）：\n%s"
        % (algo["名称"], len(records), _format_records(records))
    )
