"""
选股系统核心数据模型
======================
定义 Stock(统一数据对象)、OperationPlan(操作计划) 等核心数据结构。
所有业务逻辑层只操作本模块定义的 dataclass，不直接访问数据源原始数据。

设计原则:
  - 使用 dataclass 而非 dict，提供类型提示和字段约束
  - 所有可选字段默认 None，由数据转换层按优先级填充
  - 评分和否决字段由业务逻辑层写入（L3/L4）
"""

from dataclasses import dataclass, field
from typing import Optional, List


@dataclass
class Stock:
    """
    统一股票数据对象

    数据来源:
      基础字段: westock-data quote CLI
      技术指标: westock-data technical --group macd,kdj,rsi,ma
      资金流向: westock-data fund flow
      财务数据: westock-data finance lrb/xjll
      板块数据: westock-data sector ranking
      公告情感: westock-data notice list
      缠论模式: ChanTheoryEngine (L3评分时计算)

    Layer 归属:
      Layer 1: 数据源原始键名(raw_data)
      Layer 2: FieldMapper → Stock 统一对象
      Layer 3: 业务逻辑读写
    """
    # --- 基础行情 (来自 quote CLI) ---
    code: str = ""
    """股票代码，如 'sz000977'"""
    name: str = ""
    """股票名称，如 '浪潮信息'"""
    price: Optional[float] = None
    """现价（元）"""
    change_pct: Optional[float] = None
    """当日涨跌幅（%）"""
    is_st: bool = False
    """是否为ST股票"""
    sector: str = ""
    """所属行业板块"""
    market_type: str = ""
    """市场类型: 'main'主板 / 'gem'创业板 / 'star'科创板"""

    # --- 均线 (来自 technical --group ma) ---
    ma5: Optional[float] = None
    """5日均价"""
    ma10: Optional[float] = None
    """10日均价"""
    ma20: Optional[float] = None
    """20日均价"""

    # --- MACD (来自 technical --group macd) ---
    dif: Optional[float] = None
    """MACD DIF值"""
    dea: Optional[float] = None
    """MACD DEA值"""
    macd_hist: Optional[float] = None
    """MACD柱状图值(DIF-DEA)"""

    # --- KDJ (来自 technical --group kdj) ---
    kdj_k: Optional[float] = None
    """KDJ K值"""
    kdj_d: Optional[float] = None
    """KDJ D值"""
    kdj_j: Optional[float] = None
    """KDJ J值"""

    # --- RSI (来自 technical --group rsi) ---
    rsi_6: Optional[float] = None
    """RSI(6)值"""

    # --- 趋势强度 (ADX/DI, 从K线计算) ---
    adx: Optional[float] = None
    """ADX 平均趋向指数(14日)"""
    di_plus: Optional[float] = None
    """+DI 正向方向指标(14日)"""
    di_minus: Optional[float] = None
    """-DI 负向方向指标(14日)"""

    # --- 量价指标 ---
    mfi: Optional[float] = None
    """MFI 资金流量指数(14日)"""
    turnover: Optional[float] = None
    """换手率(小数，如0.05=5%)"""

    # --- 资金流向 (来自 fund flow / TDX) ---
    main_net_flow: Optional[float] = None
    """主力净流入（元），正值表示流入"""
    jumbo_net_flow: Optional[float] = None
    """超大单净流入（元）"""
    main_flow_5d: Optional[float] = None
    """5日主力净流入（元）"""
    lhb_net_buy: Optional[float] = None
    """龙虎榜净买入（元），负值表示卖出>买入"""
    margin_day_chg: Optional[float] = None
    """融资日增（%）"""

    # --- 成交/市值 (来自 quote CLI) ---
    avg_amount: Optional[float] = None
    """日均成交额（元）"""
    circ_market_cap: Optional[float] = None
    """流通市值（元）"""

    # --- 财务 (来自 finance lrb/xjll) ---
    pe_lyr: Optional[float] = None
    """滚动市盈率"""
    revenue_growth: Optional[float] = None
    """营收同比增长率（%）"""
    net_profit_growth: Optional[float] = None
    """净利润同比增长率（%）"""
    operate_cash_flow: Optional[float] = None
    """经营现金流（元）"""

    # --- 板块 (来自 sector ranking) ---
    sector_rank: Optional[int] = None
    """板块排名，1=最强"""
    sector_zaf: Optional[float] = None
    """板块5日涨幅（%）"""
    sector_daily_chg: Optional[float] = None
    """板块当日涨跌幅（%）"""

    # --- 消息 (来自 notice list) ---
    news_sentiment: str = ""
    """公告情感: '利好' / '中性' / '利空'"""

    # --- 涨跌幅 (衍生计算) ---
    change_5d: Optional[float] = None
    """5日涨跌幅(%)"""
    chg_60d: Optional[float] = None
    """60日涨跌幅(%)"""

    # --- 波动率 (K线计算) ---
    atr_14: Optional[float] = None
    """ATR(14) 平均真实波幅"""
    atr_pct: Optional[float] = None
    """ATR% 波动率百分比(ATR/price)"""

    # --- 市场结构 (衍生计算) ---
    support_level: Optional[float] = None
    """支撑位(元)，近20日最低价×(1-2%)"""
    resistance_level: Optional[float] = None
    """阻力位(元)，近20日最高价×(1+2%)"""

    # --- 缠论 (L3写入) ---
    chan_dynamic_mode: str = ""
    """缠论动态模式: 'bullish' / 'bearish' / 'top_divergence' / ''(空)"""

    # --- L3评分 (scoring.py写入) ---
    score_8d: float = 0.0
    """8维加权总分（不含缠论前的分数）"""
    score_fund_base: float = 0.0
    """M39资金原始分（修正前）"""
    score_fund_adj: float = 0.0
    """M39资金修正分（修正后）"""
    score_total: float = 0.0
    """9维加权总分（含缠论）"""
    dim_detail: dict = field(default_factory=dict)
    """各维度得分明细: {dim_name: score}"""
    m39_level: str = ""
    """M39资金分级: 'A+' / 'A' / 'B-' / 'B' / 'C' / 'D'"""
    m50_triggered: bool = False
    """M50修正是否触发 (DIF in [-1,+1])"""
    m51_triggered: bool = False
    """M51修正是否触发 (板块跌幅<-5%)"""

    # --- L4否决 (veto.py写入) ---
    l4_vetoed: bool = False
    """是否被L4否决"""
    l4_reason: str = ""
    """L4否决原因描述"""

    # --- 校验结果 (DataValidator写入) ---
    validation_errors: list = field(default_factory=list)
    """数据校验错误列表"""
    validation_warnings: list = field(default_factory=list)
    """数据校验警告列表"""

    @property
    def is_excluded_prefix(self) -> bool:
        """
        检查代码前缀是否需要排除（科创/创业板）
        config.py 中的 EXCLUDED_PREFIXES 配置
        """
        # 延迟导入避免循环依赖
        from config import EXCLUDED_PREFIXES
        return self.code.startswith(EXCLUDED_PREFIXES)


