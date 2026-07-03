"""
数据转换器 (DataTransformer)
=============================
Layer 2 组装器: 协调 FieldMapper + DataValidator + 派生字段计算。

职责:
  1. 接收各数据源的原始数据 {source: {code: {key: value}}}
  2. 按数据源优先级逐个映射字段到 Stock 对象（高优先级源优先填充）
  3. 计算派生字段（如KDJ/RSI/MA从K线计算）
  4. 校验数据完整性
  5. 返回 List[Stock] 统一对象

使用示例:
  transformer = DataTransformer()
  stocks = transformer.transform({
      "westock": {"sz000977": {"macd.DIF": 0.85, ...}},
      "tdx": {"sz000977": {"last": 25.2, ...}},
  })
"""

from typing import Dict, List, Optional
from models import Stock
from field_mapper import FieldMapper
from data_validator import DataValidator
import logging

logger = logging.getLogger(__name__)


class DataTransformer:
    """
    数据转换器 - Layer 2 核心组装器
    """

    def __init__(
        self,
        field_mapper: Optional[FieldMapper] = None,
        validator: Optional[DataValidator] = None,
    ):
        """
        Args:
            field_mapper: FieldMapper 实例，默认新建
            validator: DataValidator 实例，默认新建
        """
        self.field_mapper = field_mapper or FieldMapper()
        self.validator = validator or DataValidator()

    def transform(
        self,
        raw_data_by_source: Dict[str, Dict[str, dict]],
        priority_sources: Optional[List[str]] = None,
    ) -> List[Stock]:
        """
        将各数据源原始数据转换为统一的 Stock 对象列表

        流程:
          1. 收集所有股票的 code（从各数据源原始数据中提取）
          2. 对每只股票，按数据源优先级调用 FieldMapper
          3. 高优先级源优先填充，低优先级源只填空缺字段
          4. 计算派生字段（如K线计算KDJ/RSI/MA）
          5. 校验数据完整性
          6. 返回 List[Stock]

        Args:
            raw_data_by_source: 按数据源分组的原始数据
                {source_name: {code: {key: value, ...}}, ...}
                如:
                {
                    "westock": {"sz000977": {"macd.DIF": 0.85, "price": 25.2}},
                    "tdx": {"sz000977": {"last": 25.2}},
                }
            priority_sources: 数据源优先级列表，默认使用 field_mapping 中的所有源

        Returns:
            转换后的 Stock 对象列表
        """
        if priority_sources is None:
            priority_sources = list(raw_data_by_source.keys())

        # Step 1: 收集所有股票代码
        all_codes = set()
        for source_data in raw_data_by_source.values():
            all_codes.update(source_data.keys())

        # Step 2: 逐个股票转换
        stocks = []
        for code in all_codes:
            stock = self._build_stock(
                code=code,
                raw_data_by_source=raw_data_by_source,
                priority_sources=priority_sources,
            )
            stocks.append(stock)

        return stocks

    def enrich_with_klines(
        self,
        stocks: List[Stock],
        klines_dict: Dict[str, list],
    ) -> List[Stock]:
        """
        从K线数据派生技术指标，填充Stock对象缺失的字段

        当数据源不直接提供MA/KDJ/RSI/MACD等指标时，
        从K线计算补全。同时根据换手率和成交额计算流通市值。

        Args:
            stocks: 待填充的Stock列表
            klines_dict: K线字典 {code: [{date, open, high, low, close, volume, amount}, ...]}

        Returns:
            填充后的Stock列表
        """
        filled_count = 0
        for stock in stocks:
            klines = klines_dict.get(stock.code, [])
            if not klines:
                continue

            enriched = False

            # MA系列
            if stock.ma5 is None:
                ma5 = calculate_ma_from_klines(klines, 5)
                if ma5 is not None:
                    stock.ma5 = ma5
                    stock.ma10 = calculate_ma_from_klines(klines, 10)
                    stock.ma20 = calculate_ma_from_klines(klines, 20)
                    enriched = True

            # KDJ
            if stock.kdj_k is None:
                kdj = calculate_kdj_from_klines(klines)
                if kdj:
                    stock.kdj_k = kdj.get("kdj_k")
                    stock.kdj_d = kdj.get("kdj_d")
                    stock.kdj_j = kdj.get("kdj_j")
                    enriched = True

            # RSI
            if stock.rsi_6 is None:
                rsi = calculate_rsi_from_klines(klines)
                if rsi:
                    stock.rsi_6 = rsi.get("rsi_6")
                    enriched = True

            # MACD
            if stock.dif is None:
                macd = calculate_macd_from_klines(klines)
                if macd:
                    stock.dif = macd.get("dif")
                    stock.dea = macd.get("dea")
                    stock.macd_hist = macd.get("macd_hist")
                    enriched = True

            # 流通市值 = 成交额 / 换手率(%) * 100 (元) → 转亿
            if stock.circ_market_cap is None and stock.avg_amount is not None and stock.turnover is not None and stock.turnover > 0:
                stock.circ_market_cap = (stock.avg_amount / (stock.turnover / 100)) / 1e8
                enriched = True

            if enriched:
                filled_count += 1

        logger.info(f"K线派生填充: {filled_count}/{len(stocks)} 只股票")
        return stocks

    def _build_stock(
        self,
        code: str,
        raw_data_by_source: Dict[str, Dict[str, dict]],
        priority_sources: List[str],
    ) -> Stock:
        """
        从多源原始数据构建单个 Stock 对象

        Args:
            code: 股票代码
            raw_data_by_source: 按数据源分组的原始数据
            priority_sources: 数据源优先级列表

        Returns:
            构建完成的 Stock 对象
        """
        stock = Stock(code=code)

        # 按优先级遍历数据源，高优先级先填充
        for source_name in priority_sources:
            source_data = raw_data_by_source.get(source_name, {})
            raw_data = source_data.get(code, {})

            if not raw_data:
                continue

            # 获取该数据源可映射的所有属性
            attrs = self.field_mapper.available_attrs(source_name)

            # 只映射 stock 中仍为空的属性（高优先级优先）
            for attr in attrs:
                current_value = getattr(stock, attr, None)
                if current_value is not None and current_value != "" and current_value is not False:
                    # 已有值（被更高优先级源填充），跳过
                    continue

                value = self.field_mapper.map_field(source_name, attr, raw_data)
                if value is not None:
                    setattr(stock, attr, value)

        return stock

    def transform_and_validate(
        self,
        raw_data_by_source: Dict[str, Dict[str, dict]],
        priority_sources: Optional[List[str]] = None,
    ) -> List[Stock]:
        """
        转换并校验数据

        Args:
            raw_data_by_source: 按数据源分组的原始数据
            priority_sources: 数据源优先级列表

        Returns:
            通过校验的 Stock 对象列表（失败的会被记录但继续返回）
        """
        stocks = self.transform(raw_data_by_source, priority_sources)

        # 校验每个 Stock（仅记录，不阻断）
        for stock in stocks:
            result = self.validator.validate(stock)
            stock.validation_errors = result.errors
            stock.validation_warnings = result.warnings

        return stocks


