"""
Baostock 数据源适配器 (BaostockAdapter)
=========================================
Layer 1: 通过 Baostock Python 库提供行情/K线/财务/行业数据。

Baostock 特性:
  - 免费, 无需 token, 数据来自交易所官方
  - query_history_k_data_plus() — 日/周/月/分钟K线 (含peTTM/pbMRQ/turn/pctChg/isST)
  - query_stock_basic() — 股票基本信息
  - query_stock_industry() — 行业分类(证监会)
  - query_profit_data() — 利润表 (净利润/epsTTM/营收)
  - query_growth_data() — 成长能力 (YOY营收/净利增长)
  - query_cash_flow_data() — 现金流量表
  - 使用 session 模式: login() → query_*() → logout()

接口覆盖:
  - fetch_kline:   高 (query_history_k_data_plus, 多频率+复权)
  - fetch_quote:   高 (K线最新行含peTTM + stock_basic + stock_industry)
  - fetch_finance_lrb: 高 (query_profit_data + growth_data 计算YOY)
  - fetch_finance_xjll: 中 (query_cash_flow_data)
  - fetch_technical: 中 (需从K线派生, 此层返回空, 由 Layer 2 计算)
  - fetch_sector_ranking / fetch_fund_flow / fetch_margin / fetch_notice: 无
"""

import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from abc import ABC

logger = logging.getLogger(__name__)

# Baostock 可选导入
try:
    import baostock as bs
    HAS_BAOSTOCK = True
except ImportError:
    HAS_BAOSTOCK = False
    bs = None  # type: ignore


