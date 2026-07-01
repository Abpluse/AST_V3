"""
数据源管理器 (DataSourceManager)
================================
Layer 1 核心: 加载 data_sources.yaml 配置，按优先级管理各数据源适配器。

职责:
  1. 读取 data_sources.yaml 配置
  2. 按 priority 排序数据源
  3. 提供 get_adapter() 方法获取指定数据源的适配器
  4. 支持回退: 主源失败时自动使用次高优先级源

新增数据源:
  只需在 data_sources.yaml 中添加配置条目，无需修改本文件。
"""

from typing import Dict, Optional, List
from abc import ABC, abstractmethod
import logging

logger = logging.getLogger(__name__)

# 默认数据源配置（从 data_sources.yaml 加载）
# 生产环境建议从文件加载，开发阶段使用默认字典
DEFAULT_DATA_SOURCES = {
    "westock": {
        "type": "cli",
        "priority": 1,
        "batch_size": 30,
        "timeout": 30,
    },
    "westock_tool": {
        "type": "cli",
        "priority": 1,
    },
    "tdx": {
        "type": "mcp",
        "priority": 2,
    },
    "neodata": {
        "type": "mcp",
        "priority": 3,
    },
    "tdx2db": {
        "type": "duckdb",
        "priority": 2,
        "db_path": "E:/tdx/tdx.db",
        "tdx2db_path": "E:/tdx/tdx2db.exe",
    },
    "zzshare": {
        "type": "python_lib",
        "priority": 2,
        "description": "zzshare A股量化数据接口(免费/开箱即用)",
    },
    "baostock": {
        "type": "python_lib",
        "priority": 2,
        "description": "Baostock 免费证券数据(行情/财务/行业)",
    },
}


class DataSourceAdapter(ABC):
    """
    数据源适配器接口

    每个数据源实现一个子类，提供 fetch_* 方法获取原始数据。
    返回的数据格式保持该数据源原本的键名结构（由 FieldMapper 在 Layer 2 处理）。
    """

    def __init__(self, source_name: str, config: dict):
        """
        Args:
            source_name: 数据源标识，如 'westock' / 'tdx' / 'neodata'
            config: 数据源配置字典
        """
        self.source_name = source_name
        self.config = config

    @abstractmethod
    def fetch_technical(self, codes: List[str]) -> Dict[str, dict]:
        """
        获取技术指标（MACD/KDJ/RSI/MA）

        Args:
            codes: 股票代码列表

        Returns:
            {code: {指标键名: 值, ...}}
            如 {'sz000977': {'macd.DIF': 0.85, 'kdj.KDJ_J': 85.5, ...}}
        """
        ...

    @abstractmethod
    def fetch_fund_flow(self, codes: List[str]) -> Dict[str, dict]:
        """
        获取资金流向

        Args:
            codes: 股票代码列表

        Returns:
            {code: {资金字段键名: 值, ...}}
        """
        ...

    @abstractmethod
    def fetch_quote(self, codes: List[str]) -> Dict[str, dict]:
        """
        获取行情报价

        Args:
            codes: 股票代码列表

        Returns:
            {code: {行情字段键名: 值, ...}}
        """
        ...

    @abstractmethod
    def fetch_margin(self, codes: List[str]) -> Dict[str, dict]:
        """获取融资融券数据"""
        ...

    @abstractmethod
    def fetch_finance_lrb(self, codes: List[str]) -> Dict[str, list]:
        """获取利润表（近4期）"""
        ...

    @abstractmethod
    def fetch_finance_xjll(self, codes: List[str]) -> Dict[str, list]:
        """获取现金流量表（近4期）"""
        ...

    @abstractmethod
    def fetch_sector_ranking(self) -> Dict[str, dict]:
        """获取行业板块排名"""
        ...

    @abstractmethod
    def fetch_notice(self, codes: List[str]) -> Dict[str, list]:
        """获取公告列表"""
        ...

    @abstractmethod
    def fetch_kline(self, codes: List[str], limit: int = 120) -> Dict[str, list]:
        """
        获取K线数据

        Args:
            codes: 股票代码列表
            limit: 获取天数

        Returns:
            {code: [{date, open, high, low, close, volume, amount}, ...]}
        """
        ...


