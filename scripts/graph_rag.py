# -*- coding: utf-8 -*-
"""
实验4 GraphRAG 核心模块
========================
实现「图谱检索增强生成」完整链路：
  1. 实体识别：从用户问题中识别图谱中的实体（公司/风险因子/行业/指标）
  2. Text2Cypher：Schema 感知地把自然语言问题转换为 Cypher
  3. 图谱检索：执行 Cypher，取回相关实体、关系、子图证据
  4. 上下文组织：把检索到的证据组织成结构化的上下文
  5. 答案生成：大模型结合证据生成答案
  6. 证据溯源：在答案中标注所依据的知识来源

LLM 接入：真实 DeepSeek API 优先（llm_api.py 填 key），未配置时规则兜底。
"""

import os
import csv

from schema import schema_to_prompt_text
from llm_api import llm_generate as _real_llm, is_configured
from graph_algo import detect_algo_intent, interpret_result


# ============ 从 CSV 加载图谱实体（用于实体识别） ============

def _load_entity_names(data_dir):
    entities = {"Company": set(), "RiskFactor": set(),
                "Industry": set(), "Indicator": set()}
    mapping = {
        "Company": "company.csv",
        "RiskFactor": "risk_factor.csv",
        "Industry": "industry.csv",
        "Indicator": "indicator.csv",
    }
    for label, fname in mapping.items():
        path = os.path.join(data_dir, fname)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                entities[label].add(row["name"])
    return entities


# ============ 实体识别 ============

def recognize_entities(question, entities):
    """从用户问题中识别图谱实体（按名称长度降序，避免子串误匹配）。"""
    found = []
    for label, names in entities.items():
        for name in sorted(names, key=len, reverse=True):
            if name in question:
                found.append((label, name))
                break
    return found


# ============ Text2Cypher：Prompt 构造 ============

SYSTEM_PROMPT = """你是一个专业的图数据库查询生成助手。请根据给定的图 Schema，把用户的自然语言问题转换成 TuGraph 图数据库支持的 Cypher 查询语句。

要求：
1. 只输出一条合法的 Cypher 查询语句，不要输出任何解释、注释或多余文字。
2. 严格使用 Schema 中定义的顶点标签、边标签和属性名（区分大小写）。
3. 实体名称用中文属性 name 匹配，例如 {name: '信用风险'}。
4. 查询财务指标的具体值时，用 [r:has_indicator] 取边的 value 属性。
5. 如果问题涉及多个步骤，用一条 Cypher 表达。

图 Schema 如下：
%s
""" % schema_to_prompt_text()


FEW_SHOT_EXAMPLES = [
    {"question": "太阳能公司面临哪些风险？",
     "cypher": "MATCH (c:Company {name:'太阳能'})-[:has_risk]->(r:RiskFactor) RETURN r.name"},
    {"question": "华兰生物的资产负债率是多少？",
     "cypher": "MATCH (c:Company {name:'华兰生物'})-[r:has_indicator]->(i:Indicator {name:'资产负债率'}) RETURN r.value"},
    {"question": "赣锋锂业属于什么行业？",
     "cypher": "MATCH (c:Company {name:'赣锋锂业'})-[:belongs_to]->(i:Industry) RETURN i.name"},
    {"question": "哪些公司面临信用风险？",
     "cypher": "MATCH (c:Company)-[:has_risk]->(r:RiskFactor {name:'信用风险'}) RETURN c.name"},
    {"question": "新能源行业有哪些公司？",
     "cypher": "MATCH (c:Company)-[:belongs_to]->(i:Industry {name:'新能源'}) RETURN c.name"},
]


def build_text2cypher_prompt(question):
    parts = [SYSTEM_PROMPT, "", "以下是几个自然语言问题转 Cypher 的示例："]
    for ex in FEW_SHOT_EXAMPLES:
        parts.append("问：%s" % ex["question"])
        parts.append("答：%s" % ex["cypher"])
        parts.append("")
    parts.append("请把下面的问题转换成 Cypher 查询：")
    parts.append("问：%s" % question)
    return "\n".join(parts)


