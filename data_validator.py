"""
数据校验器 (DataValidator)
==========================
Layer 2: 对转换后的 Stock 对象进行完整性校验。

规则:
  - 必填字段缺失 → errors (阻断)
  - 可选字段缺失 / 异常值 → warnings (不阻断)
"""

from typing import Optional
from models import Stock, ValidationResult


class DataValidator:
    """
    Stock 对象数据校验器

    校验规则完全由本类定义，不依赖外部配置。
    新增校验规则只需在此添加方法。
    """

    def validate(self, stock: Stock) -> ValidationResult:
        """
        校验单个 Stock 对象的完整性

        Args:
            stock: 待校验的 Stock 对象

        Returns:
            ValidationResult: 包含 errors(阻断) 和 warnings(非阻断) 列表
        """
        errors = []
        warnings = []

        # === 必填字段检查 (阻断) ===

        # code 不能为空
        if not stock.code:
            errors.append("code缺失")

        # price 必须为正数
        if stock.price is None or stock.price <= 0:
            errors.append("price缺失或异常")

        # === 可选字段检查 (非阻断) ===

        # ATR缺失 — 止损将回退MA20
        if stock.atr_14 is None:
            warnings.append("atr_14缺失, 止损将回退MA20")

        # 均线缺失
        if stock.ma5 is None:
            warnings.append("ma5缺失")
        if stock.ma20 is None:
            warnings.append("ma20缺失, L1/L4可能受影响")

        # MACD缺失
        if stock.dif is None:
            warnings.append("dif缺失, L1/L3/L4评分可能受影响")

        # 资金流缺失
        if stock.main_net_flow is None:
            warnings.append("main_net_flow缺失, L1/L3/L4评分可能受影响")

        # 异常值检测
        if stock.change_pct is not None and abs(stock.change_pct) > 100:
            warnings.append(f"change_pct异常: {stock.change_pct}%")

        if stock.rsi_6 is not None and (stock.rsi_6 > 100 or stock.rsi_6 < 0):
            warnings.append(f"rsi_6超范围: {stock.rsi_6}")

        if stock.kdj_j is not None and (stock.kdj_j > 150 or stock.kdj_j < -50):
            warnings.append(f"kdj_j超范围: {stock.kdj_j}")

        if stock.pe_lyr is not None and stock.pe_lyr < 0:
            warnings.append(f"pe_lyr为负: {stock.pe_lyr}, 可能存在亏损")

        return ValidationResult(errors=errors, warnings=warnings)

    def validate_batch(self, stocks: list) -> list:
        """
        批量校验多个 Stock 对象

        Args:
            stocks: Stock 对象列表

        Returns:
            ValidationResult 列表，与输入顺序一致
        """
        return [self.validate(s) for s in stocks]
