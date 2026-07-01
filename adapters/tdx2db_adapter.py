"""
Tdx2db 数据源适配器 (Tdx2dbAdapter)
======================================
Layer 1: 通过 tdx2db 工具导入的通达信数据（DuckDB）提供行情/技术/财务数据。

工作流程:
  1. tdx2db init 将通达信日线数据导入 DuckDB
  2. tdx2db cron 每日增量更新数据和计算因子
  3. 本适配器连接 DuckDB，查询所需数据

使用前提:
  - 已安装通达信客户端（提供 vipdoc 日线数据目录）
  - 已执行 tdx2db init 完成全量数据导入
  - DuckDB Python 包已安装 (pip install duckdb)

配置示例 (data_sources.yaml):
  tdx2db:
    type: duckdb
    priority: 2
    db_path: "E:/tdx/tdx.db"
    tdx2db_path: "E:/tdx/tdx2db.exe"
    dayfiledir: "C:/zd_xxx/vipdoc"   # 通达信日线数据目录
"""

import os
import subprocess
import logging
from typing import Dict, List, Optional, Any
from abc import ABC

logger = logging.getLogger(__name__)

# DuckDB 可选导入
try:
    import duckdb
    HAS_DUCKDB = True
except ImportError:
    HAS_DUCKDB = False
    duckdb = None  # type: ignore