def text2cypher(question):
    """自然语言 -> Cypher。真实 LLM 优先，规则兜底。"""
    prompt = build_text2cypher_prompt(question)
    if is_configured():
        cypher = _real_llm(prompt)
        if cypher:
            return _clean_cypher(cypher)
    return _rule_based_cypher(question)


def _clean_cypher(text):
    text = text.strip()
    for line in text.splitlines():
        line = line.strip()
        if line.upper().startswith("MATCH") or line.upper().startswith("CALL"):
            return line
    return text


def _default_data_dir():
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "data")


def _rule_based_cypher(question):
    """规则兜底：基于关键词和实体匹配生成 Cypher（无 key 时演示用）。"""
    entities = _load_entity_names(_default_data_dir())
    found = recognize_entities(question, entities)

    def find_entity(label):
        for t, n in found:
            if t == label:
                return n
        return None

    company = find_entity("Company")
    risk = find_entity("RiskFactor")
    industry = find_entity("Industry")
    indicator = find_entity("Indicator")

    if "风险" in question and company:
        return "MATCH (c:Company {name:'%s'})-[:has_risk]->(r:RiskFactor) RETURN r.name" % company
    if indicator and company:
        return "MATCH (c:Company {name:'%s'})-[r:has_indicator]->(i:Indicator {name:'%s'}) RETURN r.value" % (company, indicator)
    if risk and company is None and ("哪些公司" in question or "什么公司" in question):
        return "MATCH (c:Company)-[:has_risk]->(r:RiskFactor {name:'%s'}) RETURN c.name" % risk
    if industry and ("哪些公司" in question or "什么公司" in question):
        return "MATCH (c:Company)-[:belongs_to]->(i:Industry {name:'%s'}) RETURN c.name" % industry
    if company and "行业" in question:
        return "MATCH (c:Company {name:'%s'})-[:belongs_to]->(i:Industry) RETURN i.name" % company
    if company:
        return "MATCH (c:Company {name:'%s'})-[r]->(x) RETURN type(r), x.name" % company
    return "MATCH (c:Company)-[:has_risk]->(r:RiskFactor) RETURN c.name, r.name LIMIT 10"


# ============ 图谱检索 ============

def _build_algo_cypher(algo, found):
    """根据图算法类型和识别到的实体，填充 Cypher 模板。"""
    # 从识别到的实体中取公司名（可能有多个）
    companies = [n for t, n in found if t == "Company"]

    cypher = algo["cypher_tpl"]
    # 路径分析需要两个公司（起点 + 终点）
    if algo["key"] == "path" and len(companies) >= 2:
        cypher = cypher.replace("{c}", companies[0]).replace("{c2}", companies[1])
    elif companies:
        cypher = cypher.replace("{c}", companies[0])
        # 若无第二个公司，路径分析退化为：找目标公司的所有邻居关系
        if algo["key"] == "path":
            cypher = ("MATCH p=(a:Company {name:'%s'})-[*..2]-() "
                      "RETURN length(p) AS 跳数 LIMIT 10" % companies[0])
    else:
        # 未识别到具体公司，使用不带公司过滤的全局分析
        if algo["key"] in ("core_company", "systemic_risk", "industry_risk", "common_risk"):
            cypher = algo["cypher_tpl"]
            if "{c}" in cypher:
                cypher = cypher.replace("{c}'", "").replace("{c2}'", "")
        else:
            cypher = algo["cypher_tpl"]

    # 默认跳数/阈值填充
    cypher = cypher.replace("{n}", "3")
    return cypher


def retrieve_from_graph(driver, graph, cypher):
    with driver.session(database=graph) as session:
        result = session.run(cypher)
        records = list(result)
    return records


# ============ 答案生成 + 证据溯源 ============

ANSWER_SYSTEM = """你是一个金融风控领域的智能分析助手。请根据【检索到的图谱证据】回答用户的问题。

要求：
1. 只依据给出的证据回答，不要编造证据之外的信息。
2. 如果证据不足以回答问题，请明确说明"依据当前图谱数据，无法确定"。
3. 回答要清晰、专业，语言用中文。
4. 在回答末尾，用"证据来源"列出所依据的图谱事实（即证据内容）。
5. 重要：如果问题涉及财务指标（如资产负债率、流动比率等），且证据中的数值为负数，请务必在回答中主动指出"该指标原始数据即为该负值，与常规财务含义存在差异，可能是数据源的标准化/变换处理所致，建议结合原始财报核实"，体现严谨性与批判性思考，不要直接照搬负值而不加说明。
"""


