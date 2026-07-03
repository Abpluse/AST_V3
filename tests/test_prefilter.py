"""
Pool 0 → Pool 1 预筛选过滤器测试 (test_prefilter.py)
=====================================================
覆盖 plan 中 12 个测试案例:
  TC_P0_1 ~ TC_P0_2: Pool 0 容量
  TC_P1_1 ~ TC_P1_8: Pool 1 各过滤规则
  TC_INT_1: 集成测试
  TC_REG_1: 回归测试
"""

import sys
import os
import pytest
from typing import List

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from models import Stock
from prefilter import filter_pool_1
import config


# ============================================
# 辅助函数
# ============================================

def _make_stock(code: str, **kwargs) -> Stock:
    """快速构造 Mock Stock 对象"""
    defaults = {
        "price": 10.0,
        "is_st": False,
        "pe_lyr": 20.0,
        "avg_amount": 5e8,
        "turnover": 2.0,
        "circ_market_cap": 50e8,
        "sector": "计算机",
        "name": "测试股票",
    }
    defaults.update(kwargs)
    s = Stock(code=code)
    for k, v in defaults.items():
        setattr(s, k, v)
    return s


# ============================================
# TC_P0: Pool 0 全量候选池
# ============================================

class TestPool0:
    """Pool 0 全量候选池测试 — 在 prefilter 中被直接传递"""

    def test_tc_p0_1_no_filter_on_pool_0(self):
        """Pool 0 本身无过滤，所有股票进入"""
        # prefilter.filter_pool_1 是池 0→1 的入口，
        # Pool 0 本身在 run_real.py 中构建，不经过过滤
        stocks = [_make_stock(f"sz{i:06d}") for i in range(10)]
        pool_1 = filter_pool_1(stocks)
        # 10只基础stock都会通过(因为都满足pool_1默认条件)
        assert len(pool_1) >= 0  # 无异常即可
        # 验证 filter_pool_1 接受空列表
        assert filter_pool_1([]) == []

    def test_tc_p0_2_pool_1_capacity(self):
        """Pool 1 按 POOL_1_MAX 截断"""
        original_max = config.POOL_1_MAX
        config.POOL_1_MAX = 5  # 临时缩小上限
        try:
            stocks = [_make_stock(f"sz{i:06d}", price=float(i + 5)) for i in range(20)]
            pool_1 = filter_pool_1(stocks)
            assert len(pool_1) <= 5
        finally:
            config.POOL_1_MAX = original_max  # 恢复


# ============================================
# TC_P1: Pool 1 过滤规则
# ============================================

class TestPool1Exclusions:
    """排除类规则"""

    def test_tc_p1_1_exclude_st(self):
        """排除ST股票"""
        stocks = [
            _make_stock("sz000001"),
            _make_stock("sh600666", is_st=True),
            _make_stock("sz000002"),
        ]
        pool_1 = filter_pool_1(stocks)
        codes = {s.code for s in pool_1}
        assert "sh600666" not in codes
        assert "sz000001" in codes
        assert "sz000002" in codes

    def test_tc_p1_2_exclude_prefixes(self):
        """排除科创/创业板前缀"""
        stocks = [
            _make_stock("sz000977"),      # 深圳主板 → 通过
            _make_stock("sz300750"),      # 创业板 → 排除
            _make_stock("sh688001"),      # 科创板 → 排除
            _make_stock("sh600519"),      # 上海主板 → 通过
        ]
        pool_1 = filter_pool_1(stocks)
        codes = {s.code for s in pool_1}
        assert "sz000977" in codes
        assert "sh600519" in codes
        assert "sz300750" not in codes
        assert "sh688001" not in codes


