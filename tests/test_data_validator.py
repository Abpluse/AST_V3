"""
Tc3: 数据校验器测试 (test_data_validator.py)
=============================================
验证 DataValidator 的校验逻辑。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from models import Stock
from data_validator import DataValidator


class TestDataValidator:
    """Tc3: DataValidator 校验测试"""

    def setup_method(self):
        self.validator = DataValidator()

    def _make_complete_stock(self) -> Stock:
        """构造一个完整的 Stock 对象"""
        return Stock(
            code="sz000977",
            name="浪潮信息",
            price=25.20,
            change_pct=3.5,
            ma5=24.80,
            ma10=24.20,
            ma20=23.50,
            dif=0.85,
            dea=0.62,
            macd_hist=0.23,
            kdj_j=79.0,
            rsi_6=55.0,
            main_net_flow=1.2e8,
            jumbo_net_flow=5e7,
            main_flow_5d=2.5e8,
            avg_amount=5.5e8,
            circ_market_cap=2e10,
            atr_14=1.5,
            sector="计算机",
            news_sentiment="利好",
        )

    def test_tc3_1_valid_stock(self):
        """Tc3-1: 正常Stock → errors为空, warnings为空"""
        stock = self._make_complete_stock()
        result = self.validator.validate(stock)
        assert len(result.errors) == 0, f"正常Stock不应有errors: {result.errors}"
        assert len(result.warnings) == 0, f"正常Stock不应有warnings: {result.warnings}"
        assert result.is_valid is True

    def test_tc3_2_price_missing_or_invalid(self):
        """Tc3-2: price缺失或<=0 → error"""
        # price缺失
        stock = self._make_complete_stock()
        stock.price = None
        result = self.validator.validate(stock)
        assert any("price" in e for e in result.errors), f"应包含price错误: {result.errors}"
        assert not result.is_valid

        # price<=0
        stock.price = 0
        result = self.validator.validate(stock)
        assert any("price" in e for e in result.errors), f"price=0时报错: {result.errors}"
        assert not result.is_valid

    def test_tc3_3_code_missing(self):
        """Tc3-3: code缺失 → error"""
        stock = self._make_complete_stock()
        stock.code = ""
        result = self.validator.validate(stock)
        assert any("code" in e for e in result.errors), f"应包含code错误: {result.errors}"

    def test_tc3_4_atr_missing_warning(self):
        """Tc3-4: atr_14缺失 → warning(不阻断)"""
        stock = self._make_complete_stock()
        stock.atr_14 = None
        result = self.validator.validate(stock)
        assert len(result.errors) == 0, f"atr缺失不应阻断: {result.errors}"
        assert any("atr_14" in w for w in result.warnings), \
            f"应包含atr_14警告: {result.warnings}"

    def test_tc3_5_abnormal_values(self):
        """Tc3-5: 异常值检测"""
        stock = self._make_complete_stock()
        stock.change_pct = 999
        stock.rsi_6 = 150
        stock.pe_lyr = -5

        result = self.validator.validate(stock)
        assert any("change_pct" in w for w in result.warnings)
        assert any("rsi_6" in w for w in result.warnings)
        assert any("pe_lyr" in w for w in result.warnings)
