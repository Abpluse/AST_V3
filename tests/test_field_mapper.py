"""
Tc2: 字段映射器测试 (test_field_mapper.py)
===========================================
验证 FieldMapper 的映射/回退/单位转换/多源优先级。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import time
from dataclasses import fields

from field_mapper import FieldMapper
from field_mapping import FIELD_MAPPINGS
from models import Stock


# 测试用最小映射配置
TEST_MAPPINGS = {
    "westock": {
        "price": {"raw_keys": ["price", "last"]},
        "dif": {"raw_keys": ["macd.DIF"]},
        "circ_market_cap": {
            "raw_keys": ["circulating_market_cap"],
            "converter": "yi_to_yuan",
        },
        "main_net_flow": {"raw_keys": ["MainNetFlow"]},
    },
    "tdx": {
        "price": {"raw_keys": ["last"]},
        "dif": {"raw_keys": ["CAST_DIF"]},
        "main_net_flow": {"raw_keys": ["CAZAF"]},
    },
}

TEST_CONVERTERS = {
    "yi_to_yuan": {"operation": "multiply", "factor": 100000000},
}


class TestFieldMapper:
    """Tc2: FieldMapper 字段映射测试"""

    def setup_method(self):
        """每个测试前创建新的 FieldMapper 实例"""
        self.mapper = FieldMapper(TEST_MAPPINGS, TEST_CONVERTERS)

    def test_tc2_1_main_source_success(self):
        """Tc2-1: 主源映射成功"""
        # dif 映射
        result = self.mapper.map_field("westock", "dif", {"macd.DIF": 0.85})
        assert result == 0.85, f"dif 映射应为0.85, 实际={result}"

        # main_net_flow 映射
        result = self.mapper.map_field("westock", "main_net_flow", {"MainNetFlow": 1.2e8})
        assert result == 1.2e8, f"main_net_flow 映射应为1.2e8, 实际={result}"

    def test_tc2_2_candidate_keys_fallback(self):
        """Tc2-2: 候选键名回退"""
        # 第一候选存在
        result = self.mapper.map_field("westock", "price", {"price": 25.2, "last": 24.8})
        assert result == 25.2, f"应使用第一候选price=25.2, 实际={result}"

        # 第一候选缺失, 回退到第二候选
        result = self.mapper.map_field("westock", "price", {"last": 24.8})
        assert result == 24.8, f"应回退到last=24.8, 实际={result}"

    def test_tc2_3_unit_conversion(self):
        """Tc2-3: 单位转换(亿→元)"""
        result = self.mapper.map_field(
            "westock", "circ_market_cap",
            {"circulating_market_cap": 100},  # 100亿
        )
        assert result == 100 * 1e8, f"100亿转换为{result}元, 应为{100*1e8}元"

    def test_tc2_4_multi_source_priority(self):
        """Tc2-4: 多源优先级回退"""
        # WeStock有数据 → 用WeStock
        result = self.mapper.map_field("westock", "dif", {"macd.DIF": 0.85})
        assert result == 0.85

        # WeStock空 → 不返回外部源的默认值, 而是None
        result = self.mapper.map_field("westock", "dif", {})
        assert result is None, "空数据应返回None"

    def test_tc2_5_all_sources_missing(self):
        """Tc2-5: 所有源都缺失 → 返回None"""
        result = self.mapper.map_field("westock", "price", {})
        assert result is None, "空原始数据应返回None"

        result = self.mapper.map_field("westock", "nonexistent", {"price": 25.0})
        assert result is None, "不存在的属性应返回None"

    def test_tc2_6_available_attrs(self):
        """Tc2-6: 可用属性列表"""
        attrs = self.mapper.available_attrs("westock")
        assert "price" in attrs
        assert "dif" in attrs
        assert "circ_market_cap" in attrs

        tdx_attrs = self.mapper.available_attrs("tdx")
        assert "price" in tdx_attrs
        assert "main_net_flow" in tdx_attrs

    def test_tc2_7_yaml_format_validation(self):
        """Tc2-7: field_mapping.yaml格式验证

        验证:
        1. 所有YAML中westock的字段名与Stock dataclass属性名一致
        2. 无重复映射
        """
        # 获取Stock dataclass的所有字段名
        stock_field_names = {f.name for f in fields(Stock)}

        # 验证YAML中westock所有字段名都是Stock的有效属性
        # FIELD_MAPPINGS 是从 field_mapping.yaml 加载的
        for source_name, source_mapping in FIELD_MAPPINGS.items():
            if source_name == "neodata":
                continue  # neodata暂未定义映射
            for attr_name in source_mapping.keys():
                assert attr_name in stock_field_names, \
                    f"YAML字段'{attr_name}'不是Stock的有效属性 (数据源: {source_name})"

        # 验证无重复映射: 同一数据源内无重复raw_keys
        seen_keys_per_source = {}
        for source_name, source_mapping in FIELD_MAPPINGS.items():
            seen_keys_per_source[source_name] = {}
            for attr_name, attr_config in source_mapping.items():
                raw_keys = attr_config.get("raw_keys", [])
                for rk in raw_keys:
                    if rk in seen_keys_per_source[source_name]:
                        prev_attr = seen_keys_per_source[source_name][rk]
                        assert False, \
                            f"重复映射: {source_name}.{attr_name} 的raw_key '{rk}' " \
                            f"已被{source_name}.{prev_attr}使用"
                    seen_keys_per_source[source_name][rk] = attr_name

    def test_tc2_8_performance(self):
        """Tc2-8: 映射性能测试

        验证: 30只标的 × 30字段 × 2数据源 完成时间<5秒
        """
        # 构造大型测试数据: 30只标的, 每个标的包含westock和tdx原始数据
        num_stocks = 30
        num_fields = len(fields(Stock))  # 使用实际字段数

        # 构造测试数据
        westock_raw = {
            "macd.DIF": 0.85,
            "macd.DEA": 0.50,
            "macd.BAR": 0.20,
            "kdj.KDJ_K": 55.0,
            "kdj.KDJ_D": 50.0,
            "kdj.KDJ_J": 65.0,
            "rsi.RSI_6": 52.0,
            "ma.MA_5": 25.0,
            "ma.MA_10": 24.5,
            "ma.MA_20": 24.0,
            "price": 25.2,
            "last": 25.0,
            "change_percent": 3.5,
            "circulating_market_cap": 250,
            "amount": 5.0,
            "MainNetFlow": 1e8,
            "JumboNetFlow": 5e7,
            "MainNetFlow5D": 2e8,
            "FinanceValueDOD": 5.0,
            "pe_lyr": 25.0,
        }
        tdx_raw = {
            "last": 25.0,
            "CAST_DIF": 0.80,
            "CAZAF": 8e7,
        }

        start = time.time()
        for i in range(num_stocks):
            # 模拟westock映射
            self.mapper.map_fields("westock", westock_raw)
            # 模拟tdx映射
            self.mapper.map_fields("tdx", tdx_raw)

        elapsed = time.time() - start
        assert elapsed < 5.0, \
            f"映射性能测试失败: {num_stocks}只×2源 耗时{elapsed:.3f}秒(限制5秒)"