class DataSourceManager:
    """
    数据源管理器 - 单例

    管理所有数据源适配器实例，按优先级排序。
    提供适配器的获取、回退逻辑。
    """

    def __init__(self, data_sources_config: Optional[dict] = None):
        """
        Args:
            data_sources_config: 数据源配置字典
                                 默认为 DEFAULT_DATA_SOURCES
        """
        self._config = data_sources_config or DEFAULT_DATA_SOURCES
        self._adapters: Dict[str, DataSourceAdapter] = {}
        # 按 priority 排序的数据源名称列表
        self._priority_sources: List[str] = self._sort_by_priority()

    def _sort_by_priority(self) -> List[str]:
        """按优先级从高到低排序"""
        sources = []
        for name, cfg in sorted(
            self._config.items(),
            key=lambda x: x[1].get("priority", 99),
        ):
            sources.append(name)
        return sources

    def register_adapter(self, source_name: str, adapter: DataSourceAdapter):
        """
        注册数据源适配器

        Args:
            source_name: 数据源名称，与配置中的 key 一致
            adapter: 适配器实例
        """
        self._adapters[source_name] = adapter

    def get_adapter(self, source_name: str) -> Optional[DataSourceAdapter]:
        """
        获取指定数据源的适配器

        Args:
            source_name: 数据源名称

        Returns:
            DataSourceAdapter 实例，未注册则返回 None
        """
        return self._adapters.get(source_name)

    def get_priority_sources(self) -> List[str]:
        """
        获取按优先级排序的数据源名称列表

        Returns:
            ['westock', 'westock_tool', 'tdx', 'neodata']
        """
        return self._priority_sources.copy()

    def get_fallback_source(self, failed_source: str) -> Optional[str]:
        """
        获取失败数据源的下一个可用回退源

        Args:
            failed_source: 失败的数据源名称

        Returns:
            下一个优先级的源名称，无回退则返回 None
        """
        try:
            idx = self._priority_sources.index(failed_source)
            for next_idx in range(idx + 1, len(self._priority_sources)):
                next_source = self._priority_sources[next_idx]
                if next_source in self._adapters:
                    return next_source
        except ValueError:
            pass
        return None

    def get_source_config(self, source_name: str) -> dict:
        """
        获取指定数据源的配置

        Args:
            source_name: 数据源名称

        Returns:
            配置字典
        """
        return self._config.get(source_name, {})

    @property
    def available_sources(self) -> List[str]:
        """已注册的数据源名称列表"""
        return [s for s in self._priority_sources if s in self._adapters]

    def register_all_adapters(self):
        """
        根据配置自动注册所有可用的适配器

        遍历配置中所有数据源，根据 type 字段自动创建并注册适配器。
        目前支持:
          - duckdb: 创建 Tdx2dbAdapter

        新增数据源只需在 data_sources.yaml 中添加条目 + 在此方法中添加对应类型分支。
        """
        for source_name, cfg in self._config.items():
            source_type = cfg.get("type", "")
            if source_type == "duckdb":
                self._register_duckdb_adapter(source_name, cfg)
            elif source_type == "python_lib":
                self._register_python_lib_adapter(source_name, cfg)

    def _register_duckdb_adapter(self, source_name: str, cfg: dict):
        """注册 DuckDB 类型适配器"""
        try:
            from adapters.tdx2db_adapter import Tdx2dbAdapter
            adapter = Tdx2dbAdapter(
                db_path=cfg.get("db_path", "E:/tdx/tdx.db"),
                tdx2db_path=cfg.get("tdx2db_path", "E:/tdx/tdx2db.exe"),
                dayfiledir=cfg.get("dayfiledir", ""),
            )
            self.register_adapter(source_name, adapter)
        except ImportError as e:
            logger.warning(f"适配器 {source_name} 导入失败: {e}")
        except Exception as e:
            logger.warning(f"适配器 {source_name} 注册失败: {e}")

    def _register_python_lib_adapter(self, source_name: str, cfg: dict):
        """注册 Python 库类型适配器 (如 zzshare, baostock)"""
        try:
            # 动态导入: adapters.zzshare_adapter → ZzshareAdapter
            #           adapters.baostock_adapter → BaostockAdapter
            module_path = f"adapters.{source_name}_adapter"
            class_name = f"{source_name[0].upper() + source_name[1:]}Adapter"
            try:
                import importlib
                module = importlib.import_module(module_path)
                adapter_cls = getattr(module, class_name)
            except (ImportError, AttributeError):
                # 回退到硬编码导入
                from adapters.zzshare_adapter import ZzshareAdapter
                from adapters.baostock_adapter import BaostockAdapter

                adapter_map = {
                    "zzshare": ZzshareAdapter,
                    "baostock": BaostockAdapter,
                }
                adapter_cls = adapter_map.get(source_name)
                if adapter_cls is None:
                    logger.warning(f"未知 Python 库适配器: {source_name}")
                    return

            adapter = adapter_cls()
            self.register_adapter(source_name, adapter)
            logger.info(f"Python 库适配器 [{source_name}] 注册成功")
        except ImportError as e:
            logger.warning(f"适配器 {source_name} 导入失败: {e}")
        except Exception as e:
            logger.warning(f"适配器 {source_name} 注册失败: {e}")


# 全局数据源管理器实例
_default_manager = None


def get_data_source_manager() -> DataSourceManager:
    """
    获取全局数据源管理器（单例）

    Returns:
        DataSourceManager 实例
    """
    global _default_manager
    if _default_manager is None:
        _default_manager = DataSourceManager()
    return _default_manager


def set_data_source_manager(manager: DataSourceManager):
    """
    设置全局数据源管理器（主要用于测试注入 Mock）

    Args:
        manager: DataSourceManager 实例
    """
    global _default_manager
    _default_manager = manager
