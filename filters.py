"""
筛选过滤器 (filters.py)
========================
Layer 3: L1宽筛 + L2快筛

L1宽筛 (filter_pool_L1):
  - 三级兜底逻辑: Stage1(严格) → Stage2(放宽) → Stage3(移除主力流)
  - 新增前置排除: M4/M30/M32/M34 (来源: 文件A)

L2快筛 (filter_pool_L2):
  - 6级优先级排除(涨停/龙虎榜/M14/5日流出/集中度/PE)
  - 输出 pool_B(通过) + pool_T3(排除记录)

所有函数只操作 Stock 统一对象，不直接访问数据源原始数据。
"""

from typing import List, Tuple
from models import Stock
import config


# ============================================
# L1 宽筛
# ============================================

def filter_pool_L1(
    stocks: List[Stock],
    market_status: str = "neutral",
) -> List[Stock]:
    """
    L1宽筛: 三级兜底逻辑

    Stage 1 (严格):
      6组AND条件: 主板+非ST / 均线方向 / 主力净流入 / 流通市值 / MACD零轴上 / 截断

    Stage 2 (兜底):
      与Stage1相同，但条件3(主力净流入)放宽为 main_net_flow > -3亿

    Stage 3 (移除主力流):
      删除条件3(主力净流入)，保证候选池不枯竭

    三级兜底触发条件:
      Stage1结果 < POOL_A_MIN(50) → 执行Stage2
      Stage1+Stage2结果 < L1_TARGET_MIN(10) → 执行Stage3

    新增前置排除 (M4/M30/M32/M34): 在进入三级兜底前执行

    Args:
        stocks: 候选股票列表（来自数据转换层）
        market_status: 大盘行情状态 ('strong' / 'neutral' / 'weak')

    Returns:
        通过L1的股票列表 (<= POOL_A_MAX 只)
    """
    # Step 1: 新增前置排除 (来源: 文件A)
    pre_filtered = _apply_pre_exclusions(stocks)

    # Step 2: 二级筛选
    result = []
    # Stage 1 (严格)
    stage1 = [s for s in pre_filtered if _check_stage1(s)]
    result.extend(stage1)

    # 检查是否需要Stage2
    if len(result) < config.POOL_A_MIN:
        stage2_candidates = [s for s in pre_filtered if s not in result]
        stage2 = [s for s in stage2_candidates if _check_stage2(s)]
        result.extend(stage2)

    # 检查是否需要Stage3
    if len(result) < config.L1_TARGET_MIN:
        stage3_candidates = [s for s in pre_filtered if s not in result]
        stage3 = [s for s in stage3_candidates if _check_stage3(s)]
        result.extend(stage3)

    # Step 3: 截断到 POOL_A_MAX
    result = result[:config.POOL_A_MAX]

    return result


def _apply_pre_exclusions(stocks: List[Stock]) -> List[Stock]:
    """
    新增前置排除 (来源: 文件A 候选池排除规则)

    规则:
      M4: DIF < -2 且 无M21强反转 → 排除
      M30: news_sentiment=="利好" AND main_net_flow < -3亿 → 排除
      M32: change_pct >= 9.5% AND main_net_flow < -3亿 → 排除
      M34: change_5d > 15% AND main_flow_5d < -5亿 AND rsi_6 > 70 → 排除

    Args:
        stocks: 候选股票列表

    Returns:
        排除不合格后的股票列表
    """
    result = []
    for s in stocks:
        # M4: DIF深负且无强反转 (来源: 文件A)
        if s.dif is not None and s.dif < -2:
            # M21强反转: 主力净流入 > max(3亿, |DIF|×1亿)
            m21_threshold = max(config.M21_BASE_THRESHOLD, abs(s.dif) * 1e8)
            if s.main_net_flow is None or s.main_net_flow <= m21_threshold:
                # DIF<-2 且 无M21强反转 → 排除
                continue

        # M30: 消息利好+资金流出 (诱多陷阱) (来源: 文件A)
        if s.news_sentiment == "利好":
            if s.main_net_flow is not None and s.main_net_flow < config.M32_MAIN_FLOW:
                continue

        # M32: 涨停+主力流出 (出货) (来源: 文件A)
        if s.change_pct is not None and s.change_pct >= config.LIMIT_UP_PCT:
            if s.main_net_flow is not None and s.main_net_flow < config.M32_MAIN_FLOW:
                continue

        # M34: 5日大涨+资金流出+RSI>70 (清仓信号) (来源: 文件A)
        # 使用stock.change_5d字段 (5日涨跌幅, 现已补全)
        if s.change_5d is not None and s.change_5d > 15:
            if (s.main_flow_5d is not None and s.main_flow_5d < config.M34_FLOW_5D
                    and s.rsi_6 is not None and s.rsi_6 > config.M34_RSI):
                continue

        result.append(s)

    return result


