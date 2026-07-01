"""
L3 9维评分模块 (scoring.py)
=============================
Layer 3: 对 L2 通过的股票进行9维加权评分。

评分维度 (权重):
  1. 板块强度 15%  |  2. MACD 20%  |  3. KDJ 13%
  4. RSI 4%        |  5. 资金流M39 22% |  6. 5日趋势 2%
  7. 次日风险 6%   |  8. 集中度 4%   |  9. 缠论结构 14%

修正机制:
  - M50: DIF in [-1,+1] → score×0.8
  - M51: 板块日跌幅<-5% → 板块分归零
  - M22: 金叉3日涨幅<1% → MACD扣5分 (来源: 文件A)
  - M12b: 60日涨跌幅获利盘惩罚 (来源: v3.0)

所有函数只操作 Stock 统一对象。
"""

from typing import Dict, List, Optional
from models import Stock, MARKET_STRONG, MARKET_NEUTRAL, MARKET_WEAK
import config


def score_pool_L3(
    pool_B: List[Stock],
    market_status: str = MARKET_NEUTRAL,
    klines_dict: Optional[Dict[str, list]] = None,
) -> List[Stock]:
    """
    L3 9维评分主入口

    流程:
      1. 对 pool_B 每只股票执行9维评分
      2. 计算M39资金分级
      3. 执行M50/M51/M22修正
      4. 按总分降序排列，取前 POOL_C_MAX 只

    Args:
        pool_B: L2通过的股票列表 (<=15只)
        market_status: 大盘行情状态
        klines_dict: K线字典 {code: [{date, open, high, low, close, volume}, ...]}
                     用于缠论评分

    Returns:
        评分后的 pool_C (<=5只, 按 score_total 降序)
    """
    for stock in pool_B:
        # 1. 各维度评分
        dim_scores = {}
        dim_scores["sector"] = _score_sector(stock)
        dim_scores["macd"] = _score_macd(stock)
        dim_scores["kdj"] = _score_kdj(stock, market_status)
        dim_scores["rsi"] = _score_rsi(stock)
        dim_scores["fund"] = _score_fund(stock)
        dim_scores["trend"] = _score_trend(stock)
        dim_scores["risk"] = _score_risk(stock)
        dim_scores["conc"] = _score_concentration(stock)

        # 2. 缠论评分 (需要K线数据)
        chan_score = 0
        if klines_dict and stock.code in klines_dict:
            klines = klines_dict[stock.code]
            chan_score = _score_chan(klines, stock)
        dim_scores["chan"] = chan_score

        # 3. M39资金分级
        m39_level, fund_base, fund_adj = _calc_m39(stock)
        stock.m39_level = m39_level
        stock.score_fund_base = fund_base
        stock.score_fund_adj = fund_adj

        # 4. 计算加权总分
        score_8d = _calc_weighted_score(dim_scores, exclude_chan=True)
        score_total = _calc_weighted_score(dim_scores, exclude_chan=False)

        # 5. 修正机制
        score_total, m50_triggered = _apply_m50(score_8d, stock)
        score_total, _ = _apply_m51(score_total, dim_scores, stock)
        score_total = _apply_m22(score_total, stock)

        # 7. M12b: 60日涨跌幅获利盘惩罚
        score_total = _apply_m12b(score_total, stock)

        # 6. 写入 Stock
        stock.score_8d = round(score_8d, 2)
        stock.score_total = round(max(0, score_total), 2)
        stock.dim_detail = dim_scores

    # 按总分降序排列
    pool_B.sort(key=lambda s: s.score_total, reverse=True)

    # 截断到 POOL_C_MAX
    pool_C = pool_B[:config.POOL_C_MAX]

    return pool_C


# ============================================
# 各维度评分函数
# ============================================

def _score_sector(stock: Stock) -> int:
    """
    板块强度评分 (满分18 → 权重15%)

    规则 (来源: B 6.2节):
      TOP3 → 18
      5日涨>2% → 18
      TOP10 → 12
      其他 → 5
    """
    if stock.sector_rank is None:
        return 5  # 默认低分

    if stock.sector_rank <= 3:
        return 18
    if stock.sector_zaf is not None and stock.sector_zaf > 2:
        return 18
    if stock.sector_rank <= 10:
        return 12
    return 5