# ============================================
# K线派生字段计算（供FieldMapper无法直接映射的字段使用）
# ============================================

def calculate_kdj_from_klines(klines: List[dict], period: int = 9) -> dict:
    """
    从K线数据计算KDJ值

    Args:
        klines: K线列表 [{date, open, high, low, close, volume}, ...]
               需要至少 period 根K线
        period: KDJ周期，默认9

    Returns:
        {"kdj_k": float, "kdj_d": float, "kdj_j": float} 或空字典
    """
    if len(klines) < period:
        return {}

    # 取最近 period 根K线
    recent = klines[-period:]

    highs = [k["high"] for k in recent]
    lows = [k["low"] for k in recent]
    closes = [k["close"] for k in recent]

    highest_high = max(highs)
    lowest_low = min(lows)
    current_close = closes[-1]

    # RSV = (收盘价 - 最低价) / (最高价 - 最低价) * 100
    if highest_high == lowest_low:
        rsv = 50.0  # 分母为0时取中间值
    else:
        rsv = (current_close - lowest_low) / (highest_high - lowest_low) * 100

    # K = 2/3 × 前K值 + 1/3 × RSV（首次使用50初始化）
    k_value = 50.0
    d_value = 50.0

    # 简化计算: 使用完整KDJ公式迭代
    for i in range(len(closes)):
        if i < period - 1:
            continue
        window_high = max(highs[i - period + 1:i + 1])
        window_low = min(lows[i - period + 1:i + 1])
        if window_high == window_low:
            rsv_i = 50.0
        else:
            rsv_i = (closes[i] - window_low) / (window_high - window_low) * 100
        k_value = 2 / 3 * k_value + 1 / 3 * rsv_i
        d_value = 2 / 3 * d_value + 1 / 3 * k_value

    j_value = 3 * k_value - 2 * d_value

    return {
        "kdj_k": round(k_value, 2),
        "kdj_d": round(d_value, 2),
        "kdj_j": round(j_value, 2),
    }


