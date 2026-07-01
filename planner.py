"""
操作计划生成器 (planner.py)
===========================
Layer 3: 根据L4通过的股票生成操作计划。

包含:
  - 建仓价计算  (MA5锚定)
  - 止损位计算  (ATR/支撑位/硬底线/MA20四层 + 3%-10%约束)
  - 三档止盈    (评分查表 + ATR上限)
  - 仓位计算    (查表 × 波动率折减 × 集中度折减 × 观察期折减 + 三约束)
  - 缠论修正    (bullish/bearish/top_divergence)
"""

from typing import List, Optional, Dict
from models import Stock, OperationPlan
import config


def generate_plans(
    final_pool: List[Stock],
    klines_dict: Optional[dict] = None,
) -> List[OperationPlan]:
    """
    生成操作计划列表

    Args:
        final_pool: L4通过的股票列表
        klines_dict: K线字典 {code: [K线列表]}

    Returns:
        操作计划列表 (每只股票一个)
    """
    plans = []
    # 跟踪板块分配和总分配, 用于集中度折减和约束
    sector_allocations: Dict[str, float] = {}
    total_allocated = 0.0

    for stock in final_pool:
        plan = _generate_single_plan(stock, klines_dict,
                                     sector_allocations, total_allocated)
        plans.append(plan)

        # 更新分配跟踪
        sector = stock.sector or "unknown"
        sector_allocations[sector] = (sector_allocations.get(sector, 0)
                                      + plan.max_position)
        total_allocated += plan.max_position

    return plans


def _generate_single_plan(
    stock: Stock,
    klines_dict: Optional[dict],
    sector_allocations: Optional[Dict[str, float]] = None,
    total_allocated: float = 0.0,
) -> OperationPlan:
    """
    生成单个股票的操作计划

    Args:
        stock: 已通过L4的Stock对象
        klines_dict: K线字典

    Returns:
        OperationPlan 对象
    """
    plan = OperationPlan(
        code=stock.code,
        name=stock.name,
        score_total=stock.score_total,
        chan_mode=stock.chan_dynamic_mode,
    )

    # 1. 建仓价 (来源: B 8.2节)
    anchor = _calc_anchor_price(stock)
    plan.anchor_price = round(anchor, 2)
    plan.entry_low = round(anchor * 0.99, 2)
    plan.entry_high = round(anchor * 1.01, 2)

    # 2. 止损位 (融合 A+B)
    klines = (klines_dict or {}).get(stock.code, [])
    stop_loss, stop_loss_pct = _calc_stop_loss(stock, plan.entry_high, klines)
    plan.stop_loss = round(stop_loss, 2)
    plan.stop_loss_pct = round(stop_loss_pct, 2)

    # 3. 三档止盈 (来源: B 8.3节)
    tp1, tp2, tp3 = _calc_take_profit(stock, plan.entry_high)
    plan.tp1 = round(tp1, 2)
    plan.tp2 = round(tp2, 2)
    plan.tp3 = round(tp3, 2)

    # 4. 仓位计算 (融合 A+B)
    position, position_detail = _calc_position(stock, plan,
                                                sector_allocations,
                                                total_allocated)
    plan.max_position = round(position, 4)
    plan.position_detail = position_detail

    # 5. 持股天数 (来源: B 8.6节)
    plan.hold_days = config.get_hold_days_by_score(stock.score_total)

    return plan


def _calc_anchor_price(stock: Stock) -> float:
    """
    计算建仓锚定价 (来源: B 8.2节)

    规则:
      if price <= ma5 × 1.03: anchor = price
      else: anchor = ma5

    Args:
        stock: Stock对象

    Returns:
        锚定价
    """
    if stock.price is None or stock.ma5 is None:
        return stock.price or 0

    if stock.price <= stock.ma5 * 1.03:
        return stock.price
    return stock.ma5


