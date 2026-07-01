"""
技术指标计算引擎 (v3.0 新增)
===========================
从K线DataFrame计算衍生技术指标:

- ADX/DI+/DI-: 趋势强度 (M44)
- MFI: 资金流量指数 (M38)
- M12b: 60日涨跌幅获利盘惩罚
- M45: 板块涨幅回吐比
- M46: 涨停+高换手过滤

所有函数接受 pd.DataFrame(K线) 或 直接传入参数值,
返回计算后的数值。

依赖: pandas, numpy
"""

import math
from typing import Optional, Tuple

import numpy as np
import pandas as pd


def calc_adx(df: pd.DataFrame, period: int = 14) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """
    计算 ADX / +DI / -DI (M44 趋势强度)

    Args:
        df: K线DataFrame, 需含 high/low/close 列, 至少 period*2 行
        period: 计算周期, 默认14

    Returns:
        (adx, di_plus, di_minus), 数据不足时返回 (None, None, None)
    """
    if df is None or len(df) < period * 2:
        return None, None, None

    high = df['high'].values.astype(float)
    low = df['low'].values.astype(float)
    close = df['close'].values.astype(float)

    n = len(high)

    # 1. True Range 计算
    tr = np.zeros(n)
    for i in range(1, n):
        hl = high[i] - low[i]
        hc = abs(high[i] - close[i-1])
        lc = abs(low[i] - close[i-1])
        tr[i] = max(hl, hc, lc)

    # 2. +DM / -DM 计算
    plus_dm = np.zeros(n)
    minus_dm = np.zeros(n)
    for i in range(1, n):
        up_move = high[i] - high[i-1]
        down_move = low[i-1] - low[i]

        if up_move > down_move and up_move > 0:
            plus_dm[i] = up_move
        if down_move > up_move and down_move > 0:
            minus_dm[i] = down_move

    # 3. Wilder's Smoothing (周期平滑)
    def wilder_smooth(data, p):
        smoothed = np.zeros(n)
        smoothed[p] = np.sum(data[1:p+1])
        for i in range(p+1, n):
            smoothed[i] = smoothed[i-1] - smoothed[i-1]/p + data[i]
        return smoothed

    smoothed_tr = wilder_smooth(tr, period)
    smoothed_plus_dm = wilder_smooth(plus_dm, period)
    smoothed_minus_dm = wilder_smooth(minus_dm, period)

    # 4. +DI / -DI 计算
    di_plus_arr = np.zeros(n)
    di_minus_arr = np.zeros(n)
    for i in range(period, n):
        if smoothed_tr[i] != 0:
            di_plus_arr[i] = 100.0 * smoothed_plus_dm[i] / smoothed_tr[i]
            di_minus_arr[i] = 100.0 * smoothed_minus_dm[i] / smoothed_tr[i]

    # 5. DX 计算
    dx = np.zeros(n)
    for i in range(period, n):
        di_diff = abs(di_plus_arr[i] - di_minus_arr[i])
        di_sum = di_plus_arr[i] + di_minus_arr[i]
        if di_sum != 0:
            dx[i] = 100.0 * di_diff / di_sum

    # 6. ADX = SMA(DX, period)
    adx_arr = np.zeros(n)
    adx_arr[period * 2 - 1] = np.mean(dx[period:period * 2])
    for i in range(period * 2, n):
        adx_arr[i] = (adx_arr[i-1] * (period - 1) + dx[i]) / period

    latest_adx = float(adx_arr[-1]) if not np.isnan(adx_arr[-1]) else None
    latest_di_plus = float(di_plus_arr[-1]) if not np.isnan(di_plus_arr[-1]) else None
    latest_di_minus = float(di_minus_arr[-1]) if not np.isnan(di_minus_arr[-1]) else None

    return latest_adx, latest_di_plus, latest_di_minus


def calc_mfi(df: pd.DataFrame, period: int = 14) -> Optional[float]:
    """
    计算 MFI 资金流量指数 (M38 回测参考)

    Args:
        df: K线DataFrame, 需含 high/low/close/volume 列
        period: 计算周期, 默认14

    Returns:
        mfi值(float) 或 None
    """
    if df is None or len(df) < period + 1:
        return None

    # 确保必需的列存在
    for col in ['high', 'low', 'close', 'volume']:
        if col not in df.columns:
            return None

    # 1. 典型价格
    typical_price = (df['high'] + df['low'] + df['close']) / 3.0

    # 2. 原始资金流
    raw_money_flow = typical_price * df['volume']

    # 3. 分正负资金流
    positive_flow = 0.0
    negative_flow = 0.0

    for i in range(-period, 0):
        if typical_price.iloc[i] > typical_price.iloc[i - 1]:
            positive_flow += raw_money_flow.iloc[i]
        elif typical_price.iloc[i] < typical_price.iloc[i - 1]:
            negative_flow += raw_money_flow.iloc[i]

    # 4. 资金流比率
    if negative_flow == 0:
        return 100.0

    ratio = positive_flow / negative_flow
    mfi = 100.0 - (100.0 / (1.0 + ratio))

    return round(mfi, 2)


