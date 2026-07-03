"""
预筛选过滤器 (prefilter.py)
============================
Layer 2.5: Pool 0 → Pool 1 可配置预筛选。

Pool 0 (全量候选池):
  无差别获取所有股票 + 基础字段, 不应用任何过滤逻辑。

Pool 1 (预筛选池):
  按 config.POOL_1_RULES 中的可配置条件过滤 Pool 0,
  输出经过轻量预筛选的候选池, 供 L1 宽筛使用。

与 L1 关系的定位:
  Pool 1 做轻量、廉价的预筛（排除明显不合格标的）
  L1 做重量级、多维度的综合筛选（均线/MACD/资金流/市值）
"""

from typing import List
from models import Stock
import config


def filter_pool_1(stocks: List[Stock]) -> List[Stock]:
    """
    Pool 0 → Pool 1 预筛选

    根据 config.POOL_1_RULES 中的可配置条件过滤:
      - 排除ST (exclude_st)
      - 排除前缀 (exclude_prefixes)
      - 价格区间 (price_min/price_max)
      - 流通市值下限 (circ_market_cap_min)
      - PE区间 (pe_ttm_min/pe_ttm_max)
      - 最小成交额 (volume_min)
      - 最小换手率 (turnover_min)
      - 板块白名单 (sector_whitelist)

    Args:
        stocks: Pool 0 全量股票列表

    Returns:
        Pool 1 预筛选通过股票列表, 按 POOL_1_MAX 截断
    """
    if not stocks:
        return []

    rules = config.POOL_1_RULES
    result = []

    for stock in stocks:
        if not _check_exclusions(stock, rules):
            continue
        if not _check_numeric_rules(stock, rules):
            continue
        result.append(stock)

    # 截断
    max_size = getattr(config, "POOL_1_MAX", 200)
    if len(result) > max_size:
        result = result[:max_size]

    return result


def _get_numeric_code(code: str) -> str:
    """sz000977 → 000977, sh600519 → 600519"""
    # 去掉前2位字母前缀, 保留数字部分
    if len(code) > 2 and code[:2].isalpha():
        return code[2:]
    if len(code) > 1 and code[0].isalpha():
        return code[1:]
    return code


def _check_exclusions(stock: Stock, rules: dict) -> bool:
    """检查排除类规则"""
    # 排除ST
    if rules.get("exclude_st", True) and stock.is_st:
        return False

    # 排除前缀 (科创/创业板) — 检查数字部分
    prefixes = rules.get("exclude_prefixes", ())
    if prefixes:
        num_code = _get_numeric_code(stock.code)
        if any(num_code.startswith(p) for p in prefixes):
            return False

    # 板块白名单
    whitelist = rules.get("sector_whitelist", [])
    if whitelist and stock.sector not in whitelist:
        return False

    return True


def _check_numeric_rules(stock: Stock, rules: dict) -> bool:
    """检查数值类规则 (遇到None字段跳过该条件)"""
    # 价格区间
    price_min = rules.get("price_min")
    price_max = rules.get("price_max")
    if stock.price is not None:
        if price_min is not None and stock.price < price_min:
            return False
        if price_max is not None and stock.price > price_max:
            return False

    # 流通市值下限
    cap_min = rules.get("circ_market_cap_min")
    if cap_min is not None and stock.circ_market_cap is not None:
        if stock.circ_market_cap < cap_min:
            return False

    # PE区间
    pe_min = rules.get("pe_ttm_min")
    pe_max = rules.get("pe_ttm_max")
    if stock.pe_lyr is not None:
        if pe_min is not None and stock.pe_lyr < pe_min:
            return False
        if pe_max is not None and stock.pe_lyr > pe_max:
            return False

    # 最小成交额
    vol_min = rules.get("volume_min")
    if vol_min is not None and stock.avg_amount is not None:
        if stock.avg_amount < vol_min:
            return False

    # 最小换手率
    turn_min = rules.get("turnover_min")
    if turn_min is not None and stock.turnover is not None:
        if stock.turnover < turn_min:
            return False

    return True