def _score_macd(stock: Stock) -> int:
    """
    MACD评分 (满分22 → 权重20%)

    基础规则 (来源: B 6.2节):
      零轴上金叉有传导 → 22
      无传导 → 17
      死叉+反转 → 15
      死叉 → 7
      零轴下浅 → 7
      零轴下深 → 3

    M44 ADX增强 (v3.0):
      若adx可用且>= ADX_STRONG_TREND, 基础分+3 (趋势明确)
      若adx可用且< ADX_NO_TREND, 基础分-2 (趋势不明)
    """
    if stock.dif is None or stock.dea is None:
        return 7  # 默认低分

    # 基础MACD评分
    if stock.dif > 0:
        if stock.dif > stock.dea:
            if stock.macd_hist is not None and stock.macd_hist > 0:
                base = 22  # 零轴上金叉有传导
            else:
                base = 17  # 零轴上金叉无传导
        else:
            base = 15  # 死叉+反转
    else:
        if stock.dif > -1:
            base = 7  # 零轴下浅
        else:
            base = 3  # 零轴下深

    # M44 ADX增强
    if stock.adx is not None and stock.di_plus is not None and stock.di_minus is not None:
        if stock.adx >= config.ADX_STRONG_TREND:
            # 强趋势: 加分
            if stock.di_plus > stock.di_minus:
                base += 3  # 强上涨趋势
            else:
                base -= 1  # 强下跌趋势
        elif stock.adx < config.ADX_NO_TREND:
            # 无趋势: 减分
            base = max(0, base - 2)

    return max(0, min(25, base))  # 限制在[0,25]区间


def _score_kdj(stock: Stock, market_status: str) -> int:
    """
    KDJ评分 (满分15 → 权重13%)

    5级分层 (来源: B 6.3节 + A M20涨停特例):
      j <= trigger           → 15 (安全满分)
      trigger < j <= +5      → 10/7
      +5 < j <= +10          → 7/3/0
      j > +10, 涨停+DIF>0   → 15 (M20涨停特例, 来源: 文件A)
      j > +10, DIF>0 & 流入 → -5
      j > +10, else          → -10
    """
    if stock.kdj_j is None:
        return 7  # 默认中分

    trigger = config.get_kdj_trigger(market_status)

    # J <= 触发线 → 满分
    if stock.kdj_j <= trigger:
        return 15

    # J > 触发线
    diff = stock.kdj_j - trigger

    if diff <= 5:
        # 根据资金流区分
        if stock.dif is not None and stock.dif > 0 and stock.main_net_flow is not None and stock.main_net_flow > 0:
            return 10
        return 7

    if diff <= 10:
        if stock.dif is not None and stock.dif > 0 and stock.main_net_flow is not None and stock.main_net_flow > 0:
            return 7
        elif stock.main_net_flow is not None and stock.main_net_flow > 0:
            return 3
        return 0

    # J > trigger + 10
    # M20涨停特例 (来源: 文件A)
    if stock.change_pct is not None and stock.change_pct >= config.LIMIT_UP_PCT and stock.dif is not None and stock.dif > 0:
        return 15  # 涨停特例不扣分

    if stock.dif is not None and stock.dif > 0 and stock.main_net_flow is not None and stock.main_net_flow > 0:
        return -5  # 强制减仓
    return -10  # 强制清仓


def _score_rsi(stock: Stock) -> int:
    """
    RSI评分 (满分5 → 权重4%)

    规则 (来源: B 6.2节):
      50 <= RSI6 <= 65 → 5
      65 < RSI <= 75   → 3
      其他              → 1
    """
    if stock.rsi_6 is None:
        return 1

    if 50 <= stock.rsi_6 <= 65:
        return 5
    if 65 < stock.rsi_6 <= 75:
        return 3
    return 1


def _score_fund(stock: Stock) -> int:
    """
    资金流评分 (满分25 → 权重22%)

    规则 (来源: B 6.2节):
      5日>5亿 → 25
      1-5亿   → 20
      0-1亿   → 12
      -3~0亿  → 6
      -5~-3亿 → 3
      <-5亿   → 0
    """
    if stock.main_flow_5d is None:
        return 6  # 默认低分

    flow_5d = stock.main_flow_5d

    if flow_5d > 5e8:
        return 25
    if flow_5d > 1e8:
        return 20
    if flow_5d > 0:
        return 12
    if flow_5d > -3e8:
        return 6
    if flow_5d > -5e8:
        return 3
    return 0


def _score_trend(stock: Stock) -> int:
    """
    5日趋势评分 (满分3 → 权重2%)

    规则 (来源: B 6.2节):
      main_flow_5d > 0 → 3
      else             → 0
    """
    if stock.main_flow_5d is not None and stock.main_flow_5d > 0:
        return 3
    return 0


