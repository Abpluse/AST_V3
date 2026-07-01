"""
报告生成器 (report.py)
======================
生成选股结果报告:
  - candidate_pool.md: T1(通过)/T2(否决)/T3(L2排除) 候选池报告
  - tomorrow_plan.md: 次日操作计划
  - pool_{a,b,c,t3}.json: 中间池快照
"""

import json
import os
from typing import List
from models import Stock, OperationPlan, PoolSnapshot
from datetime import datetime


def generate_reports(
    snapshot: PoolSnapshot,
    output_dir: str = "outputs",
    date_str: str = "",
) -> dict:
    """
    生成所有报告文件

    Args:
        snapshot: 完整流程快照
        output_dir: 输出目录
        date_str: 日期字符串 (如 '20260701')

    Returns:
        {report_type: file_path} 生成的文件路径字典
    """
    if not date_str:
        date_str = datetime.now().strftime("%Y%m%d")

    # 创建输出目录
    pools_dir = os.path.join(output_dir, "pools", date_str)
    daily_dir = os.path.join(output_dir, "daily", date_str)
    os.makedirs(pools_dir, exist_ok=True)
    os.makedirs(daily_dir, exist_ok=True)

    file_map = {}

    # 1. 保存pool快照
    file_map["pool_a"] = _save_pool_json(snapshot.pool_a, pools_dir, "pool_a.json")
    file_map["pool_b"] = _save_pool_json(snapshot.pool_b, pools_dir, "pool_b.json")
    file_map["pool_t3"] = _save_pool_json(snapshot.pool_t3, pools_dir, "pool_t3.json")
    file_map["pool_c"] = _save_pool_json(snapshot.pool_c, pools_dir, "pool_c.json")
    file_map["vetoed"] = _save_pool_json(snapshot.vetoed, pools_dir, "vetoed.json")

    # 2. 生成候选池报告
    md_path = os.path.join(daily_dir, "candidate_pool.md")
    md_content = _generate_candidate_md(snapshot, date_str)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_content)
    file_map["candidate_pool"] = md_path

    # 3. 生成次日操作计划
    plan_path = os.path.join(daily_dir, "tomorrow_plan.md")
    plan_content = _generate_tomorrow_plan_md(snapshot.plans, date_str)
    with open(plan_path, "w", encoding="utf-8") as f:
        f.write(plan_content)
    file_map["tomorrow_plan"] = plan_path

    return file_map


def _save_pool_json(stocks: list, directory: str, filename: str) -> str:
    """
    保存池快照为JSON

    Args:
        stocks: Stock对象列表
        directory: 保存目录
        filename: 文件名

    Returns:
        完整文件路径
    """
    filepath = os.path.join(directory, filename)

    data = []
    for s in stocks:
        if hasattr(s, "__dict__"):
            # Stock dataclass → dict
            stock_dict = {}
            for field in [
                "code", "name", "price", "change_pct", "is_st", "sector",
                "score_8d", "score_total", "m39_level", "m50_triggered",
                "m51_triggered", "l4_vetoed", "l4_reason", "chan_dynamic_mode",
            ]:
                stock_dict[field] = getattr(s, field, None)
            data.append(stock_dict)
        else:
            data.append(str(s))

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    return filepath


def _generate_candidate_md(snapshot: PoolSnapshot, date_str: str) -> str:
    """
    生成候选池报告 Markdown

    Args:
        snapshot: 流程快照
        date_str: 日期字符串

    Returns:
        Markdown 文本
    """
    lines = []
    lines.append(f"# 候选池报告 {date_str}\n")

    # T1: 最终通过
    lines.append("## ✅ T1: 最终通过\n")
    if snapshot.final:
        lines.append("| # | 代码 | 名称 | 评分 | M39 | 缠论 | 板块 |")
        lines.append("|---|------|------|------|-----|------|------|")
        for i, s in enumerate(snapshot.final, 1):
            lines.append(
                f"| {i} | {s.code} | {s.name} | {s.score_total:.1f} "
                f"| {s.m39_level} | {s.chan_dynamic_mode or '-'} | {s.sector} |"
            )
    else:
        lines.append("*无通过标的*\n")

    # T2: 否决
    lines.append("\n## ❌ T2: 否决\n")
    if snapshot.vetoed:
        lines.append("| # | 代码 | 名称 | 评分 | 否决原因 |")
        lines.append("|---|------|------|------|---------|")
        for i, s in enumerate(snapshot.vetoed, 1):
            lines.append(
                f"| {i} | {s.code} | {s.name} | {s.score_total:.1f} | {s.l4_reason} |"
            )
    else:
        lines.append("*无否决标的*\n")

    # T3: L2排除
    lines.append("\n## 📋 T3: L2排除记录\n")
    if snapshot.pool_t3:
        lines.append("| # | 代码 | 名称 | 排除原因 |")
        lines.append("|---|------|------|---------|")
        for i, s in enumerate(snapshot.pool_t3, 1):
            lines.append(f"| {i} | {s.code} | {s.name} | {s.l4_reason} |")
    else:
        lines.append("*无排除记录*\n")

    lines.append(f"\n---\n*生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}*")
    return "\n".join(lines)


def _generate_tomorrow_plan_md(plans: List[OperationPlan], date_str: str) -> str:
    """
    生成次日操作计划 Markdown

    Args:
        plans: 操作计划列表
        date_str: 日期字符串

    Returns:
        Markdown 文本
    """
    lines = []
    lines.append(f"# 次日操作计划 {date_str}\n")

    if not plans:
        lines.append("*当日无操作计划*\n")
        return "\n".join(lines)

    for i, p in enumerate(plans, 1):
        lines.append(f"## {i}. {p.name} ({p.code})\n")
        lines.append(f"- **评分**: {p.score_total:.1f}")
        lines.append(f"- **缠论模式**: {p.chan_mode or '无'}")
        lines.append(f"- **建仓区间**: {p.entry_low} ~ {p.entry_high}")
        lines.append(f"- **止损**: {p.stop_loss} ({-p.stop_loss_pct:.1f}%)")
        lines.append(f"- **止盈**: TP1={p.tp1}(50%) → TP2={p.tp2}(30%) → TP3={p.tp3}(20%)")
        lines.append(f"- **仓位**: {p.max_position*100:.1f}%")
        lines.append(f"- **持股**: {p.hold_days}天")
        lines.append(f"- **仓位明细**: {p.position_detail}\n")

    lines.append(f"---\n*生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}*")
    return "\n".join(lines)
