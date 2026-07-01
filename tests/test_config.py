"""
Tc1: 配置常量测试 (test_config.py)
===================================
验证所有新增常量已正确加载。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import config


class TestConfigConstants:
    """Tc1: 配置常量验证"""

    def test_tc1_1_new_constants(self):
        """Tc1-1: 验证所有新增常量已加载(来源: 文件A)"""
        assert config.M22_MIN_CHANGE_3D == 1.0, \
            f"M22_MIN_CHANGE_3D 应为1.0, 实际={config.M22_MIN_CHANGE_3D}"
        assert config.M43_BAR_SHRINK == 0.80, \
            f"M43_BAR_SHRINK 应为0.80, 实际={config.M43_BAR_SHRINK}"
        assert config.SUPPORT_BUFFER == 0.02, \
            f"SUPPORT_BUFFER 应为0.02, 实际={config.SUPPORT_BUFFER}"
        assert config.STOP_LOSS_MIN_PCT == 0.03, \
            f"STOP_LOSS_MIN_PCT 应为0.03, 实际={config.STOP_LOSS_MIN_PCT}"
        assert config.STOP_LOSS_MAX_PCT == 0.10, \
            f"STOP_LOSS_MAX_PCT 应为0.10, 实际={config.STOP_LOSS_MAX_PCT}"
        assert config.M26_CASH_RESERVE == 0.10, \
            f"M26_CASH_RESERVE 应为0.10, 实际={config.M26_CASH_RESERVE}"
        assert config.SECTOR_MAX_POSITION_PCT == 0.25, \
            f"SECTOR_MAX_POSITION_PCT 应为0.25, 实际={config.SECTOR_MAX_POSITION_PCT}"

    def test_tc1_2_excluded_prefixes(self):
        """Tc1-2: 验证排除前缀合并(A+B)"""
        expected = ('688', '689', '300', '301', '302')
        assert config.EXCLUDED_PREFIXES == expected, \
            f"EXCLUDED_PREFIXES 应为{expected}, 实际={config.EXCLUDED_PREFIXES}"

    def test_tc1_3_pool_capacity(self):
        """Tc1-3: 验证池容量常量"""
        assert config.POOL_A_MAX == 100, f"POOL_A_MAX 应为100"
        assert config.POOL_B_MAX == 15, f"POOL_B_MAX 应为15"
        assert config.POOL_C_MAX == 5, f"POOL_C_MAX 应为5"

    def test_tc1_4_score_weights(self):
        """Tc1-4: 验证9维评分权重(来源: 文件B)"""
        assert config.WEIGHT_SECTOR == 0.15
        assert config.WEIGHT_MACD == 0.20
        assert config.WEIGHT_CHAN == 0.14
        # 权重总和应≈1.0
        total = (
            config.WEIGHT_SECTOR + config.WEIGHT_MACD + config.WEIGHT_KDJ
            + config.WEIGHT_RSI + config.WEIGHT_FUND + config.WEIGHT_TREND
            + config.WEIGHT_RISK + config.WEIGHT_CONC + config.WEIGHT_CHAN
        )
        assert abs(total - 1.0) < 0.001, f"权重总和应为1.0, 实际={total}"

    def test_tc1_5_m39_multiplier(self):
        """Tc1-5: 验证M39修正系数表(来源: 文件B)"""
        assert config.M39_MULTIPLIER["A+"] == 1.1
        assert config.M39_MULTIPLIER["D"] == 0.3
        assert config.M39_MULTIPLIER["A"] == 1.0
        assert config.M39_MULTIPLIER["B-"] == 0.7
        assert config.M39_MULTIPLIER["B"] == 0.8
        assert config.M39_MULTIPLIER["C"] == 0.6

    def test_tc1_6_chan_params(self):
        """Tc1-6: 验证缠论参数(来源: 文件B)"""
        assert config.CHAN_TOP_DIV_MAX_POS == 0.02
        assert config.CHAN_BEARISH_POSITION_MAP == {80: 0.06, 70: 0.04, 0: 0.02}
        assert config.CHAN_SCORE_TREND_MAX == 4
        assert config.CHAN_SCORE_BSP_MAX == 5
        assert config.CHAN_SCORE_ZS_MAX == 3
        assert config.CHAN_SCORE_PENALTY == -5