class BaostockAdapter(ABC):
    """
    Baostock 数据源适配器

    通过 Baostock Python 库获取A股历史行情/财务/行业数据。
    数据格式与其他适配器一致 ({code: {field: value}})，供 Layer 2 FieldMapper 使用。

    field_mapping.yaml 字段覆盖:
      price=close, change_pct=pctChg, turnover=turn, pe_lyr=peTTM
      is_st 通过 isST 映射到 Stock.is_st
    """

    # 类级 session 管理: 多实例共享同一连接
    _class_logged_in = False
    _instance_count = 0

    def __init__(self):
        self.source_name = "baostock"
        self._logged_in = False
        BaostockAdapter._instance_count += 1
        if not HAS_BAOSTOCK:
            logger.warning(
                "Baostock 未安装, 适配器不可用。"
                "请执行: pip install baostock"
            )

    # ──────────────────────────────────────────────
    # Session 管理
    # ──────────────────────────────────────────────

    def _ensure_login(self):
        """懒登录: 首次查询时自动登录 (类级共享)"""
        if not HAS_BAOSTOCK:
            return False
        if not BaostockAdapter._class_logged_in:
            try:
                lg = bs.login()
                BaostockAdapter._class_logged_in = (lg.error_code == '0')
                self._logged_in = BaostockAdapter._class_logged_in
                if not self._logged_in:
                    logger.warning(f"Baostock 登录失败: {lg.error_msg}")
                else:
                    logger.debug("Baostock 登录成功")
            except Exception as e:
                logger.warning(f"Baostock 登录异常: {e}")
                return False
        else:
            self._logged_in = True
        return self._logged_in

    def _ensure_logout(self):
        """确保登出（仅当最后一个实例销毁时调用）"""
        if HAS_BAOSTOCK and BaostockAdapter._class_logged_in:
            try:
                bs.logout()
            except Exception:
                pass
            BaostockAdapter._class_logged_in = False
            self._logged_in = False

    def __del__(self):
        BaostockAdapter._instance_count -= 1
        if BaostockAdapter._instance_count <= 0:
            self._ensure_logout()

    # ──────────────────────────────────────────────
    # 查询辅助
    # ──────────────────────────────────────────────

    def _query_to_list(self, rs) -> List[dict]:
        """
        将 Baostock ResultData 转换为字典列表

        Args:
            rs: ResultData 对象 (含 error_code, fields, next(), get_row_data())

        Returns:
            [{field: value, ...}, ...] 所有值均为字符串
        """
        if rs.error_code != '0':
            logger.warning(f"Baostock 查询失败: {rs.error_msg}")
            return []
        result = []
        while rs.next():
            row = rs.get_row_data()
            result.append(dict(zip(rs.fields, row)))
        return result

    @staticmethod
    def _safe_float(value: Any) -> Optional[float]:
        """安全转换字符串为 float"""
        if value is None or value == '':
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _get_current_quarter() -> tuple:
        """获取当前年/季度 (用于财务数据查询)"""
        now = datetime.now()
        year = now.year
        month = now.month
        if month <= 3:
            quarter = 1
        elif month <= 6:
            quarter = 2
        elif month <= 9:
            quarter = 3
        else:
            quarter = 4
        return year, quarter

    # ──────────────────────────────────────────────
    # K线数据
    # ──────────────────────────────────────────────

    def fetch_kline(self, codes: List[str], limit: int = 120) -> Dict[str, list]:
        """
        获取日K线数据 (通过 bs.query_history_k_data_plus, 前复权)

        注意: 由于 Baostock 按日期范围查询而非按条数, 需根据 limit 推断 start_date。

        Args:
            codes: 股票代码列表 (如 ['sz000977', 'sh600519'])
            limit: 获取天数

        Returns:
            {code: [{date, open, high, low, close, volume, amount}, ...]}
            按日期正序排列 (旧→新)
        """
        if not self._ensure_login():
            return {}

        result: Dict[str, list] = {}

        for code in codes:
            try:
                bs_code = self._to_bs_code(code)
                if not bs_code:
                    continue

                # 推算起始日期: limit 个交易日前 + 缓冲
                end_date = datetime.now().strftime("%Y-%m-%d")
                # 估算约 1.4 倍自然日覆盖交易日 (limit 交易日 ≈ limit*1.4 自然日)
                buffer_days = int(limit * 1.5) + 20
                start = datetime.now() - timedelta(days=buffer_days)
                start_date = start.strftime("%Y-%m-%d")

                rs = bs.query_history_k_data_plus(
                    bs_code,
                    "date,open,high,low,close,preclose,volume,amount,adjustflag,turn,tradestatus,pctChg,peTTM,pbMRQ,isST",
                    start_date=start_date,
                    end_date=end_date,
                    frequency="d",
                    adjustflag="2",  # 前复权
                )

                rows = self._query_to_list(rs)
                if not rows:
                    continue

                # 取最后 limit 条, 按日期正序
                klines = rows[-limit:]
                kline_list = []
                for row in klines:
                    kline_list.append({
                        "date": str(row.get("date", "")),
                        "open": self._safe_float(row.get("open")),
                        "high": self._safe_float(row.get("high")),
                        "low": self._safe_float(row.get("low")),
                        "close": self._safe_float(row.get("close")),
                        "volume": self._safe_float(row.get("volume")),
                        "amount": self._safe_float(row.get("amount")),
                    })

                # 按日期正序排列
                kline_list.sort(key=lambda x: x["date"])
                result[code] = kline_list

            except Exception as e:
                logger.warning(f"Baostock kline 失败 [{code}]: {e}")
                continue

        return result

    # ──────────────────────────────────────────────
    # 行情报价 (含peTTM)
    # ──────────────────────────────────────────────

    def fetch_quote(self, codes: List[str]) -> Dict[str, dict]:
        """
        获取行情报价

        从K线获取最新一行(含peTTM/pctChg/turn/isST) + stock_basic(名称) + stock_industry(行业)。
        Baostock 的 K线已含 peTTM, 可直接填充 pe_lyr。

        Args:
            codes: 股票代码列表

        Returns:
            {code: {price, change_pct, amount, turn, pctChg, peTTM, isST, name, sector, ...}}
        """
        if not self._ensure_login():
            return {}

        result: Dict[str, dict] = {}

        for code in codes:
            try:
                bs_code = self._to_bs_code(code)
                if not bs_code:
                    continue

                # 获取最新日线 (取最近10条确保有数据)
                end_date = datetime.now().strftime("%Y-%m-%d")
                start = datetime.now() - timedelta(days=20)
                start_date = start.strftime("%Y-%m-%d")

                rs = bs.query_history_k_data_plus(
                    bs_code,
                    "date,open,high,low,close,preclose,volume,amount,turn,pctChg,peTTM,pbMRQ,isST",
                    start_date=start_date,
                    end_date=end_date,
                    frequency="d",
                    adjustflag="2",
                )

                rows = self._query_to_list(rs)
                if not rows:
                    continue

                # 取最新一条
                latest = rows[-1]
                is_st_str = latest.get("isST", "0")
                raw = {
                    "price": self._safe_float(latest.get("close")),
                    "change_percent": self._safe_float(latest.get("pctChg")),
                    "amount": self._safe_float(latest.get("amount")),
                    "volume": self._safe_float(latest.get("volume")),
                    "pctChg": self._safe_float(latest.get("pctChg")),
                    "turn": self._safe_float(latest.get("turn")),
                    "peTTM": self._safe_float(latest.get("peTTM")),
                    "close": self._safe_float(latest.get("close")),
                    "open": self._safe_float(latest.get("open")),
                    "high": self._safe_float(latest.get("high")),
                    "low": self._safe_float(latest.get("low")),
                    "isST": is_st_str == "1",
                }
                result[code] = raw

            except Exception as e:
                logger.warning(f"Baostock quote 失败 [{code}]: {e}")
                continue

        # 批量获取行业/名称
        try:
            for code in codes:
                if code not in result:
                    continue
                bs_code = self._to_bs_code(code)
                if not bs_code:
                    continue

                # 行业分类
                rs = bs.query_stock_industry(bs_code)
                rows = self._query_to_list(rs)
                if rows:
                    result[code]["sector"] = rows[0].get("industry", "")

                # 股票名称
                rs = bs.query_stock_basic(bs_code)
                rows = self._query_to_list(rs)
                if rows:
                    result[code]["name"] = rows[0].get("code_name", "")
                    result[code]["code_name"] = rows[0].get("code_name", "")
        except Exception as e:
            logger.warning(f"Baostock 行业/名称批量查询失败: {e}")

        return result

    # ──────────────────────────────────────────────
    # 利润表 (含成长能力)
    # ──────────────────────────────────────────────

    def fetch_finance_lrb(self, codes: List[str]) -> Dict[str, list]:
        """
        获取利润表数据 (近4期)

        通过 query_profit_data + query_growth_data 获取净利润、营收、YOY增长。
        注意: Baostock 的 profit_data 不含营收同比, growth_data 才含 YOY 增长。

        Args:
            codes: 股票代码列表

        Returns:
            {code: [{OperatingRevenue, NPParentCompanyOwners, revenue_growth, net_profit_growth, ...}, ...]}
        """
        if not self._ensure_login():
            return {}

        result: Dict[str, list] = {}
        current_year, current_q = self._get_current_quarter()

        for code in codes:
            try:
                bs_code = self._to_bs_code(code)
                if not bs_code:
                    continue

                records = []

                # 获取近4期利润数据 (当前季度, 前3季度)
                for q_offset in range(4):
                    q = current_q - q_offset
                    y = current_year
                    while q <= 0:
                        q += 4
                        y -= 1

                    rs = bs.query_profit_data(bs_code, year=y, quarter=q)
                    rows = self._query_to_list(rs)
                    if rows:
                        row = rows[0]
                        record = {
                            "pubDate": row.get("pubDate", ""),
                            "statDate": row.get("statDate", ""),
                            "netProfit": self._safe_float(row.get("netProfit")),
                            "epsTTM": self._safe_float(row.get("epsTTM")),
                            "roeAvg": self._safe_float(row.get("roeAvg")),
                            "npMargin": self._safe_float(row.get("npMargin")),
                            "MBRevenue": self._safe_float(row.get("MBRevenue")),
                            "totalShare": self._safe_float(row.get("totalShare")),
                        }
                        records.append(record)

                # 获取成长能力 (YOY增长)
                rs = bs.query_growth_data(bs_code, year=current_year, quarter=current_q)
                rows = self._query_to_list(rs)
                if rows:
                    growth = rows[0]
                    yoy_ni = self._safe_float(growth.get("YOYNI"))   # 营收同比
                    yoy_eps = self._safe_float(growth.get("YOYEPSBasic"))  # 净利同比
                    if records:
                        records[0]["revenue_growth"] = yoy_ni
                        records[0]["net_profit_growth"] = yoy_eps

                if records:
                    result[code] = records

            except Exception as e:
                logger.warning(f"Baostock finance_lrb 失败 [{code}]: {e}")
                continue

        return result

    # ──────────────────────────────────────────────
    # 现金流量表
    # ──────────────────────────────────────────────

    def fetch_finance_xjll(self, codes: List[str]) -> Dict[str, list]:
        """
        获取现金流量表数据

        Baostock 的 cash_flow_data 主要提供比率类指标:
          - CFOToOR: 经营现金流/营业收入
          - CFOToNP: 经营现金流/净利润
          - CFOToGr: 经营现金流/营业总收入

        Args:
            codes: 股票代码列表

        Returns:
            {code: [{OperateCashFlow, CFOToOR, CFOToGr, ...}, ...]}
        """
        if not self._ensure_login():
            return {}

        result: Dict[str, list] = {}
        current_year, current_q = self._get_current_quarter()

        for code in codes:
            try:
                bs_code = self._to_bs_code(code)
                if not bs_code:
                    continue

                records = []

                # 获取近2期现金流量数据
                for q_offset in range(2):
                    q = current_q - q_offset
                    y = current_year
                    while q <= 0:
                        q += 4
                        y -= 1

                    rs = bs.query_cash_flow_data(bs_code, year=y, quarter=q)
                    rows = self._query_to_list(rs)
                    if rows:
                        row = rows[0]
                        record = {
                            "pubDate": row.get("pubDate", ""),
                            "statDate": row.get("statDate", ""),
                            "CFOToOR": self._safe_float(row.get("CFOToOR")),
                            "CFOToNP": self._safe_float(row.get("CFOToNP")),
                            "CFOToGr": self._safe_float(row.get("CFOToGr")),
                        }
                        # 如果有 MBRevenue, 计算经营现金流 ≈ CFOToGr * MBRevenue
                        records.append(record)

                if records:
                    result[code] = records

            except Exception as e:
                logger.warning(f"Baostock finance_xjll 失败 [{code}]: {e}")
                continue

        return result

    # ──────────────────────────────────────────────
    # 技术指标 (由 Layer 2 从K线派生)
    # ──────────────────────────────────────────────

    def fetch_technical(self, codes: List[str]) -> Dict[str, dict]:
        """技术指标 - Baostock 无直接接口, 返回空 (Layer 2 从K线计算)"""
        return {}

    # ──────────────────────────────────────────────
    # 不支持的接口
    # ──────────────────────────────────────────────

    def fetch_fund_flow(self, codes: List[str]) -> Dict[str, dict]:
        """资金流向 - Baostock 暂不支持"""
        return {}

    def fetch_sector_ranking(self) -> Dict[str, dict]:
        """板块排名 - Baostock 暂不支持"""
        return {}

    def fetch_margin(self, codes: List[str]) -> Dict[str, dict]:
        """融资融券 - Baostock 暂不支持"""
        return {}

    def fetch_notice(self, codes: List[str]) -> Dict[str, list]:
        """公告 - Baostock 暂不支持"""
        return {}

    # ──────────────────────────────────────────────
    # 工具方法
    # ──────────────────────────────────────────────

    @staticmethod
    def _to_bs_code(code: str) -> Optional[str]:
        """
        转换内部代码格式为 Baostock 兼容格式

        Baostock 使用小写点号分隔: 'sz.000977', 'sh.600519'

        Args:
            code: 内部格式 'sz000977', 'sh600519' 或 '000977.SZ'

        Returns:
            Baostock 兼容格式 'sz.000977', 'sh.600519' 或 None
        """
        if not code:
            return None
        code = code.strip()

        # 如果已经是 baostock 格式, 直接返回
        if len(code) > 2 and "." in code and code[2] == '.':
            return code.lower()

        # 转换 'sz000977' → 'sz.000977'
        if len(code) >= 2:
            prefix = code[:2].lower()
            num_part = code[2:]
            if prefix in ("sz", "sh", "bj") and num_part.isdigit():
                return f"{prefix}.{num_part}"

        # 转换 '000977.SZ' → 'sz.000977'
        if "." in code:
            parts = code.split(".")
            if len(parts) == 2:
                num_part = parts[0]
                suffix = parts[1].lower()
                if suffix == "sh":
                    return f"sh.{num_part}"
                elif suffix == "sz":
                    return f"sz.{num_part}"
                elif suffix == "bj":
                    return f"bj.{num_part}"

        # 纯数字代码, 根据规则判断
        if code.startswith(("6", "5")):
            return f"sh.{code}"
        if code.startswith(("0", "3")):
            return f"sz.{code}"
        if code.startswith(("8", "4", "2", "9")):
            return f"bj.{code}"

        logger.warning(f"无法转换 Baostock 代码格式: {code}")
        return None
