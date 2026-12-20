# -*- coding: utf-8 -*-
"""
实验4 企业信用风险知识图谱 GraphRAG 智能问答系统 —— Flask 后端
================================================================
提供接口：
  GET  /                    → 前端页面
  POST /api/ask             → GraphRAG 问答（实体识别→Text2Cypher→检索→答案+溯源）
  GET  /api/graph           → 知识图谱可视化数据（力导向图：公司-风险/行业/指标）
  GET  /api/risk_overview   → 风控分析面板（风险聚集公司/系统性风险因子/行业风险水平）

运行：python app.py   → 浏览器访问 http://<虚拟机IP>:5000
"""
import os
import sys

# 让 app.py 能 import 到 scripts 下的 graph_rag / schema / llm_api
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(BASE, "scripts")
sys.path.insert(0, SCRIPTS)

from flask import Flask, request, jsonify, render_template
from neo4j import GraphDatabase

from graph_rag import GraphRAG

# ============ 连接配置 ============
URI = "bolt://127.0.0.1:7687"
USER = "admin"
PASSWORD = "73@TuGraph"
GRAPH = "finance"

# 显式指定 static 和 templates 目录（确保 Flask 正确定位）
_WEBAPP_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(
    __name__,
    static_folder=os.path.join(_WEBAPP_DIR, "static"),
    template_folder=os.path.join(_WEBAPP_DIR, "templates"),
)

# 全局 driver + GraphRAG 实例（懒加载，避免启动时未连库报错）
_driver = None
_rag = None


def get_driver():
    global _driver
    if _driver is None:
        _driver = GraphDatabase.driver(URI, auth=(USER, PASSWORD))
    return _driver


def get_rag():
    global _rag
    if _rag is None:
        _rag = GraphRAG(get_driver(), graph=GRAPH)
    return _rag


# ============ 页面 ============
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/test")
def test_page():
    return render_template("test.html")


@app.route("/static/echarts.min.js")
def serve_echarts():
    """显式返回 echarts.min.js（兜底，避免 static 目录定位问题）。"""
    from flask import send_file
    path = os.path.join(_WEBAPP_DIR, "static", "echarts.min.js")
    return send_file(path, mimetype="application/javascript")


