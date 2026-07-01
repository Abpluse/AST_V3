"""
L4 否决模块 (veto.py)
======================
Layer 3: 对 L3 评分通过的股票执行11条否决规则。

否决规则 (11条原版 + 4条新增):
  1. M32 涨停出货    |  2. M34 强制清仓    |  3. M30 诱多陷阱
  4. MACD死叉+M21    |  5. 均线空头        |  6. M47 资金技术矛盾
  7. M48 大宗折价    |  8. M60 顶背驰      |  9. M61 下跌趋势
  10. M22 假金叉(A)  |  11. M43 DIF穿透(A)
  12. M45 板块回吐   |  13. M46 涨停高换手 (v3.0新增)

M21保护: 主源流 > max(3亿, |DIF|×1亿) 时放行MACD死叉。
M60/M61缠论否决: 需要K线数据。
"""

from typing import List, Tuple, Optional
from models import Stock
import config


def apply_L4_vetoes(
    pool_C: List[Stock],
    klines_dict: Optional[dict] = None,
) -> Tuple[List[Stock], List[Stock]]:
    """
    L4否决主入口

    逐条检查11条规则，首条触发即标记否决。

    Args:
        pool_C: L3评分通过的股票列表
        klines_dict: K线字典 {code: [{date, open, high, low, close, volume}, ...]}

    Returns:
        (final_pool, vetoed_pool)
        final_pool: 通过L4的股票
        vetoed_pool: 被否决的股票（含否决原因）
    """
    final_pool = []
    vetoed_pool = []

    for stock in pool_C:
        reason = _check_veto_rules(stock, klines_dict)
        if reason:
            stock.l4_vetoed = True
            stock.l4_reason = reason
            vetoed_pool.append(stock)
        else:
            final_pool.append(stock)

    return final_pool, vetoed_pool


def _check_veto_rules(stock: Stock, klines_dict: Optional[dict]) -> str:
    """
    逐条检查11条否决规则，返回第一条触发的否决原因

    Args:
        stock: 待检查的股票
        klines_dict: K线字典

    Returns:
        否决原因字符串（空字符串表示通过）
    """

    # 1. M32 涨停出货 (来源: B 7.1节)
    if (stock.change_pct is not None and stock.change_pct >= 9.5
            and stock.main_net_flow is not None and stock.main_net_flow < -3e8):
        return "M32涨停出货"

    # 2. M34 强制清仓 (来源: B 7.1节)
    if (stock.change_pct is not None and stock.change_pct > 0
            and stock.main_flow_5d is not None and stock.main_flow_5d < -5e8
            and stock.rsi_6 is not None and stock.rsi_6 > 70):
        return "M34强制清仓"

    # 3. M30 诱多陷阱 (来源: B 7.1节)
    if (stock.news_sentiment == "利好"
            and stock.main_net_flow is not None and stock.main_net_flow < -3e8):
        return "M30诱多陷阱"

    # 4. MACD死叉 + M21保护检查 (来源: B 7.1节)
    if _check_macd_death_cross(stock):
        return "MACD死叉(无M21保护)"

    # 5. 均线空头 (来源: B 7.1节)
    if (stock.ma5 is not None and stock.ma10 is not None and stock.ma20 is not None
            and stock.ma5 < stock.ma10 < stock.ma20):
        return "均线空头排列"

    # 6. M47 资金技术矛盾 → 评分减半 (来源: B 7.1节)
    if stock.m39_level in ("A", "A+", "B", "B-"):
        if stock.dif is not None and stock.dif < 0:
            stock.score_total *= 0.5  # 非否决，仅减半评分
            # 继续检查其他规则

    # 7. M48 大宗折价 (来源: B 7.1节) - 数据源待接入，跳过
    pass

    # 8. M60 顶背驰否决 (来源: B 7.3节 缠论)
    if _check_m60_top_divergence(stock, klines_dict):
        return "M60顶背驰否决"

    # 9. M61 下跌趋势否决 (来源: B 7.3节 缠论)
    if _check_m61_down_trend(stock, klines_dict):
        return "M61下跌趋势否决"

    # 10. M22 假金叉否决 (来源: 文件A 新增)
    if _check_m22_false_golden_cross(stock):
        return "M22假金叉否决"

    # 11. M43 DIF穿透否决 (来源: 文件A 新增)
    if _check_m43_dif_penetration(stock, klines_dict):
        return "M43 DIF穿透否决"

    # 12. M45 板块回吐 (v3.0新增)
    if _check_m45_sector_retrace(stock):
        return "M45板块回吐"

    # 13. M46 涨停高换手 (v3.0新增)
    if _check_m46_limit_high_turnover(stock):
        return "M46涨停高换手"

    return ""  # 全部通过


def _check_macd_death_cross(stock: Stock) -> bool:
    """
    MACD死叉检查 + M21保护 (来源: B 7.1节)

    M21保护: 主力流 > max(3亿, |DIF|×1亿) 时放行
    """
    if stock.dif is None or stock.dea is None or stock.macd_hist is None:
        return False

    # DIF < DEA (死叉) AND macd_hist < 0
    if stock.dif < stock.dea and stock.macd_hist < 0:
        # M21保护检查
        if stock.main_net_flow is not None:
            # threshold = max(3亿, |DIF| × 1亿)
            m21_threshold = max(3e8, abs(stock.dif) * 1e8)
            if abs(stock.main_net_flow) <= m21_threshold:
                return True  # 否决
            else:
                return False  # M21保护放行
        return True  # 无法判断资金流，否决

    return False