def calculate_rsi_from_klines(klines: List[dict], period: int = 6) -> dict:
    """
    从K线数据计算RSI值

    Args:
        klines: K线列表 [{date, open, high, low, close, volume}, ...]
        period: RSI周期，默认6

    Returns:
        {"rsi_6": float} 或空字典
    """
    if len(klines) < period + 1:
        return {}

    closes = [k["close"] for k in klines]

    gains = []
    losses = []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gains.append(diff)
            losses.append(0)
        else:
            gains.append(0)
            losses.append(abs(diff))

    if len(gains) < period:
        return {}

    recent_gains = gains[-period:]
    recent_losses = losses[-period:]

    avg_gain = sum(recent_gains) / period
    avg_loss = sum(recent_losses) / period

    if avg_loss == 0:
        rsi = 100.0
    else:
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))

    return {"rsi_6": round(rsi, 2)}


def calculate_ma_from_klines(klines: List[dict], period: int = 5) -> float:
    """
    从K线数据计算移动平均线

    Args:
        klines: K线列表 [{date, open, high, low, close, volume}, ...]
        period: MA周期，如5/10/20

    Returns:
        MA值，数据不足返回 None
    """
    if len(klines) < period:
        return None

    closes = [k["close"] for k in klines[-period:]]
    return sum(closes) / period


def calculate_atr_from_klines(klines: List[dict], period: int = 14) -> float:
    """
    从K线数据计算ATR(平均真实波幅)

    ATR公式:
      TR = max(H-L, |H-Cprev|, |L-Cprev|)
      ATR = TR.rolling(period).mean()

    Args:
        klines: K线列表 [{date, open, high, low, close, volume}, ...]
        period: ATR周期，默认14

    Returns:
        ATR值，数据不足返回 None
    """
    if len(klines) < period + 1:
        return None

    tr_values = []
    for i in range(1, len(klines)):
        high = klines[i]["high"]
        low = klines[i]["low"]
        prev_close = klines[i - 1]["close"]

        tr = max(
            high - low,
            abs(high - prev_close),
            abs(low - prev_close),
        )
        tr_values.append(tr)

    if len(tr_values) < period:
        return None

    atr = sum(tr_values[-period:]) / period
    return round(atr, 2)


def calculate_macd_from_klines(klines: List[dict], fast: int = 12, slow: int = 26, signal: int = 9) -> dict:
    """
    从K线数据计算MACD值 (DIF/DEA/MACD柱)

    使用EMA递推算法:
      EMA_fast = 2/(fast+1) × close + (1-2/(fast+1)) × EMA_fast_prev
      DIF = EMA_fast - EMA_slow
      DEA = EMA_signal(DIF)
      MACD柱 = 2 × (DIF - DEA)

    Args:
        klines: K线列表 [{date, open, high, low, close, volume}, ...]
                至少需要 slow+signal 根K线
        fast: 快线周期，默认12
        slow: 慢线周期，默认26
        signal: 信号线周期，默认9

    Returns:
        {"dif": float, "dea": float, "macd_hist": float} 或空字典
    """
    if len(klines) < slow + signal:
        return {}

    closes = [k["close"] for k in klines]

    def _ema(data: List[float], period: int) -> List[float]:
        """递推EMA计算"""
        result = [data[0]]
        k = 2.0 / (period + 1)
        for i in range(1, len(data)):
            result.append(data[i] * k + result[-1] * (1 - k))
        return result

    ema_fast_arr = _ema(closes, fast)
    ema_slow_arr = _ema(closes, slow)

    dif_arr = [ema_fast_arr[i] - ema_slow_arr[i] for i in range(len(closes))]
    dea_arr = _ema(dif_arr, signal)

    dif = dif_arr[-1]
    dea = dea_arr[-1]
    macd_hist = 2.0 * (dif - dea)

    return {
        "dif": round(dif, 4),
        "dea": round(dea, 4),
        "macd_hist": round(macd_hist, 4),
    }
