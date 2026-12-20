# -*- coding: utf-8 -*-
"""
实验4 演示脚本（录制视频专用）
================================
按顺序演示系统核心功能，录制视频时一次运行即可，无需手动敲多条命令。

运行前准备（虚拟机内）：
  1. sudo docker start tugraph_demo
  2. export LLM_API_KEY="sk-你的真实key"    # 关键：不设置则不会真实调用 DeepSeek
  3. cd /mnt/hgfs/tugraph/tugraph-lab4
  4. python scripts/demo.py

演示内容：
  第1步 知识图谱规模概览（实体/关系统计）
  第2步 典型 Cypher 查询验证
  第3步 GraphRAG 问答（Text2Cypher + 检索 + LLM答案 + 溯源）
  第4步 场景F：图算法 + LLM 解读（复杂关联分析）
"""
import sys
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "scripts"))

from neo4j import GraphDatabase
from graph_rag import GraphRAG

URI = "bolt://127.0.0.1:7687"
USER = "admin"
PASSWORD = "73@TuGraph"
GRAPH = "finance"


def pause(title):
    """打印分节标题，方便录制时停顿讲解。"""
    print("\n\n" + "#" * 70)
    print("## " + title)
    print("#" * 70)


def step1_scale(driver):
    """第1步：图谱规模概览。"""
    pause("第1步：知识图谱规模概览")
    with driver.session(database=GRAPH) as s:
        for label in ["Company", "RiskFactor", "Industry", "Indicator"]:
            c = s.run("MATCH (n:%s) RETURN count(n) AS c" % label).single()["c"]
            print("  顶点 %-12s : %d 个" % (label, c))
        for rel in ["has_indicator", "has_risk", "belongs_to"]:
            c = s.run("MATCH ()-[r:%s]->() RETURN count(r) AS c" % rel).single()["c"]
            print("  关系 %-12s : %d 条" % (rel, c))


def step2_cypher(driver):
    """第2步：典型查询 + 多跳 + 图算法查询演示。"""
    pause("第2步：Cypher 验证（典型查询 / 多跳 / 图算法）")

    demos = [
        ("典型查询：太阳能公司的风险因子",
         "MATCH (c:Company {name:'太阳能'})-[:has_risk]->(r:RiskFactor) RETURN r.name"),
        ("典型查询：华兰生物资产负债率",
         "MATCH (c:Company {name:'华兰生物'})-[r:has_indicator]->(i:Indicator {name:'资产负债率'}) RETURN r.value"),
        ("多跳查询：与太阳能共享风险的公司",
         "MATCH (a:Company {name:'太阳能'})-[:has_risk]->(r:RiskFactor)<-[:has_risk]-(b:Company) WHERE a<>b RETURN DISTINCT b.name LIMIT 5"),
    ]
    for title, q in demos:
        print("\n  [%s]" % title)
        print("  Cypher: %s" % q)
        with driver.session(database=GRAPH) as s:
            for rec in s.run(q):
                print("    ->", rec.values())


def step3_graphrag(rag):
    """第3步：GraphRAG 完整链路。"""
    pause("第3步：GraphRAG 检索增强问答（核心）")
    questions = [
        "太阳能公司面临哪些风险？",
        "华兰生物的资产负债率是多少？",
        "赣锋锂业属于什么行业？",
    ]
    for q in questions:
        rag.ask(q)


def step4_algo(rag):
    """第4步：场景F 图算法 + LLM 解读。"""
    pause("第4步：场景F 复杂关联分析（图算法 + 大模型解读）")
    questions = [
        "哪些公司风险最多？",          # 核心风险节点（度数中心性）
        "什么风险影响的公司最多？",      # 系统性风险因子
        "哪个行业风险水平最高？",        # 行业风险聚集
    ]
    for q in questions:
        rag.ask(q)


def main():
    driver = GraphDatabase.driver(URI, auth=(USER, PASSWORD))
    rag = GraphRAG(driver, graph=GRAPH)

    step1_scale(driver)
    step2_cypher(driver)
    step3_graphrag(rag)
    step4_algo(rag)

    driver.close()
    print("\n" + "#" * 70)
    print("## 演示结束")
    print("#" * 70)


if __name__ == "__main__":
    main()
