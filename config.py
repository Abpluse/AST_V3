"""
选股系统全局配置常量
=====================
定义所有阈值、权重、参数常量。

来源标注约定:
  (B)  = 文件B v2.3.1
  (A)  = 文件A v3.0
  (A+B)= 两份文件一致 / 合并
"""

# ============================================
# 6.1 池容量 (来源: B)
# ============================================
POOL_A_MAX = 100         # L1活跃池最大数量
POOL_A_MIN = 50          # L1活跃池触发Stage2兜底的最小阈值
POOL_B_MAX = 15          # L2观察池最大数量
POOL_C_MAX = 5           # L3精选池最大数量
L1_TARGET_MIN = 10       # L1目标最小数量(低于则触发Stage3)

# ============================================
# 0.1 前置池容量 (v3.0 新增)
# ============================================
POOL_0_MAX = 5000        # Pool 0 全量候选池上限
POOL_1_MAX = 200         # Pool 1 预筛选池上限

# ============================================
# 0.2 前置池过滤规则 (v3.0 新增)
# ============================================
# Pool 1 预筛选条件字典, 用于 filter_pool_1()
POOL_1_RULES = {
    "exclude_st": True,                       # 排除ST股票
    "exclude_prefixes": ("688", "689", "300", "301", "302"),  # 排除科创/创业板
    "price_min": 1.0,                         # 最低价 1元
    "price_max": 1000.0,                      # 最高价 1000元
    "circ_market_cap_min": 1e8,               # 最低流通市值 1亿(元)
    "pe_ttm_min": 0,                          # PE>0（排除亏损）
    "pe_ttm_max": 500,                        # PE<500（排除极端值）
    "volume_min": 1e7,                        # 最低成交额 1000万
    "turnover_min": 0.1,                      # 最低换手率 0.1%
    "sector_whitelist": [],                   # 板块白名单(空=不限制)
}

# ============================================
# 6.2 过滤阈值
# ============================================
VOLUME_MIN = 3e7                  # 最小日均成交额 3000万 (B)
MKT_CAP_MIN = 1e9                 # 最小流通市值 10亿 (B)
MAIN_FLOW_MIN = 0                 # 主力净流入最低要求 0 (B)
MAIN_FLOW_FALLBACK = -3e8         # 主力净流入兜底阈值 -3亿 (B)

# 排除前缀: 科创板(688/689) + 创业板(300/301/302) (A+B合并)
EXCLUDED_PREFIXES = ('688', '689', '300', '301', '302')

# MACD零轴上规则 (B)
BREAKOUT_LOW = 2.0      # 最低涨幅% (DIF>DEA或涨幅在此范围内)
BREAKOUT_HIGH = 9.0     # 最高涨幅% (涨停前)

# L2快筛阈值 (B)
LIMIT_UP_PCT = 9.5                 # 涨停判定阈值(%)

# 数据获取层参数 (05-配置.md)
MAX_CANDIDATES = 200       # 候选池上限，超过截断以控制耗时
STRATEGY_LIMIT = 300       # 单策略返回上限
L2_MAIN_FLOW_5D_EXCLUDE = -1e8     # 5日主力流出排除阈值 -1亿
L2_LHB_NET_BUY = 3e8               # 龙虎榜净买阈值 3亿
L2_LHB_MARGIN_DAY_CHG = 10.0       # 龙虎榜融资日增阈值 10%
L2_M14_KDJ_J = 110                 # M14 KDJ_J超买阈值
L2_M14_RSI_6 = 85                  # M14 RSI_6超买阈值
L2_M25_CONC_THRESHOLD = 0.3        # 同板块集中度 30%

# ============================================
# 6.3 评分参数
# ============================================

# 9维权重 (B) - 权重总和=1.0
WEIGHT_SECTOR = 0.15    # 板块强度 15%
WEIGHT_MACD = 0.20      # MACD 20%
WEIGHT_KDJ = 0.13       # KDJ 13%
WEIGHT_RSI = 0.04       # RSI 4%
WEIGHT_FUND = 0.22      # 资金流M39 22%
WEIGHT_TREND = 0.02     # 5日趋势 2%
WEIGHT_RISK = 0.06      # 次日风险 6%
WEIGHT_CONC = 0.04      # 集中度 4%
WEIGHT_CHAN = 0.14      # 缠论结构 14%

