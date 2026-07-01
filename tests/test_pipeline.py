"""
Tc9: 集成测试 (test_pipeline.py)
=================================
验证完整流水线、数据源回退、双入口模式。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from models import Stock
from pipeline import Pipeline
from data_transformer import DataTransformer
from field_mapper import FieldMapper


class TestPipelineIntegration:
    """Tc9: 集成测试"""

    def _make_mock_data(self) -> dict:
        """构造模拟的原始数据"""
        return {
            "westock": {
                "sz000977": {
                    "price": 25.20,
                    "change_percent": 3.5,
                    "circulating_market_cap": 200,
                    "amount": 5.5,
                    "macd.DIF": 0.85,
                    "macd.DEA": 0.62,
                    "macd.BAR": 0.23,
                    "kdj.KDJ_K": 65.0,
                    "kdj.KDJ_D": 58.0,
                    "kdj.KDJ_J": 79.0,
                    "rsi.RSI_6": 55.0,
                    "ma.MA_5": 24.80,
                    "ma.MA_10": 24.20,
                    "ma.MA_20": 23.50,
                    "MainNetFlow": 120000000,
                    "JumboNetFlow": 50000000,
                    "MainNetFlow5D": 250000000,
                    "FinanceValueDOD": 3.5,
                    "pe_lyr": 25.5,
                    "sector": "计算机",
                    "name": "浪潮信息",
                },
                "sh600519": {
                    "price": 1520.00,
                    "change_percent": 2.1,
                    "circulating_market_cap": 1500,
                    "amount": 45.0,
                    "macd.DIF": 1.25,
                    "macd.DEA": 0.95,
                    "macd.BAR": 0.30,
                    "kdj.KDJ_K": 70.0,
                    "kdj.KDJ_D": 65.0,
                    "kdj.KDJ_J": 80.0,
                    "rsi.RSI_6": 60.0,
                    "ma.MA_5": 1510.00,
                    "ma.MA_10": 1490.00,
                    "ma.MA_20": 1450.00,
                    "MainNetFlow": 350000000,
                    "JumboNetFlow": 200000000,
                    "MainNetFlow5D": 800000000,
                    "FinanceValueDOD": 0.5,
                    "pe_lyr": 30.0,
                    "sector": "食品饮料",
                    "name": "贵州茅台",
                },
            },
            "westock_tool": {},
            "tdx": {},
            "neodata": {},
        }

    def _make_mock_klines(self) -> dict:
        """构造模拟K线数据"""
        return {
            "sz000977": [
                {"date": "2026-01-01", "open": 25.0, "high": 25.5,
                 "low": 24.8, "close": 25.2, "volume": 1000000, "amount": 25200000}
                for _ in range(120)
            ],
            "sh600519": [
                {"date": "2026-01-01", "open": 1500.0, "high": 1525.0,
                 "low": 1495.0, "close": 1520.0, "volume": 500000, "amount": 760000000}
                for _ in range(120)
            ],
        }

    def test_tc9_1_full_pipeline(self):
        """Tc9-1: 完整流水线(使用Mock数据)"""
        raw_data = self._make_mock_data()
        klines = self._make_mock_klines()

        # Layer 2: 数据转换
        transformer = DataTransformer()
        stocks = transformer.transform_and_validate(raw_data)

        assert len(stocks) == 2, f"应有2只股票: {len(stocks)}"

        # Layer 3: 流水线
        pipeline = Pipeline(output_dir="/tmp/test_pipeline")
        plans = pipeline.run(
            stocks=stocks,
            market_status="neutral",
            klines_dict=klines,
            date_str="20260101",
        )

        # 验证流水线输出
        assert pipeline.snapshot.pool_a is not None, "L1应产生pool_a"
        assert pipeline.snapshot.pool_b is not None, "L2应产生pool_b"
        assert pipeline.snapshot.pool_c is not None, "L3应产生pool_c"
        assert pipeline.snapshot.final is not None, "L4应产生final_pool"

        # 操作计划类型检查
        assert isinstance(plans, list), "计划应为列表"

        if plans:
            plan = plans[0]
            assert plan.entry_low > 0, f"建仓下限应>0: {plan.entry_low}"
            assert plan.entry_high > plan.entry_low, \
                f"建仓上限{plan.entry_high}应>下限{plan.entry_low}"
            assert plan.stop_loss > 0, f"止损应>0: {plan.stop_loss}"
            assert plan.max_position > 0, f"仓位应>0: {plan.max_position}"
            assert plan.hold_days > 0, f"持股天数应>0: {plan.hold_days}"

    def test_tc9_2_data_source_fallback(self):
        """Tc9-2: 数据源回退集成测试"""
        # WeStock数据为空 → 应使用TDX回退
        # 由于TDX数据也在mock中为空，最终stock可能只有code
        raw_data = {
            "westock": {},
            "tdx": {
                "sz000977": {
                    "last": 25.20,
                    "CAST_DIF": 0.85,
                    "CAZAF": 120000000,
                },
            },
            "neodata": {},
        }

        transformer = DataTransformer()
        priority_sources = ["westock", "tdx", "neodata"]
        stocks = transformer.transform(raw_data, priority_sources)

        assert len(stocks) == 1, f"应从TDX回退获取1只: {len(stocks)}"
        stock = stocks[0]
        # TDX映射: last→price, CAST_DIF→dif, CAZAF→main_net_flow
        assert stock.price == 25.20, f"price应从TDX回退: {stock.price}"
        assert stock.dif == 0.85, f"dif应从TDX回退: {stock.dif}"
        assert stock.main_net_flow == 120000000, \
            f"main_net_flow应从TDX回退: {stock.main_net_flow}"

    def test_tc9_3_dual_mode_phase1(self):
        """Tc9-3: 双入口模式验证(Phase 1: fetch-only)"""
        import tempfile
        import json

        raw_data = self._make_mock_data()

        with tempfile.TemporaryDirectory() as tmpdir:
            pipeline = Pipeline(output_dir=tmpdir)

            # Phase 1: 仅数据转换
            raw_data_path = pipeline.run_phase1(raw_data)
            assert os.path.exists(raw_data_path), f"raw_data.json应存在: {raw_data_path}"

            # 验证JSON内容
            with open(raw_data_path, "r", encoding="utf-8") as f:
                saved_data = json.load(f)

            assert len(saved_data) > 0, "raw_data.json应有数据"
            # 验证字段完整性
            first = saved_data[0]
            assert "code" in first, "应包含code字段"
            assert "price" in first, "应包含price字段"

    def test_tc9_3_dual_mode_phase2(self):
        """Tc9-3: 双入口模式验证(Phase 2: run_pipeline)"""
        import tempfile
        import json

        raw_data = self._make_mock_data()
        klines = self._make_mock_klines()

        with tempfile.TemporaryDirectory() as tmpdir:
            pipeline = Pipeline(output_dir=tmpdir)

            # Phase 1: 写入raw_data.json
            raw_data_path = pipeline.run_phase1(raw_data)

            # Phase 2: 从raw_data.json读取并运行流水线
            plans = pipeline.run_phase2(
                raw_data_path=raw_data_path,
                market_status="neutral",
                klines_dict=klines,
                date_str="20260101",
            )

            # 验证Phase 2输出
            assert isinstance(plans, list), "Phase 2应返回操作计划列表"
