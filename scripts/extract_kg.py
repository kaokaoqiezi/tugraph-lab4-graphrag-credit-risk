# -*- coding: utf-8 -*-
"""
实验4 自主知识图谱构建 — 实体抽取与关系抽取脚本
================================================================
数据源：MCRLS 制造业信用风险文本数据集（真实 A 股上市公司年报文本）
  1. 最终回归.xlsx        —— 8525 条公司-年份财务指标记录（真实结构化数据）
  2. 待检测句典.xlsx      —— 27027 句年报原文（sign: 2风险 / 1正面 / 0中性）
  3. 待检测句典后续.xlsx   —— 9811 句年报原文
  4. cidian.xlsx          —— 391 个金融风险关键词

本脚本【自主】完成以下抽取，不依赖任何现成知识图谱：
  · 实体抽取：
      - Company   （公司）：从财务指标表去重提取，主键 name
      - RiskFactor（风险因子）：从风险关键词词典 + 风险句规则匹配抽取
      - Industry  （行业）：从句子文本中匹配行业名称
  · 关系抽取：
      - has_indicator（公司 -> 财务指标）：从财务指标表抽取 7 类指标
      - has_risk     （公司 -> 风险因子）：句子含公司名 且 含风险关键词
      - located_in   （公司 -> 地区）：从句子中识别公司所在地（可选，规模不足则省）

输出：data/ 下标准 CSV，供 TuGraph 导入
================================================================
"""
import os
import re
import csv
import json
from collections import defaultdict, Counter

import openpyxl

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(BASE, "raw_text")
OUT = os.path.join(BASE, "data")


# ============ 风险关键词词典（从 cidian.xlsx 读取） ============
def load_keywords():
    wb = openpyxl.load_workbook(os.path.join(RAW, "cidian.xlsx"), read_only=True)
    ws = wb.worksheets[0]
    kws = []
    for r in ws.iter_rows(values_only=True):
        v = r[0]
        if v and str(v).strip() and str(v).strip() != "关键词":
            kws.append(str(v).strip())
    wb.close()
    return kws


# 风险语义特征（用于从词典中筛选真正的风险因子，避免中性金融术语混入）
RISK_MARKERS = [
    "风险", "违约", "坏账", "诉讼", "危机", "下跌", "下滑", "亏损", "减值",
    "退市", "不利", "压力", "波动", "不确定", "衰退", "失误", "失败",
    "危害", "罚款", "事故", "困难", "积压", "加剧", "停滞", "不足",
    "收紧", "恶化", "冲突", "隐患", "紧缩", "损失",
]

# 显式排除的误筛词（含风险标记字符但实际为中性词）
RISK_EXCLUDE = {"战略", "挑战", "风险控制"}


def is_risk_keyword(kw):
    """判断一个关键词是否具有明确的风险/负面语义。"""
    if kw in RISK_EXCLUDE:
        return False
    for m in RISK_MARKERS:
        if m in kw:
            return True
    return False


def load_risk_keywords():
    """加载并筛选出真正具有风险语义的关键词作为风险因子。"""
    all_kws = load_keywords()
    risk_kws = [k for k in all_kws if is_risk_keyword(k)]
    # 按长度降序，长词优先匹配（避免"风险"覆盖"信用风险"）
    risk_kws.sort(key=lambda x: -len(x))
    return risk_kws, all_kws


# 行业名称词典（用于行业实体抽取，覆盖制造业常见细分行业）
# 按"具体→宽泛"排序：具体行业词优先匹配，避免宽泛词（如"汽车""电子"）在无关文本中误命中
INDUSTRY_NAMES = [
    "生物医药", "医疗器械", "化学制药", "原料药", "锂电", "半导体", "芯片",
    "光伏", "新能源", "航空航天", "智能制造", "高端装备", "机器人", "军工",
    "造纸", "橡胶", "塑料", "建材", "有色", "煤炭", "石油", "天然气",
    "白酒", "啤酒", "乳业", "饲料", "食品", "饮料", "纺织", "服装",
    "钢铁", "船舶", "铁路", "通信", "计算机", "软件", "环保", "电力",
    "矿业", "农业", "医药", "制药", "化工", "机械", "电子", "电气",
    "家电", "汽车",
]

# 宽泛行业词：容易在无关文本中误命中，仅在无更具体行业命中时才作为兜底
BROAD_INDUSTRIES = {"汽车", "电子", "机械", "电气", "化工", "医药", "食品", "钢铁"}


def extract_industry(text):
    """从文本中匹配行业名称，返回 (具体行业列表, 宽泛行业列表)。"""
    found_specific = []
    found_broad = []
    for ind in INDUSTRY_NAMES:
        if ind in text:
            if ind in BROAD_INDUSTRIES:
                found_broad.append(ind)
            else:
                found_specific.append(ind)
    return found_specific, found_broad


