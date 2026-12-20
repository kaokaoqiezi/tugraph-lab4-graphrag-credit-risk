# -*- coding: utf-8 -*-
"""
实验4 标准 Cypher 验证查询
企业信用风险知识图谱
覆盖：典型查询(≥5种) + 多跳关联查询(≥2种) + 图算法(场景F)
"""
from neo4j import GraphDatabase

URI = "bolt://127.0.0.1:7687"
USER = "admin"
PASSWORD = "73@TuGraph"
GRAPH = "finance"


def run_queries():
    driver = GraphDatabase.driver(URI, auth=(USER, PASSWORD))
    driver.verify_connectivity()
    print("=" * 70)
    print("实验4 企业信用风险知识图谱 — Cypher 验证查询")
    print("=" * 70)

    queries = [
        # ---- 典型查询 ----
        ("Q1 查询某公司的所有风险因子", "MATCH (c:Company {name:'太阳能'})-[:has_risk]->(r:RiskFactor) RETURN c.name, collect(r.name) AS 风险因子"),
        ("Q2 查询某公司的财务指标", "MATCH (c:Company {name:'华兰生物'})-[:has_indicator]->(i:Indicator) RETURN c.name, i.name, 0 AS value LIMIT 10"),
        ("Q3 查询某公司的财务指标及具体值", "MATCH (c:Company {name:'华兰生物'})-[r:has_indicator]->(i:Indicator) RETURN c.name, i.name AS 指标, r.value AS 值"),
        ("Q4 查询某公司所属行业", "MATCH (c:Company {name:'赣锋锂业'})-[:belongs_to]->(i:Industry) RETURN c.name, i.name"),
        ("Q5 查询某行业下有哪些公司", "MATCH (c:Company)-[:belongs_to]->(i:Industry {name:'新能源'}) RETURN c.name LIMIT 15"),
        ("Q6 查询受某风险影响的所有公司", "MATCH (c:Company)-[:has_risk]->(r:RiskFactor {name:'信用风险'}) RETURN c.name LIMIT 15"),
        ("Q7 查询关联风险最多的公司(风险聚集)", "MATCH (c:Company)-[:has_risk]->(r:RiskFactor) RETURN c.name, count(r) AS 风险数 ORDER BY 风险数 DESC LIMIT 10"),
        # ---- 多跳关联查询 ----
        ("Q8 两跳：公司->风险因子->同风险的其他公司", "MATCH (a:Company {name:'太阳能'})-[:has_risk]->(r:RiskFactor)<-[:has_risk]-(b:Company) WHERE a <> b RETURN r.name AS 共同风险, b.name AS 关联公司 LIMIT 15"),
        ("Q9 两跳：公司->行业->同行业其他公司", "MATCH (a:Company {name:'赣锋锂业'})-[:belongs_to]->(i:Industry)<-[:belongs_to]-(b:Company) WHERE a <> b RETURN i.name AS 行业, b.name AS 同行业公司 LIMIT 15"),
        ("Q10 三跳：公司->行业->同行业公司->风险因子", "MATCH (a:Company {name:'赣锋锂业'})-[:belongs_to]->(i:Industry)<-[:belongs_to]-(b:Company)-[:has_risk]->(r:RiskFactor) RETURN b.name AS 同行业公司, r.name AS 风险 LIMIT 15"),
        # ---- 图算法查询（场景F：复杂关联分析）----
        ("Q11 路径查找：两家公司间≤4跳的关联路径", "MATCH p=(a:Company {name:'太阳能'})-[*..4]-(b:Company {name:'中泰化学'}) RETURN length(p) AS 跳数 LIMIT 5"),
        ("Q12 度数中心性：风险网络中关联最多的公司(核心风险节点)", "MATCH (c:Company)-[r]-() RETURN c.name, count(r) AS degree ORDER BY degree DESC LIMIT 10"),
        ("Q13 度数中心性：被最多公司关联的风险因子(系统性风险)", "MATCH (rf:RiskFactor)-[r]-() RETURN rf.name, count(r) AS degree ORDER BY degree DESC LIMIT 10"),
        ("Q14 共同风险分析：与目标公司共享≥3个风险因子的公司(风险共同体)", "MATCH (a:Company {name:'太阳能'})-[:has_risk]->(r:RiskFactor)<-[:has_risk]-(b:Company) WHERE a <> b WITH b, count(DISTINCT r) AS 共同风险数 WHERE 共同风险数 >= 3 RETURN b.name AS 公司, 共同风险数 ORDER BY 共同风险数 DESC LIMIT 10"),
        ("Q15 行业风险聚集：各行业公司平均关联风险数(行业风险水平)", "MATCH (i:Industry)<-[:belongs_to]-(c:Company)-[:has_risk]->(r:RiskFactor) WITH i, count(DISTINCT c) AS 公司数, count(DISTINCT r) AS 风险因子数 RETURN i.name AS 行业, 公司数, 风险因子数 ORDER BY 风险因子数 DESC LIMIT 10"),
    ]

    for title, q in queries:
        print(f"\n{'—' * 50}\n{title}\nCypher: {q}")
        try:
            with driver.session(database=GRAPH) as s:
                result = s.run(q)
                recs = list(result)
                if not recs:
                    print("  (无结果)")
                for r in recs[:10]:
                    print("  ", r.values())
                if len(recs) > 10:
                    print(f"  ... 共 {len(recs)} 条")
        except Exception as e:
            print(f"  [错误] {e}")

    driver.close()
    print("\n" + "=" * 70)
    print("验证完成")


if __name__ == "__main__":
    run_queries()