# 各维度满分 (B)
MAX_SCORE_SECTOR = 18    # 板块满分
MAX_SCORE_MACD = 22      # MACD满分
MAX_SCORE_KDJ = 15       # KDJ满分
MAX_SCORE_RSI = 5        # RSI满分
MAX_SCORE_FUND = 25      # 资金满分
MAX_SCORE_TREND = 3      # 趋势满分
MAX_SCORE_RISK = 7       # 风险满分
MAX_SCORE_CONC = 5       # 集中度满分
MAX_SCORE_CHAN = 14      # 缠论满分

# KDJ自适应触发线 (A+B)
KDJ_TRIGGER_STRONG = 110    # 强势市场
KDJ_TRIGGER_NEUTRAL = 105   # 中性市场
KDJ_TRIGGER_WEAK = 100      # 弱势市场

# M39资金分级修正系数 (B)
M39_MULTIPLIER = {
    "A+": 1.1,   # 三正
    "A": 1.0,    # 双正
    "B-": 0.7,   # 双正+龙虎卖
    "B": 0.8,    # 单正
    "C": 0.6,    # 5日正
    'D': 0.3,    # 双负
}

# 止盈权重 (05-配置.md)
TP_WEIGHTS = (0.5, 0.3, 0.2)  # TP1/TP2/TP3 卖出比例

# M50修正阈值 (B)
M50_THRESHOLD_LOW = -1.0    # DIF下界
M50_THRESHOLD_HIGH = 1.0    # DIF上界
M50_MULTIPLIER = 0.8        # DIF在此区间时评分×0.8

# M51修正阈值 (B)
M51_SECTOR_DROP = -5.0      # 板块日跌幅< -5%时板块分归零

# 新增: M22假金叉修正 (A)
M22_MIN_CHANGE_3D = 1.0     # 金叉3日涨幅<1% → MACD扣5分
M22_PENALTY = 5             # M22扣分数

# 新增: ADX趋势强度参数 (v3.0)
ADX_STRONG_TREND = 40       # M44 强趋势阈值
ADX_NO_TREND = 25           # M44 无趋势阈值

# 新增: M12b 60日涨跌幅获利盘惩罚 (v3.0)
CHG60_HIGH_PROFIT = 0.80    # 80%, 高获利盘惩罚触发线
CHG60_EXTREME_PROFIT = 1.00 # 100%, 极高获利盘惩罚触发线

# 新增: M46 换手率高阈值 (v3.0)
TURNOVER_HIGH_THRESHOLD = 0.10  # 10%

# 新增: M45 板块回吐比 (v3.0)
SECTOR_RETRACE_RATIO = 2.0  # 今日涨 > 2倍5日涨

# 新增: M39b 超大单限制 (v3.0)
MAINFLOW_OVERSIZE_LIMIT = 1e9  # 10亿

# ============================================
# 6.4 否决参数
# ============================================

# M32涨停出货 (A+B)
M32_MAIN_FLOW = -3e8        # 主力净流出>3亿

# M34强制清仓 (A+B)
M34_FLOW_5D = -5e8          # 5日主力净流出>5亿
M34_RSI = 70                # RSI_6>70

# M21保护阈值 (B)
M21_BASE_THRESHOLD = 3e8    # 基础阈值 3亿
# M21最终阈值 = max(M21_BASE_THRESHOLD, abs(DIF)×1e8)

# 新增: M43 DIF穿透 (A)
M43_BAR_SHRINK = 0.80       # MACD柱缩>80%

# ============================================
# 6.5 操作计划参数
# ============================================

# 仓位查表 (B)
POSITION_MAP = {
    85: 0.12,    # score>=85 → 12%
    70: 0.08,    # score>=70 → 8%
    60: 0.05,    # score>=60 → 5%
    0: 0.03,     # score<60  → 3%
}