# ============ 读取财务指标表，抽取 Company 实体 + has_indicator 关系 ============
def extract_companies():
    wb = openpyxl.load_workbook(os.path.join(RAW, "最终回归.xlsx"), read_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    header = rows[0]  # 公司名称, 归一化得分, 现金营运指数, 资产负债率, 流动比率, 净资产收益率, 权益乘数, 现金比率, 安全评分_PCA
    wb.close()

    companies = {}  # name -> dict(指标最新值)
    for r in rows[1:]:
        name = str(r[0]).strip()
        if not name:
            continue
        # 同名公司保留一条（取归一化得分绝对值最大的记录，即信息量最大）
        score = r[1] if isinstance(r[1], (int, float)) else 0
        if name not in companies:
            companies[name] = r
        else:
            prev = companies[name][1] if isinstance(companies[name][1], (int, float)) else 0
            if abs(score) > abs(prev):
                companies[name] = r

    # 写出公司实体 CSV
    comp_rows = []
    indicator_rows = []  # 公司-指标关系（把 7 项指标拆成关系，便于图查询）
    indicators = ["现金营运指数", "资产负债率", "流动比率",
                  "净资产收益率", "权益乘数", "现金比率"]
    for name, r in companies.items():
        comp_rows.append([name])
        for idx, ind_name in enumerate(indicators):
            col_idx = idx + 2  # header[2..7] 对应这些指标
            val = r[col_idx]
            if val is not None:
                try:
                    val = round(float(val), 4)
                except (TypeError, ValueError):
                    continue
                indicator_rows.append([name, ind_name, val])

    # 财务指标作为独立实体（6 类指标）
    indicator_entity_rows = [[ind] for ind in indicators]

    print(f"[实体] Company: {len(comp_rows)} 家（去重后）")
    print(f"[实体] Indicator: {len(indicator_entity_rows)} 类")
    print(f"[关系] has_indicator: {len(indicator_rows)} 条")
    return comp_rows, indicator_entity_rows, indicator_rows, companies


# ============ 从年报句子抽取 RiskFactor 实体 + has_risk 关系 ============
def extract_risk_factors(companies, keywords):
    # 合并两个句典
    sentences = []
    for fname in ["待检测句典.xlsx", "待检测句典后续.xlsx"]:
        wb = openpyxl.load_workbook(os.path.join(RAW, fname), read_only=True)
        ws = wb.worksheets[0]
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i == 0:
                continue
            sent = str(row[0]).strip() if row[0] else ""
            sign = row[1] if row[1] is not None else 0
            if sent:
                sentences.append((sent, sign))
        wb.close()
    print(f"[数据] 年报句子总数: {len(sentences)}")

    # 风险因子实体：以关键词为标准化风险因子名
    # 一个风险因子 = 词典关键词（标准化），而非原句，保证实体可对齐、可合并
    risk_set = set()
    for kw in keywords:
        risk_set.add(kw)

    # 建立 公司名 -> 风险因子 的关系：
    #   规则：句子中同时出现某公司名称 且 命中某风险关键词
    comp_name_set = set(companies.keys())
    has_risk_rows = []
    risk_freq = Counter()
    comp_risk = defaultdict(set)  # 公司 -> 风险因子集合

    for sent, sign in sentences:
        # 1. 找出句子中出现的公司名
        hit_companies = [c for c in comp_name_set if c in sent]
        if not hit_companies:
            continue
        # 2. 找出句子中命中的风险关键词
        hit_risks = [kw for kw in keywords if kw in sent]
        if not hit_risks:
            continue
        # 3. 建立关系（公司 x 风险因子）
        for c in hit_companies:
            for rk in hit_risks:
                comp_risk[c].add(rk)
                risk_freq[rk] += 1

    # 写出关系（去重）
    for c in comp_risk:
        for rk in comp_risk[c]:
            has_risk_rows.append([c, rk])

    # 风险因子实体：只保留至少被一家公司关联到的风险因子（保证语义有效）
    valid_risks = sorted(set(rk for _, rk in has_risk_rows))
    risk_rows = [[rk] for rk in valid_risks]

    print(f"[实体] RiskFactor: {len(risk_rows)} 个（有效，被公司关联）")
    print(f"[关系] has_risk: {len(has_risk_rows)} 条")
    return risk_rows, has_risk_rows


# ============ 从句子抽取 Industry 实体 + belongs_to 关系 ============
def extract_industries(sentences_list, companies):
    # 行业实体来自句子中匹配行业名称
    # 抽取逻辑优化：具体行业词（锂电/光伏/半导体等）优先于宽泛词（汽车/电子/机械等），
    #   避免"赣锋锂业→汽车"这类把下游提及误判为主营行业的问题
    comp_specific = defaultdict(Counter)   # 公司 -> 具体行业 计数
    comp_broad = defaultdict(Counter)      # 公司 -> 宽泛行业 计数
    for sent, sign in sentences_list:
        sp, br = extract_industry(sent)
        if not sp and not br:
            continue
        hit_companies = [c for c in companies if c in sent]
        if not hit_companies:
            continue
        for c in hit_companies:
            for ind in sp:
                comp_specific[c][ind] += 1
            for ind in br:
                comp_broad[c][ind] += 1

    # 行业实体：所有被命中的行业（具体 + 宽泛）
    all_industry_names = set()
    belongs_rows = []
    for c in set(list(comp_specific.keys()) + list(comp_broad.keys())):
        if comp_specific[c]:
            # 有具体行业 → 优先用具体行业（取计数最高的）
            top_ind = comp_specific[c].most_common(1)[0][0]
        elif comp_broad[c]:
            # 无具体行业 → 兜底用宽泛行业
            top_ind = comp_broad[c].most_common(1)[0][0]
        else:
            continue
        belongs_rows.append([c, top_ind])
        all_industry_names.add(top_ind)

    # 行业实体 = 所有实际被公司归属的行业名（不再包含无人归属的空行业）
    industry_rows = sorted([[ind] for ind in all_industry_names])

    print(f"[实体] Industry: {len(industry_rows)} 个（实际被公司归属）")
    print(f"[关系] belongs_to: {len(belongs_rows)} 条")
    return industry_rows, belongs_rows


# ============ 写出 CSV ============
def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"  写入 {os.path.basename(path)}: {len(rows)} 行")