# ============ GraphRAG 问答 ============
@app.route("/api/ask", methods=["POST"])
def api_ask():
    data = request.get_json(force=True)
    question = (data.get("question") or "").strip()
    if not question:
        return jsonify({"error": "问题不能为空"}), 400
    try:
        rag = get_rag()
        result = rag.ask(question, verbose=False)
        # 序列化：records 是 neo4j Record 对象，转成 list
        records = [rec.values() for rec in result["records"]]
        return jsonify({
            "question": result["question"],
            "entities": [list(e) for e in result["entities"]],
            "cypher": result["cypher"],
            "records": records,
            "answer": result["answer"],
            "evidence": result["evidence"],
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============ 知识图谱可视化数据 ============
@app.route("/api/graph", methods=["GET"])
def api_graph():
    """返回力导向图数据：中心公司 + 关联的风险/行业/指标。"""
    center = request.args.get("center", "太阳能")
    limit = int(request.args.get("limit", 100))
    # 修复中文编码：只有当 center 看起来是 latin-1 误解码（含 mojibake）时才恢复。
    # 判断方式：尝试 latin-1->utf-8 重编码，若结果含正常中文则采用，否则保持原样。
    _fixed = None
    try:
        _candidate = center.encode("latin-1").decode("utf-8")
        # 若候选结果包含 CJK 字符，说明确实是 latin-1 误解码，采用修复值
        if any("\u4e00" <= ch <= "\u9fff" for ch in _candidate):
            _fixed = _candidate
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    if _fixed is not None:
        center = _fixed
    # 转义单引号，防止 Cypher 注入
    center_esc = center.replace("'", "\\'")
    try:
        driver = get_driver()
        with driver.session(database=GRAPH) as session:
            # 中心公司本身
            nodes = [{"id": center, "label": "Company", "name": center}]
            links = []
            node_set = {center}

            def add_node(nid, label, name):
                if nid not in node_set:
                    node_set.add(nid)
                    nodes.append({"id": nid, "label": label, "name": name})

            # 1. 公司 -> 风险因子
            res = session.run(
                "MATCH (c:Company {name:'%s'})-[:has_risk]->(r:RiskFactor) "
                "RETURN r.name LIMIT %d" % (center_esc, limit))
            for rec in res:
                rf = rec["r.name"]
                add_node("risk:" + rf, "RiskFactor", rf)
                links.append({"source": center, "target": "risk:" + rf, "rel": "has_risk"})

            # 2. 公司 -> 行业
            res = session.run(
                "MATCH (c:Company {name:'%s'})-[:belongs_to]->(i:Industry) "
                "RETURN i.name" % center_esc)
            for rec in res:
                ind = rec["i.name"]
                add_node("ind:" + ind, "Industry", ind)
                links.append({"source": center, "target": "ind:" + ind, "rel": "belongs_to"})

            # 3. 公司 -> 财务指标
            res = session.run(
                "MATCH (c:Company {name:'%s'})-[r:has_indicator]->(i:Indicator) "
                "RETURN i.name, r.value" % center_esc)
            for rec in res:
                iname = rec["i.name"]
                val = rec["r.value"]
                nid = "indicator:" + iname
                add_node(nid, "Indicator", iname + "=" + str(val))
                links.append({"source": center, "target": nid, "rel": "has_indicator"})

            # 4. 同行业公司（扩展一层）
            res = session.run(
                "MATCH (c:Company {name:'%s'})-[:belongs_to]->(i:Industry)"
                "<-[:belongs_to]-(b:Company) WHERE b.name <> '%s' "
                "RETURN b.name LIMIT %d" % (center_esc, center_esc, limit))
            for rec in res:
                bname = rec["b.name"]
                add_node(bname, "Company", bname)
                links.append({"source": center, "target": bname, "rel": "同行业"})

        return jsonify({"nodes": nodes, "links": links})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============ 风控分析面板 ============
@app.route("/api/risk_overview", methods=["GET"])
def api_risk_overview():
    """返回风控分析：风险聚集公司Top、系统性风险因子、行业风险水平。"""
    try:
        driver = get_driver()
        with driver.session(database=GRAPH) as session:
            # 1. 风险聚集公司 Top10
            top_companies = []
            res = session.run(
                "MATCH (c:Company)-[:has_risk]->(r:RiskFactor) "
                "RETURN c.name, count(r) AS cnt ORDER BY cnt DESC LIMIT 10")
            for rec in res:
                top_companies.append({"name": rec["c.name"], "count": rec["cnt"]})

            # 2. 系统性风险因子 Top10（被最多公司关联）
            top_risks = []
            res = session.run(
                "MATCH (rf:RiskFactor)<-[:has_risk]-(c:Company) "
                "RETURN rf.name, count(c) AS cnt ORDER BY cnt DESC LIMIT 10")
            for rec in res:
                top_risks.append({"name": rec["rf.name"], "count": rec["cnt"]})

            # 3. 行业风险水平 Top10（各行业风险因子数）
            industry_risk = []
            res = session.run(
                "MATCH (i:Industry)<-[:belongs_to]-(c:Company)-[:has_risk]->(r:RiskFactor) "
                "WITH i, count(DISTINCT c) AS cc, count(DISTINCT r) AS rc "
                "RETURN i.name, cc, rc ORDER BY rc DESC LIMIT 10")
            for rec in res:
                industry_risk.append({
                    "name": rec["i.name"],
                    "company_count": rec["cc"],
                    "risk_count": rec["rc"],
                })

            # 4. 总体规模
            total_company = session.run("MATCH (c:Company) RETURN count(c) AS c").single()["c"]
            total_risk = session.run("MATCH (r:RiskFactor) RETURN count(r) AS c").single()["c"]
            total_industry = session.run("MATCH (i:Industry) RETURN count(i) AS c").single()["c"]
            total_has_risk = session.run("MATCH ()-[r:has_risk]->() RETURN count(r) AS c").single()["c"]

        return jsonify({
            "top_companies": top_companies,
            "top_risks": top_risks,
            "industry_risk": industry_risk,
            "stats": {
                "company": total_company,
                "risk_factor": total_risk,
                "industry": total_industry,
                "has_risk": total_has_risk,
            },
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