# 持股天数查表 (B)
HOLD_DAYS_MAP = {
    85: 2,       # score>=85 → 2天
    70: 3,       # score>=70 → 3天
    0: 5,        # score<70  → 5天
}

# 止盈系数查表 (B)
# 格式: {score下限: (TP1系数, TP2系数, TP3系数)}
TP_SCORE_MAP = {
    85: (1.10, 1.17, 1.25),
    80: (1.08, 1.14, 1.21),
    70: (1.06, 1.11, 1.17),
    0:  (1.04, 1.08, 1.12),
}

# ATR止损倍数 (A+B)
ATR_STOP_MULT = 2.0

# 硬底线 (B)
HARD_FLOOR = 0.93          # 93%

# MA20兜底 (B)
MA20_FLOOR_MULT = 0.96     # MA20×0.96

# 新增: 支撑/阻力缓冲 (A)
SUPPORT_BUFFER = 0.02      # 2%
RESISTANCE_BUFFER = 0.02   # 2%

# 新增: 止损幅度约束 (A)
STOP_LOSS_MIN_PCT = 0.03   # 3%
STOP_LOSS_MAX_PCT = 0.10   # 10%

# 新增: 目标价范围 (A)
TARGET_PRICE_MIN_PCT = 0.05    # 5%
TARGET_PRICE_MAX_PCT = 0.20    # 20%

# 新增: 仓位约束 (A)
M26_CASH_RESERVE = 0.10         # 现金保留10%
SECTOR_MAX_POSITION_PCT = 0.25  # 同板块上限25%
SINGLE_STOCK_MAX_POSITION = 0.12  # 单只上限12%
OBSERVATION_POSITION_MULT = 0.6  # 观察期仓位折减系数

# 波动率折减 (A)
VOLATILITY_REDUCE_HIGH = 0.03   # ATR%>3% → ×0.5
VOLATILITY_REDUCE_MED = 0.02    # ATR%2-3% → ×0.8
VOLATILITY_MULT_HIGH = 0.5      # 高波动折减
VOLATILITY_MULT_MED = 0.8       # 中波动折减
VOLATILITY_MULT_LOW = 1.0       # 低波动不折减

# ============================================
# 6.6 缠论参数 (B)
# ============================================

# 缠论模式修正系数
CHAN_BULLISH_TP_MULT = 1.05      # bullish止盈系数
CHAN_BULLISH_SL_MULT = 1.05      # bullish止损系数
CHAN_BEARISH_TP_MULT = 0.92      # bearish止盈系数
CHAN_TOP_DIV_TP_MULT = 0.85      # top_divergence止盈系数
CHAN_TOP_DIV_SL_MULT = 0.85      # top_divergence止损系数

# bearish模式仓位上限查表
CHAN_BEARISH_POSITION_MAP = {
    80: 0.06,   # score>=80 → 6%
    70: 0.04,   # score>=70 → 4%
    0: 0.02,    # score<70  → 2%
}

# top_divergence模式固定仓位上限
CHAN_TOP_DIV_MAX_POS = 0.02     # 2%

# M60顶背驰否决参数
M60_DIF_PEAK_MULT = 0.85        # DIF < 前峰×0.85
M60_LOOKBACK_DAYS = 20          # DIF前峰回看天数
M60_TOP_DIV_DAYS = 5            # 顶背驰检查天数

# 缠论动态模式判定
CHAN_BULLISH_LOOKBACK = 20      # 底背驰回看天数
CHAN_TOP_DIVISION_LOOKBACK = 10      # 顶背驰回看天数(用于top_divergence模式)

# 缠论所需K线数 (05-配置.md)
CHAN_KLINES = 120

# 缠论评分
CHAN_SCORE_TREND_MAX = 4        # 趋势满分
CHAN_SCORE_BSP_MAX = 5          # 买卖点满分
CHAN_SCORE_ZS_MAX = 3           # 中枢满分
CHAN_SCORE_PENALTY = -5         # 顶背驰惩罚
CHAN_SCORE_TOP_DIV_DAYS = 20    # 顶背驰惩罚检查天数

# ============================================
# 辅助函数
# ============================================