def main():
    os.makedirs(OUT, exist_ok=True)
    print("=" * 60)
    print("实验4 自主知识图谱构建：企业信用风险知识图谱")
    print("=" * 60)

    # 1. 加载风险关键词（筛选出真正具有风险语义的词）
    risk_keywords, all_keywords = load_risk_keywords()
    print(f"[词典] 原始关键词: {len(all_keywords)} 个，筛选出风险语义词: {len(risk_keywords)} 个")

    # 2. 公司实体 + 财务指标实体 + 关系
    comp_rows, indicator_entity_rows, indicator_rows, companies = extract_companies()

    # 3. 加载全部句子（供风险因子和行业抽取共用）
    sentences = []
    for fname in ["待检测句典.xlsx", "待检测句典后续.xlsx"]:
        wb = openpyxl.load_workbook(os.path.join(RAW, fname), read_only=True)
        ws = wb.worksheets[0]
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i == 0:
                continue
            sent = str(row[0]).strip() if row[0] else ""
            sign = row[1] if row[1] is not None else 0
            if sent:
                sentences.append((sent, sign))
        wb.close()

    # 4. 风险因子实体 + has_risk 关系
    risk_rows, has_risk_rows = extract_risk_factors(companies, risk_keywords)

    # 5. 行业实体 + belongs_to 关系
    industry_rows, belongs_rows = extract_industries(sentences, set(companies.keys()))

    # 6. 写出全部 CSV
    print("\n开始写出 CSV...")
    write_csv(os.path.join(OUT, "company.csv"), ["name"], comp_rows)
    write_csv(os.path.join(OUT, "risk_factor.csv"), ["name"], risk_rows)
    write_csv(os.path.join(OUT, "industry.csv"), ["name"], industry_rows)
    write_csv(os.path.join(OUT, "indicator.csv"), ["name"], indicator_entity_rows)
    write_csv(os.path.join(OUT, "has_indicator.csv"),
              ["company_name", "indicator", "value"], indicator_rows)
    write_csv(os.path.join(OUT, "has_risk.csv"),
              ["company_name", "risk_factor"], has_risk_rows)
    write_csv(os.path.join(OUT, "belongs_to.csv"),
              ["company_name", "industry"], belongs_rows)

    # 7. 汇总
    print("\n" + "=" * 60)
    total_ent = len(comp_rows) + len(risk_rows) + len(industry_rows) + len(indicator_entity_rows)
    total_rel = len(indicator_rows) + len(has_risk_rows) + len(belongs_rows)
    print("最终规模：")
    print(f"  实体：公司 {len(comp_rows)} + 风险因子 {len(risk_rows)} + 行业 {len(industry_rows)} + 指标 {len(indicator_entity_rows)} = {total_ent}")
    print(f"  关系：has_indicator {len(indicator_rows)} + has_risk {len(has_risk_rows)} + belongs_to {len(belongs_rows)} = {total_rel}")
    print("=" * 60)


if __name__ == "__main__":
    main()