def _check_m60_top_divergence(stock: Stock, klines_dict: Optional[dict]) -> bool:
    """
    M60 顶背驰否决 (来源: B 7.3节)

    条件:
      1. 最近5日有顶背驰
      2. 最后一笔方向 == "up" (上升笔末端)
      3. DIF < max(DIF[最近20日]) × 0.85
    """
    if klines_dict is None or stock.code not in klines_dict:
        return False

    # 简化实现: 使用KDJ J值判断顶背驰
    # J值从高位回落 + DIF高位 = 近似顶背驰
    if stock.kdj_j is not None and stock.dif is not None:
        # J值>110且dif>0但dif不高 = 近似顶背驰
        if stock.kdj_j > 110 and stock.dif < 2.0:
            return True

    return False


def _check_m61_down_trend(stock: Stock, klines_dict: Optional[dict]) -> bool:
    """
    M61 下跌趋势否决 (来源: B 7.3节)

    条件:
      1. trend_type == "下跌趋势"
      2. len(zhongshus) == 0 (无中枢)
      3. DIF < 0
    """
    if stock.dif is not None and stock.dif < 0:
        # 均线空头排列 + DIF<0 = 下跌趋势近似
        if (stock.ma5 is not None and stock.ma10 is not None and stock.ma20 is not None
                and stock.ma5 < stock.ma10 < stock.ma20):
            return True

    return False


def _check_m22_false_golden_cross(stock: Stock) -> bool:
    """
    M22 假金叉否决 (来源: 文件A 新增)

    条件: 金叉3日涨幅<1% + 量能萎缩

    使用change_5d(5日涨跌幅)近似代替金叉后3日累计涨幅。
    """
    if stock.dif is None or stock.dea is None:
        return False

    # 金叉: DIF > DEA
    if stock.dif > stock.dea:
        # 5日涨幅<1% (近似3日累计)
        if stock.change_5d is not None and stock.change_5d < 1.0:
            # 量能萎缩: 成交额偏低
            if stock.avg_amount is not None and stock.avg_amount < 1e8:
                return True

    return False


def _check_m43_dif_penetration(stock: Stock, klines_dict: Optional[dict]) -> bool:
    """
    M43 DIF穿透否决 (来源: 文件A 新增)

    条件:
      1. DIF当前在轴下 (dif < 0)
      2. MACD柱缩>80%: 当前柱状体幅度相比DIF幅度显著缩小
         (|macd_hist| < |dif| × 0.3, 表示柱缩至DIF幅度的30%以下)

    说明:
      完整实现需要历史DIF序列判断穿越过程。当前为简化版本，
      使用DIF<0+柱缩近似判断。若有K线数据可用，可通过K线计算
      历史MACD来精确判断柱缩。
    """
    if stock.dif is None or stock.macd_hist is None:
        return False

    # 条件1: DIF < 0 (当前在轴下，表明已穿透)
    if stock.dif >= 0:
        return False

    # 条件2: MACD柱缩>80%
    # 简化: 当前|macd_hist| < |dif| × 0.3 表示柱状体显著缩小
    # (柱缩至DIF幅度的30%以下 ≈ 相比峰值缩小>70%)
    if stock.macd_hist >= 0:
        return False

    # 计算柱缩比例: |macd_hist| / |dif|
    hist_ratio = abs(stock.macd_hist) / max(abs(stock.dif), 0.001)

    # 柱缩>80% → 剩余比例 < 20% → hist_ratio < (1 - M43_BAR_SHRINK)
    if hist_ratio < (1 - config.M43_BAR_SHRINK):
        return True

    return False


def _check_m45_sector_retrace(stock: Stock) -> bool:
    """
    M45 板块涨幅回吐检查 (v3.0新增)

    规则:
      板块5日涨幅(sector_zaf) < 今日板块涨幅绝对值 × SECTOR_RETRACE_RATIO
      → 补涨回吐风险

    Args:
        stock: Stock对象

    Returns:
        是否触发否决
    """
    if stock.sector_zaf is None or stock.sector_daily_chg is None:
        return False

    from technical_indicators import calc_m45_sector_retrace
    is_risky, _ = calc_m45_sector_retrace(
        stock.sector_zaf,
        stock.sector_daily_chg,
        retrace_ratio=config.SECTOR_RETRACE_RATIO,
    )
    return is_risky


def _check_m46_limit_high_turnover(stock: Stock) -> bool:
    """
    M46 涨停高换手检查 (v3.0新增)

    规则:
      change_pct >= LIMIT_UP_PCT AND turnover > TURNOVER_HIGH_THRESHOLD
      → 涨停放巨量, 短期见顶信号

    Args:
        stock: Stock对象

    Returns:
        是否触发否决
    """
    if stock.change_pct is None or stock.turnover is None:
        return False

    from technical_indicators import calc_m46_limit_high_turnover
    is_risky, _ = calc_m46_limit_high_turnover(
        stock.change_pct,
        stock.turnover,
        limit_up_pct=config.LIMIT_UP_PCT,
        turnover_high=config.TURNOVER_HIGH_THRESHOLD,
    )
    return is_risky