def get_kdj_trigger(market_status: str = "neutral") -> int:
    """
    根据大盘行情状态获取KDJ触发线

    Args:
        market_status: 'strong' / 'neutral' / 'weak'

    Returns:
        KDJ触发线值
    """
    trigger_map = {
        "strong": KDJ_TRIGGER_STRONG,
        "neutral": KDJ_TRIGGER_NEUTRAL,
        "weak": KDJ_TRIGGER_WEAK,
    }
    return trigger_map.get(market_status, KDJ_TRIGGER_NEUTRAL)


def get_position_by_score(score: float) -> float:
    """
    根据评分查表获取基础仓位比例

    Args:
        score: 综合评分(0-100)

    Returns:
        仓位比例(小数)
    """
    for threshold in sorted(POSITION_MAP.keys(), reverse=True):
        if score >= threshold:
            return POSITION_MAP[threshold]
    return POSITION_MAP[0]


def get_hold_days_by_score(score: float) -> int:
    """
    根据评分查表获取持股天数

    Args:
        score: 综合评分(0-100)

    Returns:
        持股天数
    """
    for threshold in sorted(HOLD_DAYS_MAP.keys(), reverse=True):
        if score >= threshold:
            return HOLD_DAYS_MAP[threshold]
    return HOLD_DAYS_MAP[0]


def get_tp_ratio_by_score(score: float) -> tuple:
    """
    根据评分查表获取止盈系数

    Args:
        score: 综合评分(0-100)

    Returns:
        (TP1系数, TP2系数, TP3系数)
    """
    for threshold in sorted(TP_SCORE_MAP.keys(), reverse=True):
        if score >= threshold:
            return TP_SCORE_MAP[threshold]
    return TP_SCORE_MAP[0]


def get_chan_bearish_position(score: float) -> float:
    """
    根据评分查表获取bearish模式仓位上限

    Args:
        score: 综合评分(0-100)

    Returns:
        仓位上限(小数)
    """
    for threshold in sorted(CHAN_BEARISH_POSITION_MAP.keys(), reverse=True):
        if score >= threshold:
            return CHAN_BEARISH_POSITION_MAP[threshold]
    return CHAN_BEARISH_POSITION_MAP[0]


# ============================================
# YAML 配置加载 (配置驱动化)
# ============================================
# 尝试从 config.yaml 加载配置，若文件不存在或解析失败则使用硬编码默认值。

import os
import sys


