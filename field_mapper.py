"""
字段映射器 (FieldMapper)
========================
Layer 2 核心: 将数据源原始键名映射为 Stock 统一属性名。

设计原则:
  - 配置驱动: 映射规则从 field_mapping.yaml 加载，不在代码中硬编码
  - 多候选键名: 每个 Stock 属性可配置多个候选键名，按顺序查找
  - 单位转换: 支持自定义转换器（如亿→元）
  - 优先级回退: 高优先级源优先填充，低优先级源只填空缺字段

使用示例:
  mapper = FieldMapper(FIELD_MAPPINGS, CONVERTERS)
  value = mapper.map_field("westock", "dif", {"macd.DIF": 0.85})
  # → 0.85
"""

from typing import Dict, Optional, Any
from field_mapping import FIELD_MAPPINGS, CONVERTERS


class FieldMapper:
    """
    字段映射器: 将数据源原始键名转换为 Stock 统一属性名
    """

    def __init__(
        self,
        mappings: Optional[dict] = None,
        converters: Optional[dict] = None,
    ):
        """
        Args:
            mappings: 字段映射配置字典，默认从 field_mapping.FIELD_MAPPINGS 加载
            converters: 单位转换器字典，默认从 field_mapping.CONVERTERS 加载
        """
        self._mappings = mappings or FIELD_MAPPINGS
        self._converters = converters or CONVERTERS

    def map_field(
        self,
        source_name: str,
        stock_attr: str,
        raw_data: dict,
    ) -> Optional[Any]:
        """
        从原始数据中解析指定 Stock 属性

        流程:
          1. 查找该数据源下该属性对应的候选键名列表
          2. 按顺序在 raw_data 中查找第一个非空值
          3. 找到则应用单位转换器
          4. 未找到返回 None

        Args:
            source_name: 数据源名称，如 'westock' / 'tdx'
            stock_attr: Stock 属性名，如 'dif' / 'price' / 'main_net_flow'
            raw_data: 该数据源的原始数据字典

        Returns:
            转换后的值，未找到返回 None
        """
        # 获取该数据源下该属性的映射配置
        source_mapping = self._mappings.get(source_name, {})
        attr_config = source_mapping.get(stock_attr)

        if not attr_config:
            return None

        # 获取候选键名列表
        raw_keys: list = attr_config.get("raw_keys", [])

        # 按顺序查找第一个非空值
        for key in raw_keys:
            if key in raw_data and raw_data[key] is not None:
                value = raw_data[key]

                # 应用单位转换器
                converter_name = attr_config.get("converter")
                if converter_name:
                    value = self._apply_converter(converter_name, value)

                return value

        return None

    def map_fields(
        self,
        source_name: str,
        raw_data: dict,
        stock_attrs: Optional[list] = None,
    ) -> dict:
        """
        批量映射多个字段

        Args:
            source_name: 数据源名称
            raw_data: 该数据源的原始数据字典
            stock_attrs: 需要映射的 Stock 属性列表，None 表示全部

        Returns:
            {stock_attr: value, ...} 映射结果字典
        """
        if stock_attrs is None:
            # 获取该数据源下定义的所有属性
            source_mapping = self._mappings.get(source_name, {})
            stock_attrs = list(source_mapping.keys())

        result = {}
        for attr in stock_attrs:
            value = self.map_field(source_name, attr, raw_data)
            if value is not None:
                result[attr] = value

        return result

    def _apply_converter(self, converter_name: str, value: Any) -> Any:
        """
        应用单位转换器

        Args:
            converter_name: 转换器名称，如 'yi_to_yuan'
            value: 原始值

        Returns:
            转换后的值
        """
        converter = self._converters.get(converter_name)
        if not converter:
            return value

        operation = converter.get("operation")
        factor = converter.get("factor", 1)

        if operation == "multiply":
            return value * factor
        elif operation == "divide":
            return value / factor if factor != 0 else value

        return value

    def available_attrs(self, source_name: str) -> list:
        """
        获取指定数据源可映射的所有 Stock 属性列表

        Args:
            source_name: 数据源名称

        Returns:
            属性名列表
        """
        source_mapping = self._mappings.get(source_name, {})
        return list(source_mapping.keys())