@dataclass
class OperationPlan:
    """
    个股操作计划

    由 planner.py 在 L4 通过后生成，包含建仓/止损/止盈/仓位/持股天数。
    """
    code: str = ""
    """股票代码"""
    name: str = ""
    """股票名称"""

    # --- 建仓 ---
    entry_low: float = 0.0
    """建仓下限价（元）"""
    entry_high: float = 0.0
    """建仓上限价（元）"""
    anchor_price: float = 0.0
    """锚定价（MA5或现价）"""

    # --- 止损 ---
    stop_loss: float = 0.0
    """止损价（元）"""
    stop_loss_pct: float = 0.0
    """止损幅度（%）"""

    # --- 止盈 ---
    tp1: float = 0.0
    """第一止盈价（元），卖50%仓位"""
    tp2: float = 0.0
    """第二止盈价（元），再卖30%"""
    tp3: float = 0.0
    """第三止盈价（元），清仓20%"""

    # --- 仓位 ---
    max_position: float = 0.0
    """最大仓位比例（小数），如 0.12 = 12%"""
    hold_days: int = 0
    """建议持股天数"""
    position_detail: str = ""
    """仓位计算明细: '查表x波动率折减x集中度折减x观察期折减'"""

    # --- 缠论修正 ---
    chan_mode: str = ""
    """缠论修正模式: 'bullish' / 'bearish' / 'top_divergence' / ''"""

    # --- 评分 ---
    score_total: float = 0.0
    """综合评分"""


@dataclass
class ValidationResult:
    """
    数据校验结果
    """
    errors: list = field(default_factory=list)
    """阻断性错误列表"""
    warnings: list = field(default_factory=list)
    """非阻断性警告列表"""

    @property
    def is_valid(self) -> bool:
        """是否通过校验（无阻断性错误）"""
        return len(self.errors) == 0


@dataclass
class ChanResult:
    """
    缠论分析结果（简化版）
    完整缠论引擎分析后的结构化输出
    """
    trend_type: str = ""
    """趋势类型: '上涨趋势' / '下跌趋势' / '盘整'"""
    buy_point: str = ""
    """买卖点: '一买' / '三买' / '有底背驰无精确买点' / '有买点无背驰' / '无'"""
    zhongshus: list = field(default_factory=list)
    """中枢列表"""
    has_top_divergence: bool = False
    """最近20日是否有顶背驰"""
    has_bottom_divergence: bool = False
    """最近20日是否有底背驰"""
    last_bi_direction: str = ""
    """最后一笔方向: 'up' / 'down'"""
    zhongshu_zd: Optional[float] = None
    """中枢ZD（中枢区间下沿）"""
    zhongshu_zg: Optional[float] = None
    """中枢ZG（中枢区间上沿）"""
    close_above_zg: bool = False
    """收盘价是否在ZG之上"""
    close_below_zd: bool = False
    """收盘价是否在ZD之下"""
    zhongshu_confirm: bool = False
    """中枢是否已确认（三笔回抽）"""
    score_trend: int = 0
    """趋势评分(0-4)"""
    score_bsp: int = 0
    """买卖点评分(0-5)"""
    score_zs: int = 0
    """中枢评分(0-3)"""
    score_penalty: int = 0
    """顶背驰惩罚(-5或0)"""
    score_chan_total: int = 0
    """缠论总分 = max(0, 趋势+买卖点+中枢+惩罚)"""


@dataclass
class PoolSnapshot:
    """
    池快照 - 用于中间结果持久化
    """
    pool_0: list = field(default_factory=list)
    """全量候选池 (Pool 0) — 数据源全量采集结果"""
    pool_1: list = field(default_factory=list)
    """预筛选池 (Pool 1) — 按可配置条件过滤后的结果"""
    pool_a: list = field(default_factory=list)
    """L1宽筛结果 (<=100只)"""
    pool_b: list = field(default_factory=list)
    """L2快筛结果 (<=15只)"""
    pool_t3: list = field(default_factory=list)
    """T3排除记录"""
    pool_c: list = field(default_factory=list)
    """L3评分结果 (<=5只)"""
    vetoed: list = field(default_factory=list)
    """L4否决记录"""
    final: list = field(default_factory=list)
    """最终通过标的"""
    plans: list = field(default_factory=list)
    """操作计划列表"""


# 常量: 大盘行情状态
MARKET_STRONG = "strong"
MARKET_NEUTRAL = "neutral"
MARKET_WEAK = "weak"