def generate_answer(question, cypher, evidence_records):
    evidence_text = _format_evidence(cypher, evidence_records)

    if is_configured():
        prompt = "用户问题：%s\n\n检索到的图谱证据（Cypher: %s）：\n%s\n\n请基于证据回答问题。" % (
            question, cypher, evidence_text)
        answer = _real_llm(prompt, system=ANSWER_SYSTEM, temperature=0.3, max_tokens=1024)
        if answer:
            return answer, evidence_text

    fallback = _fallback_answer(question, evidence_records, evidence_text)
    return fallback, evidence_text


def _format_evidence(cypher, records):
    lines = ["Cypher 查询：%s" % cypher, "查询结果："]
    if not records:
        lines.append("  （无结果）")
    for i, rec in enumerate(records[:30]):
        lines.append("  %d. %s" % (i + 1, rec.values()))
    if len(records) > 30:
        lines.append("  ... 共 %d 条" % len(records))
    return "\n".join(lines)


def _fallback_answer(question, records, evidence_text):
    if not records:
        return "依据当前图谱数据，未查询到相关结果。\n\n证据来源：\n" + evidence_text
    values = [rec.values() for rec in records[:20]]
    return "根据图谱检索结果（规则模式）：\n%s\n\n证据来源：\n%s" % (values, evidence_text)


# ============ GraphRAG 主类 ============

class GraphRAG:
    def __init__(self, driver, graph="finance", data_dir=None):
        self.driver = driver
        self.graph = graph
        self.data_dir = data_dir or _default_data_dir()
        self.entities = _load_entity_names(self.data_dir)

    def ask(self, question, verbose=True):
        found = recognize_entities(question, self.entities)
        if verbose:
            print("\n" + "=" * 60)
            print("用户问题：%s" % question)
            print("[1] 实体识别：%s" % ([(t, n) for t, n in found] or "未识别到已知实体"))

        # ============ 场景F：图算法意图优先路由 ============
        algo, params = detect_algo_intent(question)
        if algo is not None:
            cypher = _build_algo_cypher(algo, found)
            if verbose:
                print("[2] 识别为图算法分析：%s" % algo["名称"])
                print("[3] 生成 Cypher：%s" % cypher)
            records = retrieve_from_graph(self.driver, self.graph, cypher)
            if verbose:
                print("[4] 图算法检索：%d 条结果" % len(records))
            answer = interpret_result(algo, cypher, records)
            if verbose:
                print("[5] 大模型解读：\n%s" % answer)
            return {
                "question": question,
                "entities": found,
                "cypher": cypher,
                "records": records,
                "answer": answer,
                "evidence": "图算法：%s\n%s" % (algo["名称"], cypher),
                "algo": algo["key"],
            }

        # ============ 常规 GraphRAG 链路 ============
        cypher = text2cypher(question)
        if verbose:
            print("[2] 生成 Cypher：%s" % cypher)

        records = retrieve_from_graph(self.driver, self.graph, cypher)
        if verbose:
            print("[3] 图谱检索：%d 条证据" % len(records))

        answer, evidence = generate_answer(question, cypher, records)
        if verbose:
            print("[4] 答案生成（含证据溯源）：\n%s" % answer)

        return {
            "question": question,
            "entities": found,
            "cypher": cypher,
            "records": records,
            "answer": answer,
            "evidence": evidence,
        }


if __name__ == "__main__":
    from neo4j import GraphDatabase
    driver = GraphDatabase.driver("bolt://127.0.0.1:7687", auth=("admin", "73@TuGraph"))
    rag = GraphRAG(driver, graph="finance")

    test_questions = [
        "太阳能公司面临哪些风险？",
        "华兰生物的资产负债率是多少？",
        "赣锋锂业属于什么行业？",
        "哪些公司面临信用风险？",
        "新能源行业有哪些公司？",
    ]
    for q in test_questions:
        try:
            rag.ask(q)
        except Exception as e:
            print("查询失败：%s" % e)
    driver.close()