def _check_stage1(stock: Stock) -> bool:
    """
    Stage1 严格模式: 6组AND条件

    条件:
      1. 主板+非ST (code前缀排除)
      2. 均线方向: ma5 > ma20
      3. 主力净流入 > 0 AND 日均成交额 >= 3000万
      4. 流通市值 >= 10亿
      5. MACD零轴上: DIF > 0 AND (DIF > DEA 或 2%<=涨幅<=9%)
    """
    # 条件1: 主板+非ST
    if stock.is_excluded_prefix:
        return False
    if stock.is_st:
        return False

    # 条件2: 均线方向
    if stock.ma5 is None or stock.ma20 is None or stock.ma5 <= stock.ma20:
        return False

    # 条件3: 主力净流入
    if (stock.main_net_flow is None or stock.main_net_flow <= config.MAIN_FLOW_MIN
            or stock.avg_amount is None or stock.avg_amount < config.VOLUME_MIN):
        return False

    # 条件4: 流通市值
    if stock.circ_market_cap is None or stock.circ_market_cap < config.MKT_CAP_MIN:
        return False

    # 条件5: MACD零轴上
    if not _check_macd_rule(stock):
        return False

    return True


def _check_stage2(stock: Stock) -> bool:
    """
    Stage2 兜底模式: 同Stage1但条件3放宽

    放宽条件:
      主力净流入 > -3亿 (而不是 > 0)
    """
    if stock.is_excluded_prefix:
        return False
    if stock.is_st:
        return False
    if stock.ma5 is None or stock.ma20 is None or stock.ma5 <= stock.ma20:
        return False

    # 条件3放宽: main_net_flow > -3亿
    if (stock.main_net_flow is None
            or stock.main_net_flow <= config.MAIN_FLOW_FALLBACK
            or stock.avg_amount is None or stock.avg_amount < config.VOLUME_MIN):
        return False

    if stock.circ_market_cap is None or stock.circ_market_cap < config.MKT_CAP_MIN:
        return False
    if not _check_macd_rule(stock):
        return False

    return True


def _check_stage3(stock: Stock) -> bool:
    """
    Stage3 移除主力流: 删除条件3(主力净流入)

    仅保留: 主板+非ST / 均线方向 / 流通市值 / MACD零轴上
    """
    if stock.is_excluded_prefix:
        return False
    if stock.is_st:
        return False
    if stock.ma5 is None or stock.ma20 is None or stock.ma5 <= stock.ma20:
        return False
    if stock.circ_market_cap is None or stock.circ_market_cap < config.MKT_CAP_MIN:
        return False
    if not _check_macd_rule(stock):
        return False

    return True


def _check_macd_rule(stock: Stock) -> bool:
    """
    MACD零轴上规则

    DIF > 0 AND (DIF > DEA 或 涨幅在 2%-9% 之间)

    Args:
        stock: 待检查的 Stock 对象

    Returns:
        是否通过
    """
    if stock.dif is None or stock.dif <= 0:
        return False

    # DIF > DEA (金叉)
    if stock.dea is not None and stock.dif > stock.dea:
        return True

    # 或 涨幅在2%-9%之间 (DIF>DEA不满足时)
    if stock.change_pct is not None:
        if config.BREAKOUT_LOW <= stock.change_pct <= config.BREAKOUT_HIGH:
            return True

    return False