class Tdx2dbAdapter(ABC):
    """
    tdx2db 数据源适配器

    连接 tdx2db 创建的 DuckDB 数据库，查询股票行情/技术/财务数据。
    数据格式与其他适配器一致（{code: {field: value}}），供 Layer 2 使用。

    Args:
        db_path: DuckDB 数据库文件路径
        tdx2db_path: tdx2db.exe 路径（用于 init/cron 命令）
        dayfiledir: 通达信日线数据目录（用于 init 命令）
    """

    def __init__(
        self,
        db_path: str = "E:/tdx/tdx.db",
        tdx2db_path: str = "E:/tdx/tdx2db.exe",
        dayfiledir: str = "",
    ):
        self.source_name = "tdx2db"
        self.db_path = db_path
        self.tdx2db_path = tdx2db_path
        self.dayfiledir = dayfiledir
        self._conn = None

        if not HAS_DUCKDB:
            logger.warning(
                "DuckDB 未安装, tdx2db 适配器不可用。"
                "请执行: pip install duckdb"
            )

    def _get_conn(self):
        """获取 DuckDB 连接（懒加载）"""
        if not HAS_DUCKDB:
            return None
        if self._conn is None:
            try:
                self._conn = duckdb.connect(self.db_path, read_only=True)
                logger.info(f"已连接 DuckDB: {self.db_path}")
            except Exception as e:
                logger.error(f"DuckDB 连接失败: {e}")
                return None
        return self._conn

    def _query(self, sql: str, params: Optional[list] = None) -> List[dict]:
        """
        执行 SQL 查询并返回字典列表

        Args:
            sql: SQL 查询语句
            params: 查询参数

        Returns:
            查询结果列表 [{col: value, ...}]
        """
        conn = self._get_conn()
        if conn is None:
            return []
        try:
            if params:
                result = conn.execute(sql, params)
            else:
                result = conn.execute(sql)
            columns = [desc[0] for desc in result.description]
            rows = result.fetchall()
            return [dict(zip(columns, row)) for row in rows]
        except Exception as e:
            logger.warning(f"DuckDB 查询失败: {e}\nSQL: {sql}")
            return []

    def _list_tables(self) -> List[str]:
        """获取数据库中所有表名"""
        rows = self._query(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'main'"
        )
        return [r["table_name"] for r in rows]

    def _list_columns(self, table: str) -> List[str]:
        """获取指定表的所有列名"""
        rows = self._query(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'main' AND table_name = ?",
            [table],
        )
        return [r["column_name"] for r in rows]

    # ──────────────────────────────────────────────
    # 数据源初始化与维护
    # ──────────────────────────────────────────────

    def run_init(self, dayfiledir: Optional[str] = None) -> bool:
        """
        执行 tdx2db init 全量数据导入

        Args:
            dayfiledir: 通达信日线数据目录，默认使用构造时传入的值

        Returns:
            是否成功
        """
        ddir = dayfiledir or self.dayfiledir
        if not ddir:
            logger.error("未指定 dayfiledir（通达信日线数据目录）")
            return False
        if not os.path.exists(self.tdx2db_path):
            logger.error(f"tdx2db 不存在: {self.tdx2db_path}")
            return False

        cmd = [
            self.tdx2db_path,
            "init",
            "--dburi", f"duckdb://{self.db_path}",
            "--dayfiledir", ddir,
        ]
        logger.info(f"执行: {' '.join(cmd)}")
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            if result.returncode == 0:
                logger.info("tdx2db init 成功")
                return True
            else:
                logger.error(f"tdx2db init 失败: {result.stderr}")
                return False
        except subprocess.TimeoutExpired:
            logger.error("tdx2db init 超时(>600s)")
            return False
        except Exception as e:
            logger.error(f"tdx2db init 异常: {e}")
            return False

    def run_cron(self, include_min: bool = False) -> bool:
        """
        执行 tdx2db cron 增量更新

        Args:
            include_min: 是否同时导入1分钟分时数据

        Returns:
            是否成功
        """
        if not os.path.exists(self.tdx2db_path):
            logger.error(f"tdx2db 不存在: {self.tdx2db_path}")
            return False

        cmd = [
            self.tdx2db_path,
            "cron",
            "--dburi", f"duckdb://{self.db_path}",
        ]
        if include_min:
            cmd.append("--min")

        logger.info(f"执行: {' '.join(cmd)}")
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if result.returncode == 0:
                logger.info("tdx2db cron 成功")
                return True
            else:
                logger.error(f"tdx2db cron 失败: {result.stderr}")
                return False
        except subprocess.TimeoutExpired:
            logger.error("tdx2db cron 超时")
            return False
        except Exception as e:
            logger.error(f"tdx2db cron 异常: {e}")
            return False

    # ──────────────────────────────────────────────
    # 行情数据
    # ──────────────────────────────────────────────

    def fetch_quote(self, codes: List[str]) -> Dict[str, dict]:
        """
        获取行情报价（从 latest_quote 表或 stocks 最新数据）

        Args:
            codes: 股票代码列表

        Returns:
            {code: {price, change_percent, amount, ...}}
        """
        result = {}
        tables = self._list_tables()

        # 尝试多个可能的表名
        quote_tables = [t for t in tables if "quote" in t.lower() or "daily" in t.lower()]
        if not quote_tables:
            return result

        table = quote_tables[0]
        cols = self._list_columns(table)

        for code in codes:
            row = self._query(
                f"SELECT * FROM \"{table}\" WHERE code = ? ORDER BY date DESC LIMIT 1",
                [code],
            )
            if row:
                result[code] = row[0]

        return result

    def fetch_kline(
        self, codes: List[str], limit: int = 120
    ) -> Dict[str, list]:
        """
        获取K线数据（从 daily_kline 表）

        Args:
            codes: 股票代码列表
            limit: 获取天数

        Returns:
            {code: [{date, open, high, low, close, volume, amount}, ...]}
        """
        result = {}
        tables = self._list_tables()
        kline_tables = [
            t for t in tables
            if "kline" in t.lower() or "daily" in t.lower()
        ]
        if not kline_tables:
            return result

        table = kline_tables[0]
        cols = self._list_columns(table)

        for code in codes:
            rows = self._query(
                f"SELECT * FROM \"{table}\" "
                f"WHERE code = ? ORDER BY date DESC LIMIT ?",
                [code, limit],
            )
            if rows:
                # 按日期正序排列
                rows.reverse()
                result[code] = rows

        return result

    def fetch_margin(self, codes: List[str]) -> Dict[str, dict]:
        """获取融资融券数据"""
        tables = self._list_tables()
        margin_tables = [t for t in tables if "margin" in t.lower()]
        if not margin_tables:
            return {}

        result = {}
        table = margin_tables[0]
        for code in codes:
            row = self._query(
                f"SELECT * FROM \"{table}\" WHERE code = ? ORDER BY date DESC LIMIT 1",
                [code],
            )
            if row:
                result[code] = row[0]
        return result

    def fetch_finance_lrb(self, codes: List[str]) -> Dict[str, list]:
        """获取利润表"""
        tables = self._list_tables()
        fin_tables = [t for t in tables if "finance" in t.lower() or "lrb" in t.lower()]
        if not fin_tables:
            return {}

        result = {}
        table = fin_tables[0]
        for code in codes:
            rows = self._query(
                f"SELECT * FROM \"{table}\" WHERE code = ? ORDER BY date DESC LIMIT 4",
                [code],
            )
            if rows:
                result[code] = rows
        return result

    def fetch_finance_xjll(self, codes: List[str]) -> Dict[str, list]:
        """获取现金流量表"""
        tables = self._list_tables()
        xjll_tables = [t for t in tables if "xjll" in t.lower() or "cash" in t.lower()]
        if not xjll_tables:
            return {}

        result = {}
        table = xjll_tables[0]
        for code in codes:
            rows = self._query(
                f"SELECT * FROM \"{table}\" WHERE code = ? ORDER BY date DESC LIMIT 4",
                [code],
            )
            if rows:
                result[code] = rows
        return result

    # ──────────────────────────────────────────────
    # 其他方法（返回空或不支持）
    # ──────────────────────────────────────────────

    def fetch_technical(self, codes: List[str]) -> Dict[str, dict]:
        """
        获取技术指标

        tdx2db 可能通过因子计算提供，若无则从K线派生。
        返回空字典，由 Layer 2 的 K线派生函数计算。
        """
        return {}

    def fetch_fund_flow(self, codes: List[str]) -> Dict[str, dict]:
        """资金流向 - tdx2db 暂不支持"""
        return {}

    def fetch_sector_ranking(self) -> Dict[str, dict]:
        """板块排名 - tdx2db 暂不支持"""
        return {}

    def fetch_notice(self, codes: List[str]) -> Dict[str, list]:
        """公告 - tdx2db 暂不支持"""
        return {}
