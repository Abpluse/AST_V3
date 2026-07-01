#!/usr/bin/env python3
"""
选股系统入口 (run.py)
======================
双入口模式 (来源: 文件B):
  模式A: python run.py                   → 全套CLI输出+日志
  模式B: python run.py --fetch-only      → 仅数据获取 → raw_data.json

使用示例:
  # 模式A (AI上下文 ~12K tokens)
  python run.py

  # 模式B (本地零token)
  python run.py --fetch-only
  python pipeline.py --phase2 raw_data.json
"""

import argparse
import json
import sys
import logging
from datetime import datetime
from typing import List

from models import Stock
from pipeline import Pipeline, main as pipeline_main

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="A股量化选股系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
模式A (AI上下文):
  python run.py                          # 全套CLI输出+日志

模式B (本地零token):
  python run.py --fetch-only             # 仅数据获取
  python pipeline.py --phase2 raw_data.json  # 执行选股流水线
        """,
    )
    parser.add_argument(
        "--fetch-only",
        action="store_true",
        help="模式B: 仅数据获取，输出raw_data.json后退出",
    )
    parser.add_argument(
        "--market-status",
        choices=["strong", "neutral", "weak"],
        default="neutral",
        help="大盘行情状态 (默认: neutral)",
    )
    parser.add_argument(
        "-o", "--output-dir",
        default="outputs",
        help="输出目录 (默认: outputs)",
    )
    parser.add_argument(
        "--date",
        default="",
        help="日期字符串 (默认: 今日)",
    )
    return parser.parse_args()


def main():
    """主入口"""
    args = parse_args()
    date_str = args.date or datetime.now().strftime("%Y%m%d")

    # ============================================
    # Layer 1: 数据获取 (阶段1)
    # ============================================
    logger.info("=" * 50)
    logger.info("Layer 1: 数据获取")
    logger.info("=" * 50)

    # 调用数据源适配器获取原始数据
    # 生产环境使用真实数据源，开发环境使用Mock
    raw_data_by_source = _get_mock_raw_data()

    # 模式B: --fetch-only 模式下仅输出 raw_data.json
    if args.fetch_only:
        pipeline = Pipeline(output_dir=args.output_dir)
        raw_data_path = pipeline.run_phase1(raw_data_by_source)
        print(f"\nPhase 1 完成: {raw_data_path}")
        print("请执行: pipeline.py --phase2 raw_data.json")
        sys.exit(0)

    # ============================================
    # Layer 2: 数据转换
    # ============================================
    logger.info("=" * 50)
    logger.info("Layer 2: 数据转换")
    logger.info("=" * 50)

    from data_transformer import DataTransformer
    from data_source_manager import get_data_source_manager

    manager = get_data_source_manager()
    priority_sources = manager.get_priority_sources()

    transformer = DataTransformer()
    stocks = transformer.transform(raw_data_by_source, priority_sources)
    logger.info(f"数据转换完成: {len(stocks)} 只股票")

    # ============================================
    # Layer 3: 业务逻辑流水线
    # ============================================
    logger.info("=" * 50)
    logger.info("Layer 3: 业务逻辑流水线")
    logger.info("=" * 50)

    # 获取K线数据（用于缠论评分）
    westock_data = raw_data_by_source.get("westock", {})
    klines = _get_mock_klines(westock_data)

    # 执行流水线
    pipeline = Pipeline(output_dir=args.output_dir)
    plans = pipeline.run(stocks, args.market_status, klines, date_str)

    # ============================================
    # 输出摘要
    # ============================================
    _print_summary(pipeline.snapshot, plans)

    return plans


def _get_mock_raw_data() -> dict:
    """
    获取Mock原始数据（开发/测试用）

    生产环境将替换为真实数据源调用:
      westock: westock-data CLI
      tdx: tdx_quotes / tdx_api_data MCP
      neodata: neodata-financial-search MCP

    Returns:
        {source_name: {code: {key: value}}}
    """
    return {
        "westock": {
            "sz000977": {
                "price": 25.20,
                "change_percent": 3.5,
                "circulating_market_cap": 200,  # 亿
                "amount": 5.5,  # 亿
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
                "MainNetFlow": 120000000,  # 1.2亿
                "JumboNetFlow": 50000000,
                "MainNetFlow5D": 250000000,
                "FinanceValueDOD": 3.5,
                "pe_lyr": 25.5,
                "sector": "计算机",
                "name": "浪潮信息",
            },
            "sz300750": {
                "price": 180.50,
                "change_percent": -1.2,
                "circulating_market_cap": 800,
                "amount": 20.0,
                "macd.DIF": -0.35,
                "macd.DEA": -0.20,
                "macd.BAR": -0.15,
                "kdj.KDJ_K": 45.0,
                "kdj.KDJ_D": 50.0,
                "kdj.KDJ_J": 35.0,
                "rsi.RSI_6": 40.0,
                "ma.MA_5": 182.00,
                "ma.MA_10": 185.00,
                "ma.MA_20": 178.00,
                "MainNetFlow": -30000000,
                "JumboNetFlow": 10000000,
                "MainNetFlow5D": -50000000,
                "FinanceValueDOD": -1.5,
                "pe_lyr": 35.0,
                "sector": "电力设备",
                "name": "宁德时代",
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
            "sh600036": {
                "price": 35.80,
                "change_percent": 0.8,
                "circulating_market_cap": 500,
                "amount": 8.0,
                "macd.DIF": 0.45,
                "macd.DEA": 0.38,
                "macd.BAR": 0.07,
                "kdj.KDJ_K": 55.0,
                "kdj.KDJ_D": 52.0,
                "kdj.KDJ_J": 61.0,
                "rsi.RSI_6": 52.0,
                "ma.MA_5": 35.20,
                "ma.MA_10": 34.80,
                "ma.MA_20": 34.00,
                "MainNetFlow": 80000000,
                "JumboNetFlow": 30000000,
                "MainNetFlow5D": 150000000,
                "FinanceValueDOD": 2.0,
                "pe_lyr": 8.5,
                "sector": "银行",
                "name": "招商银行",
            },
        },
        "westock_tool": {
            "strategies": {
                "macd_golden": ["sz000977", "sh600519", "sh600036"],
                "ma_long": ["sz000977", "sh600519"],
                "major_force": ["sz000977", "sh600519", "sh600036"],
            },
        },
        "tdx": {},
        "neodata": {},
    }


def _get_mock_klines(source_data: dict) -> dict:
    """
    生成Mock K线数据

    Args:
        source_data: 数据源原始数据

    Returns:
        {code: [{date, open, high, low, close, volume}, ...]}
    """
    import random
    klines = {}
    for code in source_data:
        data = source_data[code]
        base_price = data.get("price", 100)
        kline_list = []
        for i in range(120):
            daily_open = base_price * (1 + random.uniform(-0.03, 0.03))
            daily_high = daily_open * (1 + random.uniform(0, 0.02))
            daily_low = daily_open * (1 - random.uniform(0, 0.02))
            daily_close = daily_open * (1 + random.uniform(-0.02, 0.02))
            daily_volume = random.randint(1000000, 10000000)

            # 从2026-01-01开始
            from datetime import timedelta
            date = datetime(2026, 1, 1) + timedelta(days=i)

            kline_list.append({
                "date": date.strftime("%Y-%m-%d"),
                "open": round(daily_open, 2),
                "high": round(daily_high, 2),
                "low": round(daily_low, 2),
                "close": round(daily_close, 2),
                "volume": daily_volume,
                "amount": round(daily_volume * daily_close, 0),
            })
        klines[code] = kline_list
    return klines


def _print_summary(snapshot, plans):
    """打印最终摘要"""
    print("\n" + "=" * 60)
    print("选股结果摘要")
    print("=" * 60)
    print(f"  L1宽筛通过: {len(snapshot.pool_a)} 只")
    print(f"  L2快筛通过: {len(snapshot.pool_b)} 只 (排除: {len(snapshot.pool_t3)} 只)")
    print(f"  L3精选:    {len(snapshot.pool_c)} 只")
    print(f"  L4最终通过: {len(snapshot.final)} 只 (否决: {len(snapshot.vetoed)} 只)")
    print(f"  操作计划:   {len(plans)} 只")
    print(f"  报告输出:   outputs/daily/{datetime.now().strftime('%Y%m%d')}/")
    print("=" * 60)


if __name__ == "__main__":
    main()
