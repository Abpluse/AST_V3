"""
zzshare 数据源适配器 (ZzshareAdapter)
========================================
Layer 1: 通过 zzshare Python 库提供行情/板块/K线等数据。

zzshare 特性:
  - 免费, 开箱即用, 无需 token / API Key
  - daily() — 日K线 (OHLCV + pct_chg), 2005年至今
  - stock_basic() — 股票基础信息 (代码/名称/行业)
  - plates_* — 板块排名/列表/成分股
  - lhb_* — 龙虎榜
  - 独有数据: 涨停原因/情绪/热度/主题/AI研报

接口覆盖:
  - fetch_kline:   高 (daily 直接映射)
  - fetch_quote:   中 (daily + stock_basic, 缺市值/PE)
  - fetch_sector_ranking: 高 (plates_rank/plates_trend)
  - fetch_fund_flow: 低 (lhb_stock_history 仅龙虎榜级别)
  - fetch_technical: 中 (需通过K线派生, 此层返回空, 由 Layer 2 计算)
  - fetch_notice / fetch_margin / fetch_finance_*: 无 (返回空)
"""

import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from abc import ABC

logger = logging.getLogger(__name__)

# zzshare 可选导入
try:
    import zzshare
    HAS_ZZSHARE = True
except ImportError:
    HAS_ZZSHARE = False
    zzshare = None  # type: ignore