def load_yaml():
    """
    从 config.yaml 加载配置，替换模块级常量。
    允许部分覆盖: 仅在YAML中存在的键会覆盖默认值。
    调用上下文: 在模块导入时自动执行。
    """
    yaml_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.yaml')

    if not os.path.exists(yaml_path):
        return  # 无YAML文件，使用默认值

    try:
        import yaml
        with open(yaml_path, 'r', encoding='utf-8') as f:
            cfg = yaml.safe_load(f)

        if not cfg:
            return

        # 获取当前模块
        mod = sys.modules[__name__]

        # 6.1 池容量
        pool_cfg = cfg.get('pool', {})
        _set_flat(mod, pool_cfg, {
            'A_MAX': 'POOL_A_MAX',
            'A_MIN': 'POOL_A_MIN',
            'B_MAX': 'POOL_B_MAX',
            'C_MAX': 'POOL_C_MAX',
            'L1_TARGET_MIN': None,
            'MAX_CANDIDATES': None,
            'STRATEGY_LIMIT': None,
        })

        # 6.2 过滤阈值
        filter_cfg = cfg.get('filter', {})
        _set_flat(mod, filter_cfg, {
            'VOLUME_MIN': None,
            'MKT_CAP_MIN': None,
            'MAIN_FLOW_MIN': None,
            'MAIN_FLOW_FALLBACK': None,
            'BREAKOUT_LOW': None,
            'BREAKOUT_HIGH': None,
            'LIMIT_UP_PCT': None,
            'L2_MAIN_FLOW_5D_EXCLUDE': None,
            'L2_LHB_NET_BUY': None,
            'L2_LHB_MARGIN_DAY_CHG': None,
            'L2_M14_KDJ_J': None,
            'L2_M14_RSI_6': None,
            'L2_M25_CONC_THRESHOLD': None,
        })
        # 特殊处理: EXCLUDED_PREFIXES (list → tuple)
        if 'EXCLUDED_PREFIXES' in filter_cfg:
            raw = filter_cfg['EXCLUDED_PREFIXES']
            if isinstance(raw, list):
                mod.EXCLUDED_PREFIXES = tuple(raw)

        # 6.3 评分参数
        score_cfg = cfg.get('scoring', {})
        # 权重
        weights = score_cfg.get('weights', {})
        _set_flat(mod, weights, {
            'sector': 'WEIGHT_SECTOR',
            'macd': 'WEIGHT_MACD',
            'kdj': 'WEIGHT_KDJ',
            'rsi': 'WEIGHT_RSI',
            'fund': 'WEIGHT_FUND',
            'trend': 'WEIGHT_TREND',
            'risk': 'WEIGHT_RISK',
            'conc': 'WEIGHT_CONC',
            'chan': 'WEIGHT_CHAN',
        })
        # 满分
        max_scores = score_cfg.get('max_scores', {})
        _set_flat(mod, max_scores, {
            'sector': 'MAX_SCORE_SECTOR',
            'macd': 'MAX_SCORE_MACD',
            'kdj': 'MAX_SCORE_KDJ',
            'rsi': 'MAX_SCORE_RSI',
            'fund': 'MAX_SCORE_FUND',
            'trend': 'MAX_SCORE_TREND',
            'risk': 'MAX_SCORE_RISK',
            'conc': 'MAX_SCORE_CONC',
            'chan': 'MAX_SCORE_CHAN',
        })
        # 其他评分标量
        _set_flat(mod, score_cfg, {
            'KDJ_TRIGGER_STRONG': None,
            'KDJ_TRIGGER_NEUTRAL': None,
            'KDJ_TRIGGER_WEAK': None,
            'M50_THRESHOLD_LOW': None,
            'M50_THRESHOLD_HIGH': None,
            'M50_MULTIPLIER': None,
            'M51_SECTOR_DROP': None,
            'M22_MIN_CHANGE_3D': None,
            'M22_PENALTY': None,
            'ADX_STRONG_TREND': None,
            'ADX_NO_TREND': None,
            'CHG60_HIGH_PROFIT': None,
            'CHG60_EXTREME_PROFIT': None,
            'TURNOVER_HIGH_THRESHOLD': None,
            'SECTOR_RETRACE_RATIO': None,
            'MAINFLOW_OVERSIZE_LIMIT': None,
        })
        # TP_WEIGHTS (list → tuple)
        if 'TP_WEIGHTS' in score_cfg:
            raw = score_cfg['TP_WEIGHTS']
            if isinstance(raw, list):
                mod.TP_WEIGHTS = tuple(raw)
        # M39_MULTIPLIER (dict覆盖)
        if 'M39_MULTIPLIER' in score_cfg:
            raw = score_cfg['M39_MULTIPLIER']
            if isinstance(raw, dict):
                mod.M39_MULTIPLIER.update(raw)

        # 6.4 否决参数
        veto_cfg = cfg.get('veto', {})
        _set_flat(mod, veto_cfg, {
            'M32_MAIN_FLOW': None,
            'M34_FLOW_5D': None,
            'M34_RSI': None,
            'M21_BASE_THRESHOLD': None,
            'M43_BAR_SHRINK': None,
        })

        # 6.5 操作计划参数
        plan_cfg = cfg.get('plan', {})
        _set_flat(mod, plan_cfg, {
            'ATR_STOP_MULT': None,
            'HARD_FLOOR': None,
            'MA20_FLOOR_MULT': None,
            'SUPPORT_BUFFER': None,
            'RESISTANCE_BUFFER': None,
            'STOP_LOSS_MIN_PCT': None,
            'STOP_LOSS_MAX_PCT': None,
            'TARGET_PRICE_MIN_PCT': None,
            'TARGET_PRICE_MAX_PCT': None,
            'M26_CASH_RESERVE': None,
            'SECTOR_MAX_POSITION_PCT': None,
            'SINGLE_STOCK_MAX_POSITION': None,
            'OBSERVATION_POSITION_MULT': None,
            'VOLATILITY_REDUCE_HIGH': None,
            'VOLATILITY_REDUCE_MED': None,
            'VOLATILITY_MULT_HIGH': None,
            'VOLATILITY_MULT_MED': None,
            'VOLATILITY_MULT_LOW': None,
        })
        # POSITION_MAP / HOLD_DAYS_MAP / TP_SCORE_MAP (dict/嵌套覆盖)
        if 'POSITION_MAP' in plan_cfg:
            raw = plan_cfg['POSITION_MAP']
            if isinstance(raw, dict):
                mod.POSITION_MAP.update({int(k): v for k, v in raw.items()})
        if 'HOLD_DAYS_MAP' in plan_cfg:
            raw = plan_cfg['HOLD_DAYS_MAP']
            if isinstance(raw, dict):
                mod.HOLD_DAYS_MAP.update({int(k): v for k, v in raw.items()})
        if 'TP_SCORE_MAP' in plan_cfg:
            raw = plan_cfg['TP_SCORE_MAP']
            if isinstance(raw, dict):
                tp_map = {}
                for k, v in raw.items():
                    tp_map[int(k)] = tuple(v) if isinstance(v, list) else v
                mod.TP_SCORE_MAP.update(tp_map)

        # 6.6 缠论参数
        chan_cfg = cfg.get('chan', {})
        _set_flat(mod, chan_cfg, {
            'BULLISH_TP_MULT': 'CHAN_BULLISH_TP_MULT',
            'BULLISH_SL_MULT': 'CHAN_BULLISH_SL_MULT',
            'BEARISH_TP_MULT': 'CHAN_BEARISH_TP_MULT',
            'TOP_DIV_TP_MULT': 'CHAN_TOP_DIV_TP_MULT',
            'TOP_DIV_SL_MULT': 'CHAN_TOP_DIV_SL_MULT',
            'TOP_DIV_MAX_POS': 'CHAN_TOP_DIV_MAX_POS',
            'M60_DIF_PEAK_MULT': None,
            'M60_LOOKBACK_DAYS': None,
            'M60_TOP_DIV_DAYS': None,
            'BULLISH_LOOKBACK': 'CHAN_BULLISH_LOOKBACK',
            'TOP_DIVISION_LOOKBACK': 'CHAN_TOP_DIVISION_LOOKBACK',
            'KLINES': 'CHAN_KLINES',
            'SCORE_TREND_MAX': 'CHAN_SCORE_TREND_MAX',
            'SCORE_BSP_MAX': 'CHAN_SCORE_BSP_MAX',
            'SCORE_ZS_MAX': 'CHAN_SCORE_ZS_MAX',
            'SCORE_PENALTY': 'CHAN_SCORE_PENALTY',
            'SCORE_TOP_DIV_DAYS': 'CHAN_SCORE_TOP_DIV_DAYS',
        })
        # CHAN_BEARISH_POSITION_MAP
        if 'BEARISH_POSITION_MAP' in chan_cfg:
            raw = chan_cfg['BEARISH_POSITION_MAP']
            if isinstance(raw, dict):
                mod.CHAN_BEARISH_POSITION_MAP.update({int(k): v for k, v in raw.items()})

    except Exception:
        pass  # 任何错误(缺yaml库、解析失败)均回退默认值


def _set_flat(mod, cfg, name_map):
    """
    辅助函数: 从cfg字典中取值，写入mod模块变量。
    name_map: {cfg_key: mod_attr}。若mod_attr为None, 表示cfg_key与mod变量名相同。
    """
    for cfg_key, mod_attr in name_map.items():
        if cfg_key in cfg:
            attr = mod_attr if mod_attr else cfg_key
            setattr(mod, attr, cfg[cfg_key])


# 模块加载时自动尝试加载YAML配置
load_yaml()


# 清除辅助函数(保持模块API干净)
__all__ = [name for name in dir() if not name.startswith('_') and name != 'load_yaml']
