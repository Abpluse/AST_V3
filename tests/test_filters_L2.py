"""
Tc5: L2快筛测试 (test_filters_L2.py)
======================================
验证 filter_pool_L2 6级优先级排除逻辑。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import config
from models import Stock
from filters import filter_pool_L2


class TestL2Filter:
    """Tc5: L2快筛测试"""

    def _make_stock(self, code="sz000977", **overrides) -> Stock:
        """构造一个默认通过L2的股票"""
        params = {
            "code": code,
            "name": "测试",
            "price": 25.0,
            "change_pct": 3.0,
            "ma5": 25.0,
            "ma10": 24.5,
            "ma20": 24.0,
            "dif": 1.5,
            "dea": 1.0,
            "macd_hist": 0.3,
            "kdj_j": 60.0,
            "rsi_6": 55.0,
            "main_net_flow": 1e8,
            "main_flow_5d": 2e8,
            "avg_amount": 1e8,
            "circ_market_cap": 5e9,
            "sector": "计算机",
            "sector_rank": 5,
            "pe_lyr": 20.0,
            "news_sentiment": "中性",
        }
        params.update(overrides)
        return Stock(**params)

    def test_tc5_1_normal_pass(self):
        """Tc5-1: L2正常通过"""
        stock = self._make_stock()
        pool_B, pool_T3 = filter_pool_L2([stock])
        assert len(pool_B) == 1, f"正常股票应通过L2: {len(pool_B)}"
        assert len(pool_T3) == 0, f"正常股票不应在T3: {len(pool_T3)}"
        assert pool_B[0].code == "sz000977"

    def test_tc5_2_limit_up_exclusion(self):
        """Tc5-2: 涨停排除(来源: B 3.3节)"""
        stock = self._make_stock(change_pct=9.5)  # >= LIMIT_UP_PCT
        pool_B, pool_T3 = filter_pool_L2([stock])
        assert len(pool_B) == 0, f"涨停股票应被排除: {len(pool_B)}"
        assert len(pool_T3) == 1, f"应有一条T3排除记录: {len(pool_T3)}"
        assert "涨停" in pool_T3[0].l4_reason

    def test_tc5_3_lhb_exclusion(self):
        """Tc5-3: 龙虎榜过热排除"""
        stock = self._make_stock(
            lhb_net_buy=4e8,      # > 3e8
            margin_day_chg=15.0,  # > 10%
        )
        pool_B, pool_T3 = filter_pool_L2([stock])
        assert len(pool_B) == 0, f"龙虎榜过热应被排除"
        assert "龙虎榜" in pool_T3[0].l4_reason

    def test_tc5_4_m14_overbought_exclusion(self):
        """Tc5-4: M14超买排除(kdj_j>110, rsi_6>85, change_pct>0)"""
        stock = self._make_stock(
            kdj_j=115.0,    # > 110
            rsi_6=90.0,     # > 85
            change_pct=1.0,  # > 0
        )
        pool_B, pool_T3 = filter_pool_L2([stock])
        assert len(pool_B) == 0, f"M14超买应被排除"
        assert "M14" in pool_T3[0].l4_reason

    def test_tc5_5_5d_outflow_exclusion(self):
        """Tc5-5: 5日主力流出排除"""
        stock = self._make_stock(
            main_flow_5d=-2e8,  # < -1e8
            main_net_flow=-5e7, # < 0 (加强条件)
        )
        pool_B, pool_T3 = filter_pool_L2([stock])
        assert len(pool_B) == 0, f"5日流出应被排除"
        assert "5日" in pool_T3[0].l4_reason

    def test_tc5_6_pe_exclusion(self):
        """Tc5-6: PE<=0 (仅记录T3, 不排除)"""
        stock = self._make_stock(pe_lyr=-5.0)
        pool_B, pool_T3 = filter_pool_L2([stock])
        # PE<=0不排除，仅记录T3
        # 按代码逻辑: pe_lyr <= 0 → return "" (不排除)
        # 所以stock应该进入pool_B
        assert len(pool_B) == 1, f"PE<=0不应排除: {len(pool_B)}"

    def test_tc5_7_pool_b_capacity(self):
        """Tc5-7: Pool_B容量上限15只"""
        stocks = [self._make_stock(code=f"sz{100000 + i:06d}") for i in range(20)]
        pool_B, pool_T3 = filter_pool_L2(stocks)
        assert len(pool_B) <= config.POOL_B_MAX, \
            f"Pool_B不应超过{config.POOL_B_MAX}只: {len(pool_B)}"