class ZzshareAdapter(ABC):
    """
    zzshare 数据源适配器

    通过 zzshare Python 库获取A股数据。
    数据格式与其他适配器一致 ({code: {field: value}})，供 Layer 2 FieldMapper 使用。
    """

    def __init__(self):
        self.source_name = "zzshare"
        if not HAS_ZZSHARE:
            logger.warning(
                "zzshare 未安装, 适配器不可用。"
                "请执行: pip install zzshare==0.4.5"
            )

    # ──────────────────────────────────────────────
    # K线数据
    # ──────────────────────────────────────────────

    def fetch_kline(self, codes: List[str], limit: int = 120) -> Dict[str, list]:
        """
        获取日K线数据 (通过 zzshare.daily)

        Args:
            codes: 股票代码列表 (如 ['sz000977', 'sh600519'])
            limit: 获取天数

        Returns:
            {code: [{date, open, high, low, close, volume, amount}, ...]}
            按日期正序排列 (旧→新)
        """
        if not HAS_ZZSHARE:
            logger.warning("zzshare 未安装, 跳过 fetch_kline")
            return {}

        result: Dict[str, list] = {}

        for code in codes:
            try:
                # 转换代码格式: sz000977 → 000977.SZ
                ts_code = self._to_ts_code(code)
                if not ts_code:
                    continue

                df = zzshare.daily(ts_code=ts_code, limit=limit)

                if df is None or (hasattr(df, 'empty') and df.empty):
                    logger.debug(f"zzshare daily 无数据: {code}({ts_code})")
                    continue

                kline_list = []
                for _, row in df.iterrows():
                    kline_list.append({
                        "date": str(row.get("trade_date", "")),
                        "open": float(row.get("open", 0)),
                        "high": float(row.get("high", 0)),
                        "low": float(row.get("low", 0)),
                        "close": float(row.get("close", 0)),
                        "volume": float(row.get("vol", 0)),
                        "amount": float(row.get("amount", 0)),
                    })

                # 按日期正序 (旧→新)
                kline_list.sort(key=lambda x: x["date"])
                result[code] = kline_list

            except Exception as e:
                logger.warning(f"zzshare daily 失败 [{code}]: {e}")
                continue

        return result

    # ──────────────────────────────────────────────
    # 行情报价
    # ──────────────────────────────────────────────

    def fetch_quote(self, codes: List[str]) -> Dict[str, dict]:
        """
        获取行情报价

        通过 daily() 获取最新一条K线 + stock_basic() 获取行业/名称。
        注意: zzshare 不直接提供 circ_market_cap / pe_lyr。

        Args:
            codes: 股票代码列表

        Returns:
            {code: {price, change_pct, amount, pct_chg, sector, name, ...}}
        """
        if not HAS_ZZSHARE:
            logger.warning("zzshare 未安装, 跳过 fetch_quote")
            return {}

        result: Dict[str, dict] = {}

        for code in codes:
            try:
                ts_code = self._to_ts_code(code)
                if not ts_code:
                    continue

                # 获取最新一行日线 (limit=1)
                df = zzshare.daily(ts_code=ts_code, limit=1)
                if df is None or (hasattr(df, 'empty') and df.empty):
                    continue

                row = df.iloc[0]
                raw = {
                    "price": float(row.get("close", 0)),
                    "change_percent": float(row.get("pct_chg", 0)),
                    "amount": float(row.get("amount", 0)),
                    "volume": float(row.get("vol", 0)),
                    "pct_chg": float(row.get("pct_chg", 0)),
                    "close": float(row.get("close", 0)),
                    "open": float(row.get("open", 0)),
                    "high": float(row.get("high", 0)),
                    "low": float(row.get("low", 0)),
                }
                result[code] = raw

            except Exception as e:
                logger.warning(f"zzshare quote 失败 [{code}]: {e}")
                continue

        # 批量获取行业/名称 (通过 stock_basic)
        try:
            # 获取全部股票基础信息 (过滤上市状态L)
            basic_df = zzshare.stock_basic(list_status="L")
            if basic_df is not None and hasattr(basic_df, 'empty') and not basic_df.empty:
                for code in codes:
                    if code not in result:
                        continue
                    ts_code_for_lookup = self._to_ts_code(code)
                    if not ts_code_for_lookup:
                        continue

                    match = basic_df[basic_df["ts_code"] == ts_code_for_lookup]
                    if not match.empty:
                        row = match.iloc[0]
                        name_val = str(row.get("name", ""))
                        industry_val = str(row.get("industry", ""))
                        result[code]["name"] = name_val
                        result[code]["sector"] = industry_val
        except Exception as e:
            logger.warning(f"zzshare stock_basic 批量查询失败: {e}")

        return result

    # ──────────────────────────────────────────────
    # 板块排名
    # ──────────────────────────────────────────────

    def fetch_sector_ranking(self) -> Dict[str, dict]:
        """
        获取行业板块排名

        通过 plates_rank(plate_type=14, ...) 获取申万行业板块今日排名。
        plate_type=14 对应行业板块。

        Returns:
            {行业名: {rank: int, zaf: float(5日涨幅%), daily_chg: float(今日涨幅%)}}
        """
        if not HAS_ZZSHARE:
            logger.warning("zzshare 未安装, 跳过 fetch_sector_ranking")
            return {}

        result: Dict[str, dict] = {}
        today = datetime.now().strftime("%Y%m%d")

        try:
            # 获取行业板块排名 (取前50, limit=50)
            rank_data = zzshare.plates_rank(plate_type=14, date1=today, limit=50)

            if not rank_data or not isinstance(rank_data, list):
                logger.debug(f"zzshare plates_rank 无数据")
                return {}

            for i, item in enumerate(rank_data):
                plate_name = item.get("plate_name", "")
                if not plate_name:
                    continue

                # rate 为今日涨幅(%)
                daily_chg = float(item.get("rate", 0))

                # 尝试获取5日涨幅: 当前仅提供单日排名, 5日涨幅需 plates_rank_days
                # 此处仅记录 daily_chg, zaf 通过次维数据补充
                result[plate_name] = {
                    "rank": i + 1,
                    "zaf": daily_chg,       # 暂以当日涨幅近似, 后续可通过 plates_rank_days 精确
                    "daily_chg": daily_chg,
                    "plate_code": item.get("plate_code", ""),
                    "score": item.get("score", 0),
                }

        except Exception as e:
            logger.warning(f"zzshare plates_rank 失败: {e}")

        return result

    # ──────────────────────────────────────────────
    # 资金流向 (有限覆盖: 仅龙虎榜级)
    # ──────────────────────────────────────────────

    def fetch_fund_flow(self, codes: List[str]) -> Dict[str, dict]:
        """
        获取资金流向

        zzshare 无主/大户资金流接口, 仅通过 lhb_stock_history 获取龙虎榜级数据。
        若某股票不在龙虎榜中, 返回空 dict。

        Args:
            codes: 股票代码列表

        Returns:
            {code: {lhb_net_buy: float}} 或空
        """
        if not HAS_ZZSHARE:
            logger.warning("zzshare 未安装, 跳过 fetch_fund_flow")
            return {}

        result: Dict[str, dict] = {}

        for code in codes:
            try:
                ts_code = self._to_ts_code(code)
                if not ts_code:
                    continue

                # 查询龙虎榜历史 (无trader_name时查询全部)
                raw = zzshare.lhb_stock_history(stock_code=ts_code, trader_name="")

                if raw and isinstance(raw, list):
                    for item in raw:
                        net_buy = item.get("net_buy", 0) or item.get("buy", 0) - item.get("sell", 0)
                        if net_buy:
                            result[code] = {"lhb_net_buy": float(net_buy)}
                            break
                        # 备选字段: 尝试多种可能的键名
                        for key in ["net_buy", "net_amount", "buy_amount", "净买入"]:
                            if key in item:
                                try:
                                    result[code] = {"lhb_net_buy": float(item[key])}
                                    break
                                except (ValueError, TypeError):
                                    continue

            except Exception as e:
                logger.debug(f"zzshare lhb_stock_history 失败 [{code}]: {e}")
                continue

        return result

    # ──────────────────────────────────────────────
    # 技术指标 (由 Layer 2 从K线派生)
    # ──────────────────────────────────────────────

    def fetch_technical(self, codes: List[str]) -> Dict[str, dict]:
        """
        获取技术指标

        zzshare 不直接提供 MACD/KDJ/RSI/MA 等指标。
        返回空字典, 由 Layer 2 的 data_transformer 从K线数据派生计算。
        """
        return {}

    # ──────────────────────────────────────────────
    # 不支持的接口 (返回空)
    # ──────────────────────────────────────────────

    def fetch_margin(self, codes: List[str]) -> Dict[str, dict]:
        """融资融券 - zzshare 暂不支持"""
        return {}

    def fetch_finance_lrb(self, codes: List[str]) -> Dict[str, list]:
        """利润表 - zzshare 暂不支持"""
        return {}

    def fetch_finance_xjll(self, codes: List[str]) -> Dict[str, list]:
        """现金流量表 - zzshare 暂不支持"""
        return {}

    def fetch_notice(self, codes: List[str]) -> Dict[str, list]:
        """公告 - zzshare 暂不支持"""
        return {}

    # ──────────────────────────────────────────────
    # 独有扩展方法 (zzshare 特有数据)
    # ──────────────────────────────────────────────

    def fetch_uplimit_stocks(self, date_str: str = "") -> List[dict]:
        """
        获取指定日期涨停股票列表

        Args:
            date_str: 日期 YYYYMMDD, 默认今日

        Returns:
            涨停股票列表 [{ts_code, name, ...}]
        """
        if not HAS_ZZSHARE:
            return []
        date_str = date_str or datetime.now().strftime("%Y%m%d")
        try:
            data = zzshare.uplimit_stocks(date1=date_str)
            if isinstance(data, list):
                return data
            return []
        except Exception as e:
            logger.debug(f"zzshare uplimit_stocks 失败: {e}")
            return []

    def fetch_stock_uplimit_reason(self, code: str, date_str: str = "") -> List[dict]:
        """
        查询个股涨停原因

        Args:
            code: 股票代码 (如 'sz000977')
            date_str: 日期 YYYYMMDD

        Returns:
            涨停原因列表
        """
        if not HAS_ZZSHARE:
            return []
        date_str = date_str or datetime.now().strftime("%Y%m%d")
        try:
            ts_code = self._to_ts_code(code)
            if not ts_code:
                return []
            data = zzshare.stock_uplimit_reason(stock_code=ts_code, date=date_str)
            if isinstance(data, list):
                return data
            return []
        except Exception as e:
            logger.debug(f"zzshare stock_uplimit_reason 失败 [{code}]: {e}")
            return []

    def fetch_market_sentiment(self, date1: str = "", date2: str = "") -> List[dict]:
        """
        获取市场情绪K线数据

        Args:
            date1: 起始日期 YYYYMMDD
            date2: 结束日期 YYYYMMDD

        Returns:
            情绪数据列表
        """
        if not HAS_ZZSHARE:
            return []
        today = datetime.now().strftime("%Y%m%d")
        date1 = date1 or (datetime.now() - timedelta(days=30)).strftime("%Y%m%d")
        date2 = date2 or today
        try:
            data = zzshare.market_sentiment(date1=date1, date2=date2)
            if isinstance(data, list):
                return data
            return []
        except Exception as e:
            logger.debug(f"zzshare market_sentiment 失败: {e}")
            return []

    # ──────────────────────────────────────────────
    # 工具方法
    # ──────────────────────────────────────────────

    @staticmethod
    def _to_ts_code(code: str) -> Optional[str]:
        """
        转换内部代码格式为 zzshare 兼容格式

        Args:
            code: 内部格式 'sz000977' 或 'sh600519'

        Returns:
            zzshare 兼容格式 '000977.SZ' / '600519.SH' 或 None
        """
        if not code:
            return None
        code = code.strip()

        # 代码过短无法转换
        if len(code) < 2:
            logger.warning(f"代码过短无法转换: {code}")
            return None

        # 如果已经是 ts_code 格式, 直接返回
        if "." in code and code.split(".")[-1] in ("SH", "SZ", "BJ"):
            return code.upper()

        # 转换 sz/sh/bj 前缀
        if code.lower().startswith("sz"):
            num_part = code[2:]
            if num_part and num_part.startswith(("0", "3")):
                return f"{num_part}.SZ"
        elif code.lower().startswith("sh"):
            num_part = code[2:]
            if num_part and num_part.startswith(("6", "5")):
                return f"{num_part}.SH"
        elif code.lower().startswith("bj"):
            num_part = code[2:]
            if num_part:
                return f"{num_part}.BJ"

        # 纯数字代码, 根据规则判断
        if code.startswith(("6", "5")):
            return f"{code}.SH"
        if code.startswith(("0", "3")):
            return f"{code}.SZ"
        if code.startswith(("8", "4", "2", "9")):
            return f"{code}.BJ"

        logger.warning(f"无法转换代码格式: {code}")
        return None