def _score_risk(stock: Stock) -> int:
    """
    次日风险评分 (满分7 → 权重6%)

    规则 (来源: B 6.2节):
      涨幅<3%   → 7
      3-5%      → 5
      5-10%     → 2
      >10%      → 0
    """
    if stock.change_pct is None:
        return 5  # 默认中分

    pct = abs(stock.change_pct)

    if pct < 3:
        return 7
    if pct < 5:
        return 5
    if pct < 10:
        return 2
    return 0


def _score_concentration(stock: Stock) -> int:
    """
    集中度评分 (满分5 → 权重4%)

    规则 (来源: B 6.2节):
      同板块<30%   → 5
      30-40%       → 2
      >40%         → 0

    注: 集中度计算需要全市场板块分布数据，此处使用简化逻辑
    """
    # 简化为: 有板块信息得5分（完整集中度需全市场数据）
    if stock.sector:
        return 5
    return 2


def _score_chan(klines: list, stock: Stock) -> int:
    """
    缠论评分 (满分14 → 权重14%)

    4子维度 (来源: B 6.5节):
      趋势类型(4分): 上涨趋势→4 / 盘整→2 / 下跌→0
      买卖点(5分): 一买→5 / 三买→4 / 有底背驰→3 / 有买点无背驰→2 / 无→0
      中枢位置(3分): 收ZG+确认→3 / 收ZG未确认→2 / ZD~ZG→1 / ZD下→0
      顶背驰惩罚(-5分): 最近20日有顶背驰→-5

    简化实现: 使用基本技术指标近似
    完整实现需要依赖 chan_theory.py 引擎

    Args:
        klines: K线数据列表
        stock: Stock对象（用于写入 chan_dynamic_mode）

    Returns:
        缠论评分
    """
    # 使用简化KDJ趋势判断近似
    # 完整缠论引擎可集成在此处
    if stock.kdj_j is not None and stock.ma5 is not None and stock.ma20 is not None:
        # 上涨趋势近似: ma5 > ma20 且 J值上升
        if stock.ma5 > stock.ma20 and stock.kdj_j > 50:
            trend_score = 4
            buy_point_score = 3  # 近似: 有底背驰无精确买点
        elif stock.ma5 > stock.ma20:
            trend_score = 2
            buy_point_score = 2
        else:
            trend_score = 0
            buy_point_score = 0
    else:
        trend_score = 0
        buy_point_score = 0

    # 中枢位置评分 (简化)
    zs_score = 1

    # 顶背驰检查 (简化: J值高位回落)
    penalty = 0
    if stock.kdj_j is not None and stock.kdj_j > 110:
        penalty = config.CHAN_SCORE_PENALTY

    total = max(0, trend_score + buy_point_score + zs_score + penalty)

    # 写入缠论动态模式 (简化)
    if stock.kdj_j is not None and stock.kdj_j < 30:
        stock.chan_dynamic_mode = "bullish"  # 超卖区域近似底背驰
    elif stock.kdj_j is not None and stock.kdj_j > 110:
        stock.chan_dynamic_mode = "top_divergence"  # 超买区域近似顶背驰
    else:
        stock.chan_dynamic_mode = ""

    return total


# ============================================
# M39资金分级
# ============================================

def _calc_m39(stock: Stock) -> tuple:
    """
    M39六级资金分级 (来源: B 6.4节)

    Returns:
        (m39_level, fund_base_score, fund_adj_score)
    """
    inout = stock.main_net_flow or 0
    jumbo = stock.jumbo_net_flow or 0
    lhb = stock.lhb_net_buy or 0
    flow_5d = stock.main_flow_5d or 0

    # 六级判定
    if inout > 0 and jumbo > 0 and lhb > 0:
        level = "A+"
    elif inout > 0 and jumbo > 0 and lhb < -3e8:
        level = "B-"
    elif inout > 0 and jumbo > 0:
        level = "A"
    elif jumbo > 0 or inout > 0:
        level = "B"
    elif flow_5d > 0:
        level = "C"
    else:
        level = "D"

    # 基础评分(5日资金流向)
    base = _score_fund(stock)

    # 修正后评分
    multiplier = config.M39_MULTIPLIER.get(level, 1.0)
    adjusted = base * multiplier

    return level, base, round(adjusted, 2)


# ============================================
# 加权计算与修正
# ============================================

