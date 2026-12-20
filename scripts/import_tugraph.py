# -*- coding: utf-8 -*-
"""
实验4 TuGraph 导入脚本
将自主构建的企业信用风险知识图谱导入 TuGraph（图名：finance）
4 类实体 + 3 种关系
运行环境：虚拟机内（TuGraph Bolt 端口 7687）
"""
import csv
import os
from neo4j import GraphDatabase

# ============ 连接配置 ============
URI = "bolt://127.0.0.1:7687"
USER = "admin"
PASSWORD = "73@TuGraph"
GRAPH = "finance"   # 图名

# 数据目录（虚拟机内路径，通过共享文件夹访问）
DATA_DIR = "/mnt/hgfs/tugraph/tugraph-lab4/data"

# ============ Schema 定义 ============
# 4 类实体（顶点标签），主键均为 name
VERTEX_LABELS = {
    "Company": "name",
    "RiskFactor": "name",
    "Industry": "name",
    "Indicator": "name",
}
# 3 种关系（边标签）
EDGE_LABELS = {
    "has_indicator": ("Company", "Indicator"),   # 带 value 属性
    "has_risk": ("Company", "RiskFactor"),
    "belongs_to": ("Company", "Industry"),
}


def read_csv(name):
    path = os.path.join(DATA_DIR, name)
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def import_into_tugraph():
    driver = GraphDatabase.driver(URI, auth=(USER, PASSWORD))
    driver.verify_connectivity()
    print(f"连接 TuGraph 成功：{URI}，图名 {GRAPH}")

    # ---------- 1. 创建顶点 ----------
    print("\n[1/3] 创建顶点...")
    vertex_files = {
        "Company": "company.csv",
        "RiskFactor": "risk_factor.csv",
        "Industry": "industry.csv",
        "Indicator": "indicator.csv",
    }
    for label, fname in vertex_files.items():
        rows = read_csv(fname)
        pk = VERTEX_LABELS[label]
        with driver.session(database=GRAPH) as session:
            for r in rows:
                pkval = r[pk]
                session.run(
                    f"MERGE (n:{label} {{{pk}: $pk}})",
                    pk=pkval,
                )
        print(f"  {label}: {len(rows)} 个")

    # ---------- 2. 创建关系 ----------
    print("\n[2/3] 创建关系...")
    # has_indicator 带 value 属性
    ind_rows = read_csv("has_indicator.csv")
    with driver.session(database=GRAPH) as session:
        for r in ind_rows:
            c = r["company_name"]
            ind = r["indicator"]
            val = r["value"]
            session.run(
                "MATCH (a:Company {name: $c}), (b:Indicator {name: $ind}) "
                "MERGE (a)-[:has_indicator {value: toFloat($val)}]->(b)",
                c=c, ind=ind, val=val,
            )
    print(f"  has_indicator: {len(ind_rows)} 条")

    # has_risk
    risk_rows = read_csv("has_risk.csv")
    with driver.session(database=GRAPH) as session:
        for r in risk_rows:
            c = r["company_name"]
            rf = r["risk_factor"]
            session.run(
                "MATCH (a:Company {name: $c}), (b:RiskFactor {name: $rf}) "
                "MERGE (a)-[:has_risk]->(b)",
                c=c, rf=rf,
            )
    print(f"  has_risk: {len(risk_rows)} 条")

    # belongs_to
    belong_rows = read_csv("belongs_to.csv")
    with driver.session(database=GRAPH) as session:
        for r in belong_rows:
            c = r["company_name"]
            ind = r["industry"]
            session.run(
                "MATCH (a:Company {name: $c}), (b:Industry {name: $ind}) "
                "MERGE (a)-[:belongs_to]->(b)",
                c=c, ind=ind,
            )
    print(f"  belongs_to: {len(belong_rows)} 条")

    # ---------- 3. 统计 ----------
    print("\n[3/3] 导入后统计...")
    with driver.session(database=GRAPH) as session:
        for label in VERTEX_LABELS:
            cnt = session.run(
                f"MATCH (n:{label}) RETURN count(n) AS c"
            ).single()["c"]
            print(f"  {label}: {cnt}")
        for rel in EDGE_LABELS:
            cnt = session.run(
                f"MATCH ()-[r:{rel}]->() RETURN count(r) AS c"
            ).single()["c"]
            print(f"  {rel}: {cnt}")

    driver.close()
    print("\n导入完成！")


if __name__ == "__main__":
    import_into_tugraph()