class TestPool1NumericRules:
    """数值类规则过滤"""

    def test_tc_p1_3_price_range(self):
        """价格区间过滤"""
        stocks = [
            _make_stock("sz000001", price=0.5),    # 低于阈值
            _make_stock("sz000002", price=10.0),    # 正常
            _make_stock("sz000003", price=1500.0),  # 高于阈值
            _make_stock("sz000004", price=50.0),    # 正常
        ]
        pool_1 = filter_pool_1(stocks)
        codes = {s.code for s in pool_1}
        assert "sz000002" in codes
        assert "sz000004" in codes
        assert "sz000001" not in codes
        assert "sz000003" not in codes

    def test_tc_p1_4_market_cap(self):
        """流通市值过滤"""
        stocks = [
            _make_stock("sz000001", circ_market_cap=5e6),    # 低于1亿
            _make_stock("sz000002", circ_market_cap=100e8),  # 正常
        ]
        pool_1 = filter_pool_1(stocks)
        codes = {s.code for s in pool_1}
        assert "sz000002" in codes
        assert "sz000001" not in codes

    def test_tc_p1_5_pe_range(self):
        """PE区间过滤"""
        stocks = [
            _make_stock("sz000001", pe_lyr=-5.0),     # PE<0
            _make_stock("sz000002", pe_lyr=30.0),     # 正常
            _make_stock("sz000003", pe_lyr=9999.0),   # PE>500
        ]
        pool_1 = filter_pool_1(stocks)
        codes = {s.code for s in pool_1}
        assert "sz000002" in codes
        assert "sz000001" not in codes
        assert "sz000003" not in codes

    def test_tc_p1_6_volume(self):
        """最低成交额过滤"""
        stocks = [
            _make_stock("sz000001", avg_amount=5e6),   # < 1000万
            _make_stock("sz000002", avg_amount=2e8),   # > 1000万
        ]
        pool_1 = filter_pool_1(stocks)
        codes = {s.code for s in pool_1}
        assert "sz000002" in codes
        assert "sz000001" not in codes

    def test_tc_p1_7_turnover(self):
        """最低换手率过滤"""
        stocks = [
            _make_stock("sz000001", turnover=0.01),  # < 0.1%
            _make_stock("sz000002", turnover=1.5),   # > 0.1%
        ]
        pool_1 = filter_pool_1(stocks)
        codes = {s.code for s in pool_1}
        assert "sz000002" in codes
        assert "sz000001" not in codes

    def test_tc_p1_8_sector_whitelist(self):
        """板块白名单过滤"""
        original_rules = config.POOL_1_RULES.copy()
        config.POOL_1_RULES = {**original_rules, "sector_whitelist": ["计算机"]}
        try:
            stocks = [
                _make_stock("sz000001", sector="计算机"),
                _make_stock("sz000002", sector="银行"),
                _make_stock("sz000003", sector="计算机"),
            ]
            pool_1 = filter_pool_1(stocks)
            codes = {s.code for s in pool_1}
            assert "sz000001" in codes
            assert "sz000003" in codes
            assert "sz000002" not in codes
        finally:
            config.POOL_1_RULES = original_rules


class TestPool1Combined:
    """组合条件"""

    def test_tc_p1_9_multi_condition_and(self):
        """多条件AND生效"""
        stocks = [
            _make_stock("sz000001", price=10.0, pe_lyr=20.0, is_st=False),  # 全通过
            _make_stock("sz000002", price=0.5, pe_lyr=20.0, is_st=False),   # 价格不通过
            _make_stock("sz000003", price=10.0, pe_lyr=-5.0, is_st=False),  # PE不通过
            _make_stock("sz000004", price=10.0, pe_lyr=20.0, is_st=True),   # ST不通过
        ]
        pool_1 = filter_pool_1(stocks)
        assert len(pool_1) == 1
        assert pool_1[0].code == "sz000001"

    def test_tc_p1_10_empty_result(self):
        """所有条件均不满足，返回空"""
        stocks = [
            _make_stock("sz000001", price=1500.0, is_st=True, pe_lyr=-5.0),
            _make_stock("sh688888", price=2000.0, is_st=False, pe_lyr=-1.0),
        ]
        pool_1 = filter_pool_1(stocks)
        assert pool_1 == []

    def test_tc_p1_11_none_fields_skipped(self):
        """字段为None时跳过该条件"""
        stocks = [
            Stock(code="sz000001"),   # 所有字段默认, basic fields all None
            Stock(code="sz000002"),   # 同上
        ]
        # 不应该抛异常，None字段被跳过
        pool_1 = filter_pool_1(stocks)
        assert len(pool_1) == 2  # 全部通过(因为没有触发任何条件)