def calc_m12b_chg60(chg_60d: Optional[float],
                    high_profit_threshold: float = 0.80,
                    extreme_profit_threshold: float = 1.00,
                    score_base: float = 15.0) -> Tuple[float, str]:
    """
    M12b: 60日涨跌幅获利盘惩罚

    规则:
    - chg_60d > 100% → 极高获利盘, 扣除12分
    - chg_60d > 80%  → 高获利盘, 扣除5分
    - 否则 → 不惩罚

    Args:
        chg_60d: 60日涨跌幅(小数, 如0.50=50%)
        high_profit_threshold: 高获利盘阈值, 默认80%
        extreme_profit_threshold: 极高获利盘阈值, 默认100%
        score_base: KDJ满分基数

    Returns:
        (penalty_score, label):
            penalty_score: 扣分数
            label: "极高获利盘"/"高获利盘"/""
    """
    if chg_60d is None:
        return 0.0, ""

    label = ""
    penalty = 0.0

    if chg_60d >= extreme_profit_threshold:
        penalty = score_base * 0.80  # 扣12/15分
        label = "极高获利盘"
    elif chg_60d >= high_profit_threshold:
        penalty = score_base * 0.33  # 扣5/15分
        label = "高获利盘"

    return penalty, label


def calc_m45_sector_retrace(sector_zaf: Optional[float],
                            sector_daily_chg: Optional[float],
                            retrace_ratio: float = 2.0) -> Tuple[bool, str]:
    """
    M45: 板块涨幅回吐/补涨判定

    规则:
    板块5日涨幅(sector_zaf) < 板块今日涨幅(sector_daily_chg) × 2
    → 补涨回吐风险, L4否决标记
    
    即: 今日板块涨幅 > 5日累计涨幅的2倍 = 补涨回吐信号

    Args:
        sector_zaf: 板块5日涨幅(%)
        sector_daily_chg: 板块日涨跌幅(%)
        retrace_ratio: 回吐倍数阈值

    Returns:
        (is_risky, reason)
    """
    if sector_zaf is None or sector_daily_chg is None:
        return False, ""

    # 板块5日涨幅 < 今日涨幅 × 2 → 补涨回吐风险
    if sector_zaf < abs(sector_daily_chg) * retrace_ratio:
        return True, f"M45板块回吐: 5日涨{sector_zaf:.1f}% < 今日{abs(sector_daily_chg):.1f}%×{retrace_ratio}"

    return False, ""


def calc_m46_limit_high_turnover(change_pct: Optional[float],
                                 turnover: Optional[float],
                                 limit_up_pct: float = 9.5,
                                 turnover_high: float = 0.10) -> Tuple[bool, str]:
    """
    M46: 涨停+高换手过滤

    规则:
    change_pct ≥ 涨停线(9.5%) AND turnover > 高换手阈值(10%)
    → 涨停放巨量, 短期见顶信号

    Args:
        change_pct: 当日涨跌幅(%)
        turnover: 换手率(小数, 如0.05=5%)
        limit_up_pct: 涨停线
        turnover_high: 高换手阈值

    Returns:
        (is_risky, reason)
    """
    if change_pct is None or turnover is None:
        return False, ""

    if change_pct >= limit_up_pct and turnover > turnover_high:
        return True, f"M46涨停高换手: 涨幅{change_pct:.1f}%, 换手率{turnover*100:.1f}%"

    return False, ""


def calc_atr_pct(atr_14: Optional[float], price: Optional[float]) -> Optional[float]:
    """
    ATR% 波动率百分比 (M47 高波动标签)

    公式: atr_pct = atr_14 / price × 100

    Args:
        atr_14: ATR(14)值
        price: 当前股价

    Returns:
        atr_pct (%) 或 None
    """
    if atr_14 is None or price is None or price == 0:
        return None
    return round(atr_14 / price * 100, 2)


def calc_m47_high_volatility(atr_pct_val: Optional[float],
                             volatility_threshold: float = 5.0) -> Tuple[bool, str]:
    """
    M47: 高波动率标签

    规则:
    atr_pct > 5% → 高波动标记, 仓位需下调

    Args:
        atr_pct_val: ATR%值
        volatility_threshold: 高波动阈值(%)

    Returns:
        (is_high_vol, reason)
    """
    if atr_pct_val is None:
        return False, ""

    if atr_pct_val > volatility_threshold:
        return True, f"M47高波动: ATR%={atr_pct_val:.1f}% > {volatility_threshold}%"

    return False, ""