def _calc_stop_loss(
    stock: Stock,
    entry_high: float,
    klines: list,
) -> tuple:
    """
    计算止损位 (融合 A+B)

    四层取max (最保守):
      方法1: ATR止损  → entry_high - atr_14 × ATR_STOP_MULT (来源: A+B)
      方法2: 支撑位   → min(近20日Low) × (1 - SUPPORT_BUFFER) (来源: A)
      方法3: 硬底线   → entry_high × HARD_FLOOR (来源: B)
      方法4: MA20兜底 → ma20 × MA20_FLOOR_MULT (来源: B)

    约束: 止损幅度在 STOP_LOSS_MIN_PCT(3%) ~ STOP_LOSS_MAX_PCT(10%) 之间

    Args:
        stock: Stock对象
        entry_high: 建仓上限价
        klines: K线数据列表

    Returns:
        (stop_loss, stop_loss_pct) 止损价和幅度
    """
    methods = []

    # 方法1: ATR止损 (来源: A+B)
    if stock.atr_14 is not None:
        methods.append(entry_high - stock.atr_14 * config.ATR_STOP_MULT)

    # 方法2: 支撑位 (来源: A)
    if klines:
        lows_20d = [k["low"] for k in klines[-20:]]
        if lows_20d:
            min_low_20d = min(lows_20d)
            support = min_low_20d * (1 - config.SUPPORT_BUFFER)
            methods.append(support)

    # 方法3: 硬底线 (来源: B)
    methods.append(entry_high * config.HARD_FLOOR)

    # 方法4: MA20兜底 (来源: B)
    if stock.ma20 is not None:
        methods.append(stock.ma20 * config.MA20_FLOOR_MULT)

    # 取max = 最保守止损 (最小亏损)
    stop_loss = max(methods) if methods else entry_high * config.HARD_FLOOR

    # 约束: 止损幅度 3%-10% (来源: A)
    if entry_high > 0:
        loss_pct = (entry_high - stop_loss) / entry_high

        if loss_pct < config.STOP_LOSS_MIN_PCT:
            # 止损太紧(幅度太小), 放宽
            stop_loss = entry_high * (1 - config.STOP_LOSS_MIN_PCT)
            loss_pct = config.STOP_LOSS_MIN_PCT

        elif loss_pct > config.STOP_LOSS_MAX_PCT:
            # 止损太宽(幅度太大), 收紧
            stop_loss = entry_high * (1 - config.STOP_LOSS_MAX_PCT)
            loss_pct = config.STOP_LOSS_MAX_PCT
    else:
        loss_pct = 0

    return stop_loss, loss_pct * 100  # 转百分比


def _calc_take_profit(
    stock: Stock,
    entry_high: float,
) -> tuple:
    """
    计算三档止盈 (融合 A+B)

    TP基准 (来源: B): 根据评分查表
    TP3上限 (来源: A): min(entry_high + ATR×3, 阻力位)

    Args:
        stock: Stock对象
        entry_high: 建仓上限价

    Returns:
        (tp1, tp2, tp3) 三档止盈价
    """
    tp_ratio = config.get_tp_ratio_by_score(stock.score_total)

    tp1 = entry_high * tp_ratio[0]
    tp2 = entry_high * tp_ratio[1]
    tp3 = entry_high * tp_ratio[2]

    # 缠论修正 (来源: B 8.7节)
    if stock.chan_dynamic_mode == "bullish":
        tp1 *= config.CHAN_BULLISH_TP_MULT
        tp2 *= config.CHAN_BULLISH_TP_MULT
        tp3 *= config.CHAN_BULLISH_TP_MULT
    elif stock.chan_dynamic_mode == "bearish":
        tp1 *= config.CHAN_BEARISH_TP_MULT
        tp2 *= config.CHAN_BEARISH_TP_MULT
        tp3 *= config.CHAN_BEARISH_TP_MULT
    elif stock.chan_dynamic_mode == "top_divergence":
        tp1 *= config.CHAN_TOP_DIV_TP_MULT
        tp2 *= config.CHAN_TOP_DIV_TP_MULT
        tp3 *= config.CHAN_TOP_DIV_TP_MULT

    return tp1, tp2, tp3


