"""
Tc8: 操作计划测试 (test_planner.py)
====================================
验证 generate_plans 的建仓/止损/止盈/仓位计算。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import config
from models import Stock, OperationPlan
from planner import (
    generate_plans,
    _calc_anchor_price,
    _calc_stop_loss,
    _calc_take_profit,
    _calc_position,
)


class TestPlanner:
    """Tc8: 操作计划测试"""

    def _make_stock(self, **overrides) -> Stock:
        """构造一个用于生成操作计划的Stock"""
        params = {
            "code": "sz000977",
            "name": "浪潮信息",
            "price": 25.0,
            "change_pct": 3.0,
            "ma5": 24.80,
            "ma10": 24.20,
            "ma20": 23.50,
            "dif": 1.5,
            "dea": 1.0,
            "macd_hist": 0.3,
            "kdj_j": 60.0,
            "rsi_6": 55.0,
            "main_net_flow": 1e8,
            "main_flow_5d": 2e8,
            "avg_amount": 5e8,
            "circ_market_cap": 5e9,
            "atr_14": 1.5,
            "sector": "计算机",
            "score_total": 85.0,
            "chan_dynamic_mode": "",
        }
        params.update(overrides)
        return Stock(**params)

    def test_tc8_1_entry_price(self):
        """Tc8-1: 建仓价计算"""
        # price > ma5×1.03 → anchor = ma5
        stock = self._make_stock(price=25.0, ma5=24.0)
        anchor = _calc_anchor_price(stock)
        assert anchor == 24.0, f"price>ma5×1.03 → anchor=ma5: {anchor}"
        plan_entry_low = round(anchor * 0.99, 2)
        plan_entry_high = round(anchor * 1.01, 2)
        assert plan_entry_low == 23.76, f"entry_low={plan_entry_low}"
        assert plan_entry_high == 24.24, f"entry_high={plan_entry_high}"

        # price <= ma5×1.03 → anchor = price
        stock2 = self._make_stock(price=23.0, ma5=24.0)
        anchor2 = _calc_anchor_price(stock2)
        assert anchor2 == 23.0, f"price<=ma5×1.03 → anchor=price: {anchor2}"

    def test_tc8_2_atr_stop_loss(self):
        """Tc8-2: ATR止损计算"""
        stock = self._make_stock(atr_14=1.5)
        entry_high = 24.24  # 来自Tc8-1
        klines = []
        stop_loss, pct = _calc_stop_loss(stock, entry_high, klines)

        # 方法1: ATR止损 = 24.24 - 1.5*2.0 = 21.24
        # 方法3: 硬底线 = 24.24*0.93 = 22.5432
        # 方法4: MA20兜底 = 23.50*0.96 = 22.56
        # max(21.24, 22.5432, 22.56) = 22.56
        expected_stop = max(
            entry_high - 1.5 * config.ATR_STOP_MULT,
            entry_high * config.HARD_FLOOR,
            23.50 * config.MA20_FLOOR_MULT,
        )
        assert abs(stop_loss - expected_stop) < 0.01, \
            f"止损应为{expected_stop:.2f}: {stop_loss:.2f}"

    def test_tc8_3_support_stop_loss(self):
        """Tc8-3: 支撑位止损"""
        stock = self._make_stock(atr_14=1.5)
        entry_high = 24.24
        # 模拟K线数据: 20日最低=20.0
        klines = [{"low": 20.0} for _ in range(20)]

        stop_loss, pct = _calc_stop_loss(stock, entry_high, klines)
        # 支撑位 = 20.0 * (1-0.02) = 19.6
        support = 20.0 * (1 - config.SUPPORT_BUFFER)
        assert stop_loss >= support - 0.01, \
            f"止损应>=支撑位{support:.2f}: {stop_loss:.2f}"

    def test_tc8_4_multi_layer_max(self):
        """Tc8-4: 多层止损取max(最保守)"""
        stock = self._make_stock(atr_14=1.5)
        entry_high = 24.24
        klines = [{"low": 20.0} for _ in range(20)]

        stop_loss, pct = _calc_stop_loss(stock, entry_high, klines)
        # 验证幅度在3%-10%之间
        loss_pct = (entry_high - stop_loss) / entry_high
        assert config.STOP_LOSS_MIN_PCT <= loss_pct <= config.STOP_LOSS_MAX_PCT, \
            f"止损幅度应在{config.STOP_LOSS_MIN_PCT*100}%-{config.STOP_LOSS_MAX_PCT*100}%之间: {loss_pct*100:.1f}%"

    def test_tc8_5_stop_loss_constraint(self):
        """Tc8-5: 止损幅度约束"""
        # 构造极小ATR，让止损太小(幅度<3%)
        stock = self._make_stock(atr_14=0.01)
        entry_high = 24.24
        klines = []

        stop_loss, pct = _calc_stop_loss(stock, entry_high, klines)
        loss_pct = (entry_high - stop_loss) / entry_high
        # 使用epsilon避免浮点精度问题
        assert loss_pct + 1e-10 >= config.STOP_LOSS_MIN_PCT, \
            f"止损幅度应>=3%: {loss_pct*100:.4f}%"

    def test_tc8_6_three_tier_tp(self):
        """Tc8-6: 三档止盈计算"""
        stock = self._make_stock(score_total=85.0)
        entry_high = 24.24
        tp1, tp2, tp3 = _calc_take_profit(stock, entry_high)

        # score=85 → TP_SCORE_MAP[85] = (1.10, 1.17, 1.25)
        ratio = config.get_tp_ratio_by_score(85.0)
        expected_tp1 = entry_high * ratio[0]
        expected_tp2 = entry_high * ratio[1]
        expected_tp3 = entry_high * ratio[2]

        assert abs(tp1 - expected_tp1) < 0.01, f"tp1应为{expected_tp1:.2f}: {tp1:.2f}"
        assert abs(tp2 - expected_tp2) < 0.01, f"tp2应为{expected_tp2:.2f}: {tp2:.2f}"
        assert abs(tp3 - expected_tp3) < 0.01, f"tp3应为{expected_tp3:.2f}: {tp3:.2f}"

    def test_tc8_7_position_lookup(self):
        """Tc8-7: 基础仓位查表"""
        # score=85 → POSITION_MAP[85]=0.12
        pos_high = config.get_position_by_score(85.0)
        assert pos_high == 0.12, f"score=85 仓位应12%: {pos_high}"

        # score=50 → POSITION_MAP[0]=0.03
        pos_low = config.get_position_by_score(50.0)
        assert pos_low == 0.03, f"score=50 仓位应3%: {pos_low}"

    def test_tc8_8_position_reduction(self):
        """Tc8-8: 仓位折减(波动率)"""
        # ATR%=1.5/25=6% > 3% → ×0.5
        stock = self._make_stock(price=25.0, atr_14=1.5, score_total=85.0)
        plan = OperationPlan(code="sz000977", name="测试", score_total=85.0)

        position, detail = _calc_position(stock, plan)
        # 基础: 12%, 波动率>3%: ×0.5 → 6%
        expected = 0.12 * config.VOLATILITY_MULT_HIGH
        # 单只上限12%, 6%没问题
        # 缠论模式为空, 不修正
        assert abs(position - expected) < 0.001, \
            f"波动率折减后仓位应为{expected:.4f}: {position:.4f}"
        assert "波动率" in detail, f"明细应含波动率: {detail}"

    def test_tc8_9_position_constraints(self):
        """Tc8-9: 仓位三约束(单只≤12%)"""
        # 高波动率下仓位应被约束
        stock = self._make_stock(
            price=25.0,
            atr_14=1.5,
            score_total=85.0,
            chan_dynamic_mode="",
        )
        plan = OperationPlan(code="sz000977", name="测试", score_total=85.0)
        position, detail = _calc_position(stock, plan)

        # 约束1: 单只≤12%
        assert position <= config.SINGLE_STOCK_MAX_POSITION, \
            f"单只仓位应≤{config.SINGLE_STOCK_MAX_POSITION}: {position:.4f}"

    def test_tc8_9b_chan_bearish_position(self):
        """Tc8-9b: 缠论bearish模式仓位约束"""
        stock = self._make_stock(
            score_total=85.0,
            chan_dynamic_mode="bearish",
        )
        plan = OperationPlan(code="sz000977", name="测试", score_total=85.0)
        position, detail = _calc_position(stock, plan)

        # bearish模式: score>=80 → 仓位上限6%
        max_pos = config.get_chan_bearish_position(85.0)
        assert position <= max_pos, \
            f"bearish仓位应≤{max_pos}: {position:.4f}"