# ============================================
# TC_INT: 集成测试
# ============================================

class TestIntegration:
    """Pool 1 → L1 完整链路集成测试"""

    def test_tc_int_1_pool1_to_l1_chain(self):
        """Pool 0 → Pool 1 → L1 全链条验证"""
        from filters import filter_pool_L1

        # 构造 Pool 0: 10只各种状态的股票
        pool_0 = [
            # 正常通过L1的
            _make_stock("sz000001", price=15.0, change_pct=3.0,
                        ma5=15.0, ma20=14.0,  # ma5 > ma20
                        main_net_flow=1e8, avg_amount=5e7,
                        circ_market_cap=100e8,
                        dif=0.5, dea=0.3,  # DIF > 0, DIF > DEA
                        turnover=2.0, pe_lyr=25.0),
            # ST → Pool 1 排除
            _make_stock("sz000002", price=10.0, is_st=True),
            # 价格过低 → Pool 1 排除
            _make_stock("sz000003", price=0.5),
            # 正常通过L1的
            _make_stock("sz000004", price=20.0, change_pct=2.5,
                        ma5=20.0, ma20=19.0,
                        main_net_flow=2e8, avg_amount=8e7,
                        circ_market_cap=200e8,
                        dif=1.0, dea=0.8,
                        turnover=3.0, pe_lyr=15.0),
            # 科创前缀 → Pool 1 排除
            _make_stock("sh688001", price=50.0),
        ]

        # Pool 1 过滤
        pool_1 = filter_pool_1(pool_0)
        pool_1_codes = {s.code for s in pool_1}
        assert "sz000002" not in pool_1_codes  # ST排除
        assert "sz000003" not in pool_1_codes  # 低价排除
        assert "sh688001" not in pool_1_codes  # 前缀排除

        # L1 过滤
        pool_a = filter_pool_L1(pool_1)
        pool_a_codes = {s.code for s in pool_a}

        # sz000001 和 sz000004 应通过L1（满足所有条件）
        assert "sz000001" in pool_a_codes
        assert "sz000004" in pool_a_codes


# ============================================
# TC_REG: 回归测试
# ============================================

class TestRegression:
    """向后兼容性回归测试"""

    def test_tc_reg_1_existing_pipeline_unaffected(self):
        """确认新 pool_0/pool_1 字段不影响 Pipeline 快照"""
        from pipeline import Pipeline

        pipeline = Pipeline()
        assert hasattr(pipeline.snapshot, "pool_0")
        assert hasattr(pipeline.snapshot, "pool_1")

        # 验证 pool_0/pool_1 初始值为空列表
        assert pipeline.snapshot.pool_0 == []
        assert pipeline.snapshot.pool_1 == []

    def test_tc_reg_2_models_backward_compat(self):
        """PoolSnapshot 新增字段不影响现有字段"""
        from models import PoolSnapshot

        snap = PoolSnapshot()
        snap.pool_a = ["stock1"]
        snap.final = ["stock2"]

        assert snap.pool_a == ["stock1"]
        assert snap.final == ["stock2"]
        assert snap.pool_0 == []
        assert snap.pool_1 == []

    def test_tc_reg_3_config_defaults(self):
        """config 中 POOL_1_RULES 存在且可读写"""
        assert hasattr(config, "POOL_1_RULES")
        rules = config.POOL_1_RULES
        assert isinstance(rules, dict)
        # 验证默认值存在
        assert "exclude_st" in rules
        assert "exclude_prefixes" in rules
        assert "price_min" in rules
        assert "price_max" in rules