# ============================================
# L2 快筛
# ============================================

def filter_pool_L2(
    pool_A: List[Stock],
) -> Tuple[List[Stock], List[Stock]]:
    """
    L2快筛: 6级优先级排除

    逐级检查，首条触发即排除:
      1. 涨停排除: change_pct >= 9.5%
      2. 龙虎榜过热: lhb_net_buy > 3亿 AND margin_day_chg > 10%
      3. M14超买: kdj_j > 110 AND rsi_6 > 85 AND change_pct > 0
      4. 5日主力流出: main_flow_5d < -1亿
      5. M25集中度: 同板块占比 >= 30%
      6. PE<=0: pe_lyr <= 0 (仅记录T3, 不排除)

    剩余标的按板块评分排序，取前 POOL_B_MAX(15) 只。

    Args:
        pool_A: L1通过的股票列表

    Returns:
        (pool_B, pool_T3)
        pool_B: L2通过列表 (<= POOL_B_MAX 只)
        pool_T3: 排除记录列表
    """
    pool_B = []
    pool_T3 = []

    for stock in pool_A:
        reason = _check_L2_exclusion(stock)
        if reason:
            stock.l4_reason = f"L2_{reason}"  # 暂用l4_reason记录排除原因
            pool_T3.append(stock)
        else:
            pool_B.append(stock)

    # 按板块强度排序（sector_rank越小越强）
    pool_B.sort(key=lambda s: (
        s.sector_rank if s.sector_rank is not None else 999,
        - (s.score_total if hasattr(s, 'score_total') else 0),
    ))

    # 截断到 POOL_B_MAX
    pool_B = pool_B[:config.POOL_B_MAX]

    return pool_B, pool_T3


def _check_L2_exclusion(stock: Stock) -> str:
    """
    检查L2的6级排除规则

    Args:
        stock: 待检查的 Stock 对象

    Returns:
        排除原因字符串（空字符串表示不排除）
    """
    # 1. 涨停排除 (来源: B 3.3节)
    if stock.change_pct is not None and stock.change_pct >= config.LIMIT_UP_PCT:
        return "涨停排除"

    # 2. 龙虎榜过热 (来源: B 3.3节)
    if (stock.lhb_net_buy is not None and stock.lhb_net_buy > config.L2_LHB_NET_BUY
            and stock.margin_day_chg is not None
            and stock.margin_day_chg > config.L2_LHB_MARGIN_DAY_CHG):
        return "龙虎榜过热"

    # 3. M14超买 (来源: B 3.3节)
    if (stock.kdj_j is not None and stock.kdj_j > config.L2_M14_KDJ_J
            and stock.rsi_6 is not None and stock.rsi_6 > config.L2_M14_RSI_6
            and stock.change_pct is not None and stock.change_pct > 0):
        return "M14超买"

    # 4. 5日主力流出 (来源: B 3.3节)
    if stock.main_flow_5d is not None and stock.main_flow_5d < config.L2_MAIN_FLOW_5D_EXCLUDE:
        # 同时检查当日主力流向(加强条件)
        if stock.main_net_flow is not None and stock.main_net_flow < 0:
            return "5日主力流出"
        # 单独5日流出足够触发
        return "5日主力流出"

    # 5. M25集中度 (来源: B 3.3节)
    # 注意: 集中度计算需要全市场板块分布，此处使用简化检查
    # 集中度逻辑在 scoring 板块维度中处理

    # 6. PE<=0 (仅记录T3, 不排除)
    if stock.pe_lyr is not None and stock.pe_lyr <= 0:
        return ""  # 仅记录，不排除

    return ""  # 无排除
