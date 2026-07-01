"""
Tc6: L3评分测试 (test_scoring.py)
==================================
验证 score_pool_L3 9维评分 + M39 + 修正机制。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import config
from models import Stock
from scoring import (
    score_pool_L3,
    _score_sector,
    _score_macd,
    _score_kdj,
    _score_rsi,
    _score_fund,
    _calc_m39,
    _calc_weighted_score,
)


class TestL3Scoring:
    """Tc6: L3评分测试"""

    def _make_stock(self, **overrides) -> Stock:
        """构造一个用于评分的Stock"""
        params = {
            "code": "sz000977",
            "name": "测试",
            "price": 25.0,
            "change_pct": 3.0,
            "ma5": 26.0,
            "ma10": 25.0,
            "ma20": 24.0,
            "dif": 1.5,
            "dea": 1.0,
            "macd_hist": 0.3,
            "kdj_j": 100.0,       # <= trigger(105) → 15分
            "rsi_6": 55.0,         # [50,65] → 5分
            "main_net_flow": 2e8,
            "jumbo_net_flow": 1e8,
            "main_flow_5d": 10e8,  # >5e8 → 25分
            "lhb_net_buy": 1e7,
            "avg_amount": 5e8,
            "circ_market_cap": 5e9,
            "sector": "计算机",
            "sector_rank": 1,      # TOP3 → 18分
            "sector_zaf": 3.0,
            "news_sentiment": "中性",
        }
        params.update(overrides)
        return Stock(**params)

    def test_tc6_1_sector_scoring(self):
        """Tc6-1: 板块评分(15%权重)"""
        stock_high = self._make_stock(sector_rank=1, sector_zaf=3.0)
        stock_low = self._make_stock(sector_rank=20, sector_zaf=0.5)

        result_high = _score_sector(stock_high)
        result_low = _score_sector(stock_low)

        assert result_high >= result_low, \
            f"强势板块应高于弱势板块: {result_high} vs {result_low}"
        assert result_high == 18, f"TOP3板块应满分18: {result_high}"
        assert result_low == 5, f"后20%板块应5分: {result_low}"

    def test_tc6_2_macd_scoring(self):
        """Tc6-2: MACD评分(20%权重)"""
        # DIF>0, DIF>DEA, macd_hist>0 → 22
        stock_good = self._make_stock(dif=1.5, dea=1.0, macd_hist=0.3)
        # DIF<0, DIF<DEA → 3
        stock_bad = self._make_stock(dif=-2.0, dea=-1.0, macd_hist=-0.5)

        good = _score_macd(stock_good)
        bad = _score_macd(stock_bad)

        assert good == 22, f"MACD金叉有传导应22: {good}"
        assert bad == 3, f"MACD深负应3: {bad}"

    def test_tc6_3_kdj_scoring(self):
        """Tc6-3: KDJ评分(13%权重) — 自适应触发线"""
        # J=100 <= trigger(105) → 15
        stock_safe = self._make_stock(kdj_j=100.0)
        # J=120 > trigger+10 (115), dif=1.5>0, main_net_flow=2e8>0 → -5
        stock_overbought = self._make_stock(kdj_j=120.0, dif=1.5, main_net_flow=2e8)

        safe = _score_kdj(stock_safe, "neutral")
        overbought = _score_kdj(stock_overbought, "neutral")

        assert safe == 15, f"J<=触发线应15: {safe}"
        assert overbought == -5, f"J>trigger+10+资金流入应-5: {overbought}"

    def test_tc6_4_m20_limit_up_special(self):
        """Tc6-4: KDJ M20涨停特例(来源: 文件A)"""
        # J=120 > trigger+10, 涨停+DIF>0 → 15
        stock_limitup = self._make_stock(
            kdj_j=120.0,
            change_pct=9.5,
            dif=1.5,
            main_net_flow=1e8,
        )
        score = _score_kdj(stock_limitup, "neutral")
        assert score == 15, f"M20涨停特例应15: {score}"

    def test_tc6_5_rsi_scoring(self):
        """Tc6-5: RSI评分(4%权重)"""
        stock_50 = self._make_stock(rsi_6=55.0)  # [50,65] → 5
        stock_70 = self._make_stock(rsi_6=70.0)  # (65,75] → 3
        stock_high = self._make_stock(rsi_6=80.0)  # 其他 → 1

        assert _score_rsi(stock_50) == 5
        assert _score_rsi(stock_70) == 3
        assert _score_rsi(stock_high) == 1

    def test_tc6_6_fund_scoring(self):
        """Tc6-6: 资金评分(22%权重)"""
        stock_high = self._make_stock(main_flow_5d=10e8)  # >5e8 → 25
        stock_low = self._make_stock(main_flow_5d=-6e8)    # <-5e8 → 0

        assert _score_fund(stock_high) == 25
        assert _score_fund(stock_low) == 0

    def test_tc6_7_m39_level(self):
        """Tc6-7: M39六级分级结果"""
        # A+: main>0, jumbo>0, lhb>0
        stock_a_plus = self._make_stock(
            main_net_flow=2e8,
            jumbo_net_flow=1e8,
            lhb_net_buy=5e7,
        )
        # D: all negative
        stock_d = self._make_stock(
            main_net_flow=-2e8,
            jumbo_net_flow=-1e8,
            main_flow_5d=-3e8,
            lhb_net_buy=0,
        )

        level_a, base_a, adj_a = _calc_m39(stock_a_plus)
        level_d, base_d, adj_d = _calc_m39(stock_d)

        assert level_a == "A+", f"M39应为A+: {level_a}"
        assert level_d == "D", f"M39应为D: {level_d}"
        assert adj_a > adj_d, f"A+修正分应大于D: {adj_a} vs {adj_d}"

    def test_tc6_8_chan_scoring(self):
        """Tc6-8: 缠论评分(14%)"""
        stock_up = self._make_stock(kdj_j=80.0, ma5=26.0, ma20=24.0)
        stock_dn = self._make_stock(kdj_j=40.0, ma5=23.0, ma20=24.0)

        # 通过score_pool_L3测试缠论评分整合
        pool = score_pool_L3([stock_up], "neutral")
        assert len(pool) > 0
        # 上涨趋势应有分值
        assert pool[0].score_total > 0

    def test_tc6_9_m50_correction(self):
        """Tc6-9: M50修正(DIF in [-1,+1])"""
        # DIF=0.5 → M50触发 → score×0.8
        stock_m50 = self._make_stock(dif=0.5)
        # DIF=2.0 → 不触发
        stock_no_m50 = self._make_stock(dif=2.0)

        pool_m50 = score_pool_L3([stock_m50], "neutral")
        pool_no = score_pool_L3([stock_no_m50], "neutral")

        assert stock_m50.m50_triggered is True, "DIF=0.5应触发M50"
        assert stock_no_m50.m50_triggered is False, "DIF=2.0不应触发M50"

    def test_tc6_10_m51_correction(self):
        """Tc6-10: M51修正(板块跌幅<-5%)"""
        stock_m51 = self._make_stock(sector_daily_chg=-6.0)
        stock_no_m51 = self._make_stock(sector_daily_chg=-3.0)

        pool_m51 = score_pool_L3([stock_m51], "neutral")
        pool_no = score_pool_L3([stock_no_m51], "neutral")

        assert stock_m51.m51_triggered is True, "板块跌-6%应触发M51"
        assert stock_no_m51.m51_triggered is False, "板块跌-3%不应触发M51"

    def test_tc6_11_m22_correction(self):
        """Tc6-11: M22假金叉修正(来源: 文件A)"""
        # 金叉(DIF>DEA) + 3日涨幅<1% → MACD扣5分
        stock_m22 = self._make_stock(dif=1.5, dea=1.0, change_pct=0.5, change_5d=0.5)
        stock_no = self._make_stock(dif=1.5, dea=1.0, change_pct=3.0, change_5d=3.0)

        pool_m22 = score_pool_L3([stock_m22], "neutral")
        pool_no = score_pool_L3([stock_no], "neutral")

        # M22扣减后分数应更低
        assert stock_m22.score_total < stock_no.score_total, \
            f"M22扣分应降低总分: {stock_m22.score_total} vs {stock_no.score_total}"

    def test_tc6_12_pool_c_capacity(self):
        """Tc6-12: Pool_C容量上限5只"""
        stocks = [self._make_stock(code=f"sz{100000 + i:06d}") for i in range(15)]
        pool_C = score_pool_L3(stocks, "neutral")
        assert len(pool_C) <= config.POOL_C_MAX, \
            f"Pool_C不应超过{config.POOL_C_MAX}只: {len(pool_C)}"