def _calc_position(stock: Stock, plan: OperationPlan,
                   sector_allocations: Optional[Dict[str, float]] = None,
                   total_allocated: float = 0.0) -> tuple:
    """
    计算仓位 (融合 A+B)

    基础: POSITION_MAP查表 (来源: B)
    折减: ATR波动率折减 × 集中度折减 × 观察期折减 (来源: A)
    约束: 单只≤12% / 同板块≤25% / 现金≥10% (来源: A)
    缠论修正: bearish/ top_divergence模式上限 (来源: B)

    Args:
        stock: Stock对象
        plan: OperationPlan对象(已计算entry_high)

    Returns:
        (position, detail_string)
    """
    detail_parts = []

    # 基础仓位 (来源: B)
    position = config.get_position_by_score(stock.score_total)
    detail_parts.append(f"查表{position*100:.0f}%")

    # 波动率折减 (来源: A)
    if stock.price and stock.price > 0 and stock.atr_14 is not None:
        atr_pct = stock.atr_14 / stock.price
        if atr_pct > config.VOLATILITY_REDUCE_HIGH:  # >3%
            position *= config.VOLATILITY_MULT_HIGH
            detail_parts.append(f"波动率{atr_pct*100:.1f}%>3%×{config.VOLATILITY_MULT_HIGH}")
        elif atr_pct > config.VOLATILITY_REDUCE_MED:  # 2-3%
            position *= config.VOLATILITY_MULT_MED
            detail_parts.append(f"波动率{atr_pct*100:.1f}%>2%×{config.VOLATILITY_MULT_MED}")
        else:  # <2%
            position *= config.VOLATILITY_MULT_LOW
            # 不记录（不折减）

    # 集中度折减 (来源: A) - 同板块已有持仓时折减
    if (sector_allocations is not None
            and stock.sector and stock.sector in sector_allocations
            and sector_allocations[stock.sector] > 0):
        sector_used = sector_allocations[stock.sector]
        # 折减系数 = 1 - (已分配 / 25%上限)
        conc_factor = 1 - (sector_used / config.SECTOR_MAX_POSITION_PCT)
        conc_factor = max(conc_factor, 0.1)  # 最低保留10%
        position *= conc_factor
        detail_parts.append(f"集中度{sector_used*100:.1f}%÷25%×{conc_factor:.2f}")

    # 观察期折减 (来源: A) - M10观察期 → ×0.6
    if stock.chan_dynamic_mode == "" and stock.score_total > 0:
        # 简化: 首次建仓视为观察期
        if sector_allocations is not None:
            sector_total = sector_allocations.get(stock.sector or "unknown", 0)
            if sector_total <= 0:
                position *= config.OBSERVATION_POSITION_MULT
                detail_parts.append(f"观察期×{config.OBSERVATION_POSITION_MULT}")

    # 缠论仓位修正 (来源: B 8.7节)
    if stock.chan_dynamic_mode == "bearish":
        max_pos = config.get_chan_bearish_position(stock.score_total)
        position = min(position, max_pos)
        detail_parts.append(f"bearish模式≤{max_pos*100:.0f}%")
    elif stock.chan_dynamic_mode == "top_divergence":
        position = min(position, config.CHAN_TOP_DIV_MAX_POS)
        detail_parts.append(f"top_divergence≤{config.CHAN_TOP_DIV_MAX_POS*100:.0f}%")

    # 三约束 (来源: A)
    # 约束1: 单只≤12%
    position = min(position, config.SINGLE_STOCK_MAX_POSITION)

    # 约束2: 同板块≤25%
    if (sector_allocations is not None
            and stock.sector and stock.sector in sector_allocations):
        sector_used = sector_allocations[stock.sector]
        sector_remaining = config.SECTOR_MAX_POSITION_PCT - sector_used
        position = min(position, max(0, sector_remaining))

    # 约束3: 现金≥10% (总分配≤90%)
    cash_remaining = (1 - config.M26_CASH_RESERVE) - total_allocated
    position = min(position, max(0, cash_remaining))

    detail = "×".join(detail_parts) if detail_parts else "标准"

    return position, detail


def _apply_chan_correction(plan: OperationPlan) -> OperationPlan:
    """
    缠论修正 (来源: B 8.7节)

    对止损/止盈/仓位/持股天数的综合修正

    Args:
        plan: 原始操作计划

    Returns:
        修正后的操作计划
    """
    mode = plan.chan_mode

    if mode == "bullish":
        # 止盈×1.05, 止损×1.05 (放宽), 仓位不变, 持股不变
        plan.tp1 *= config.CHAN_BULLISH_TP_MULT
        plan.tp2 *= config.CHAN_BULLISH_TP_MULT
        plan.tp3 *= config.CHAN_BULLISH_TP_MULT
        plan.stop_loss *= config.CHAN_BULLISH_SL_MULT

    elif mode == "bearish":
        # 止盈×0.92, 止损不变, 仓位查表受限, 持股5天
        plan.tp1 *= config.CHAN_BEARISH_TP_MULT
        plan.tp2 *= config.CHAN_BEARISH_TP_MULT
        plan.tp3 *= config.CHAN_BEARISH_TP_MULT
        plan.hold_days = max(plan.hold_days, 5)

    elif mode == "top_divergence":
        # 止盈×0.85, 止损×0.85, 仓位≤2%, 持股2天
        plan.tp1 *= config.CHAN_TOP_DIV_TP_MULT
        plan.tp2 *= config.CHAN_TOP_DIV_TP_MULT
        plan.tp3 *= config.CHAN_TOP_DIV_TP_MULT
        plan.stop_loss *= config.CHAN_TOP_DIV_SL_MULT
        plan.max_position = min(plan.max_position, config.CHAN_TOP_DIV_MAX_POS)
        plan.hold_days = min(plan.hold_days, 2)

    return plan