def _calc_weighted_score(dim_scores: dict, exclude_chan: bool = False) -> float:
    """
    计算加权总分

    Args:
        dim_scores: 各维度得分字典
        exclude_chan: 是否排除缠论维度（用于计算 score_8d）

    Returns:
        加权总分
    """
    weights = {
        "sector": config.WEIGHT_SECTOR,
        "macd": config.WEIGHT_MACD,
        "kdj": config.WEIGHT_KDJ,
        "rsi": config.WEIGHT_RSI,
        "fund": config.WEIGHT_FUND,
        "trend": config.WEIGHT_TREND,
        "risk": config.WEIGHT_RISK,
        "conc": config.WEIGHT_CONC,
        "chan": config.WEIGHT_CHAN if not exclude_chan else 0,
    }

    max_scores = {
        "sector": config.MAX_SCORE_SECTOR,
        "macd": config.MAX_SCORE_MACD,
        "kdj": config.MAX_SCORE_KDJ,
        "rsi": config.MAX_SCORE_RSI,
        "fund": config.MAX_SCORE_FUND,
        "trend": config.MAX_SCORE_TREND,
        "risk": config.MAX_SCORE_RISK,
        "conc": config.MAX_SCORE_CONC,
        "chan": config.MAX_SCORE_CHAN if not exclude_chan else 1,
    }

    total = 0.0
    for dim, score in dim_scores.items():
        if dim in weights and dim in max_scores:
            max_score = max_scores[dim]
            if max_score > 0:
                # 将评分归一化到 [0, 1] 再乘以权重
                normalized = max(0, score) / max_score
                total += normalized * weights[dim] * 100

    return total


def _apply_m50(score_total: float, stock: Stock) -> tuple:
    """
    M50修正 (来源: B 6.6节)

    DIF in [-1, +1] → score × 0.8

    Args:
        score_total: 当前总分
        stock: Stock对象

    Returns:
        (修正后分数, 是否触发)
    """
    if stock.dif is None:
        return score_total, False

    if config.M50_THRESHOLD_LOW <= stock.dif <= config.M50_THRESHOLD_HIGH:
        stock.m50_triggered = True
        return score_total * config.M50_MULTIPLIER, True

    return score_total, False


def _apply_m51(score_total: float, dim_scores: dict, stock: Stock) -> tuple:
    """
    M51修正 (来源: B 6.6节)

    板块日跌幅 < -5% → 板块分归零

    Args:
        score_total: 当前总分
        dim_scores: 各维度得分
        stock: Stock对象

    Returns:
        (修正后分数, 是否触发)
    """
    if stock.sector_daily_chg is None or stock.sector_daily_chg >= config.M51_SECTOR_DROP:
        return score_total, False

    # 板块分归零: 从总分中减去板块分的贡献
    sector_dim_score = dim_scores.get("sector", 0)
    sector_contribution = max(0, sector_dim_score) / config.MAX_SCORE_SECTOR * config.WEIGHT_SECTOR * 100

    stock.m51_triggered = True
    return score_total - sector_contribution, True


def _apply_m22(score_total: float, stock: Stock) -> float:
    """
    M22假金叉修正 (来源: 文件A 新增)

    金叉后3日涨幅 < 1% → MACD扣5分

    使用stock.change_5d近似代替金叉后3日累计涨幅。
    change_5d(5日涨跌幅)已补全到Stock模型中。
    Args:
        score_total: 当前总分
        stock: Stock对象

    Returns:
        修正后分数
    """
    # 检查是否金叉: DIF > DEA
    if stock.dif is None or stock.dea is None or stock.dif <= stock.dea:
        return score_total

    # 检查5日涨幅 (近似代替3日累计)
    if stock.change_5d is not None and stock.change_5d < config.M22_MIN_CHANGE_3D:
        # MACD扣5分: 从总分中减去对应的贡献
        macd_penalty = config.M22_PENALTY / config.MAX_SCORE_MACD * config.WEIGHT_MACD * 100
        return score_total - macd_penalty

    return score_total


def _apply_m12b(score_total: float, stock: Stock) -> float:
    """
    M12b: 60日涨跌幅获利盘惩罚 (来源: v3.0)

    规则:
      chg_60d > 100% → 扣KDJ满分的80% (极高获利盘, 强卖压)
      chg_60d > 80%  → 扣KDJ满分的33% (高获利盘, 卖压较大)

    Args:
        score_total: 当前总分
        stock: Stock对象

    Returns:
        修正后分数
    """
    if stock.chg_60d is None:
        return score_total

    from technical_indicators import calc_m12b_chg60
    penalty, label = calc_m12b_chg60(
        stock.chg_60d / 100.0,  # 从%转为小数
        high_profit_threshold=config.CHG60_HIGH_PROFIT,
        extreme_profit_threshold=config.CHG60_EXTREME_PROFIT,
        score_base=config.MAX_SCORE_KDJ,
    )
    if penalty > 0:
        kdj_penalty = penalty / config.MAX_SCORE_KDJ * config.WEIGHT_KDJ * 100
        return max(0, score_total - kdj_penalty)

    return score_total
