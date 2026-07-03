"""
流水线引擎 (pipeline.py)
========================
Layer 3 核心编排器: 将 L1 → L2 → K线 → L3 → L4 → 操作计划 → 报告 串接为完整流程。

双入口模式 (来源: 文件B):
  - 模式A: run.py → 全套CLI输出+日志 (~12K tokens)
  - 模式B: run.py --fetch-only → raw_data.json → run_pipeline.py
"""

import json
import os
import logging
from typing import List, Optional, Dict
from models import Stock, OperationPlan, PoolSnapshot
from filters import filter_pool_L1, filter_pool_L2
from prefilter import filter_pool_1
from scoring import score_pool_L3
from veto import apply_L4_vetoes
from planner import generate_plans
from report import generate_reports

logger = logging.getLogger(__name__)


class Pipeline:
    """
    选股流水线引擎

    使用示例:
      pipeline = Pipeline()
      plans = pipeline.run(stocks)
    """

    def __init__(self, output_dir: str = "outputs"):
        """
        Args:
            output_dir: 报告输出目录
        """
        self.output_dir = output_dir
        self.snapshot = PoolSnapshot()

    def run(
        self,
        stocks: List[Stock],
        market_status: str = "neutral",
        klines_dict: Optional[Dict[str, list]] = None,
        date_str: str = "",
    ) -> List[OperationPlan]:
        """
        执行完整选股流水线

        Args:
            stocks: 数据转换后的 Stock 统一对象列表
            market_status: 大盘行情状态
            klines_dict: K线字典 {code: [K线列表]}
            date_str: 日期字符串

        Returns:
            操作计划列表
        """
        if not stocks:
            logger.warning("候选股票列表为空，流水线跳过")
            return []

        logger.info(f"流水线启动: {len(stocks)} 只候选股票")

        # Step 0: Pool 0 全量候选池 (输入即全量)
        pool_0 = stocks
        self.snapshot.pool_0 = pool_0
        logger.info(f"Pool 0 全量候选池: {len(pool_0)} 只")

        # Step 0.5: Pool 1 预筛选
        pool_1 = filter_pool_1(pool_0)
        self.snapshot.pool_1 = pool_1
        excluded_count = len(pool_0) - len(pool_1)
        logger.info(f"Pool 1 预筛选通过: {len(pool_1)} 只 (排除: {excluded_count} 只)")

        if not pool_1:
            logger.warning("Pool 1 无通过标的，流水线终止")
            return []

        # Step 1: L1宽筛 (输入来自 Pool 1)
        pool_A = filter_pool_L1(pool_1, market_status)
        self.snapshot.pool_a = pool_A
        logger.info(f"L1通过: {len(pool_A)} 只")

        if not pool_A:
            logger.warning("L1无通过标的，流水线终止")
            return []

        # Step 2: L2快筛
        pool_B, pool_T3 = filter_pool_L2(pool_A)
        self.snapshot.pool_b = pool_B
        self.snapshot.pool_t3 = pool_T3
        logger.info(f"L2通过: {len(pool_B)} 只 (排除: {len(pool_T3)} 只)")

        if not pool_B:
            logger.warning("L2无通过标的，流水线终止")
            return []

        # Step 3: L3 9维评分
        pool_C = score_pool_L3(pool_B, market_status, klines_dict)
        self.snapshot.pool_c = pool_C
        logger.info(f"L3评分完成: {len(pool_C)} 只")

        if not pool_C:
            logger.warning("L3无通过标的，流水线终止")
            return []

        # Step 4: L4否决
        final_pool, vetoed_pool = apply_L4_vetoes(pool_C, klines_dict)
        self.snapshot.final = final_pool
        self.snapshot.vetoed = vetoed_pool
        logger.info(f"L4通过: {len(final_pool)} 只 (否决: {len(vetoed_pool)} 只)")

        if not final_pool:
            logger.warning("L4无通过标的，流水线终止")
            return []

        # Step 5: 操作计划
        plans = generate_plans(final_pool, klines_dict)
        self.snapshot.plans = plans
        logger.info(f"操作计划生成: {len(plans)} 只")

        # Step 6: 生成报告
        files = generate_reports(self.snapshot, self.output_dir, date_str)
        logger.info(f"报告生成完成: {len(files)} 个文件")

        return plans

    def run_phase1(
        self,
        raw_data_by_source: Dict[str, Dict[str, dict]],
        priority_sources: Optional[List[str]] = None,
    ) -> str:
        """
        Phase 1 (模式B): 仅数据获取 → raw_data.json

        Args:
            raw_data_by_source: 各数据源原始数据
            priority_sources: 数据源优先级

        Returns:
            raw_data.json 文件路径
        """
        from data_transformer import DataTransformer

        transformer = DataTransformer()
        stocks = transformer.transform(raw_data_by_source, priority_sources)

        raw_data_path = os.path.join(self.output_dir, "raw_data.json")
        os.makedirs(self.output_dir, exist_ok=True)

        # 转换为可序列化格式
        serializable = []
        for s in stocks:
            d = {}
            for field in s.__dataclass_fields__:
                value = getattr(s, field)
                # 确保可JSON序列化
                if isinstance(value, (str, int, float, bool, list, dict)):
                    d[field] = value
                elif value is None:
                    d[field] = None
                else:
                    d[field] = str(value)
            serializable.append(d)

        with open(raw_data_path, "w", encoding="utf-8") as f:
            json.dump(serializable, f, ensure_ascii=False, indent=2)

        logger.info(f"Phase 1 完成: raw_data.json → {raw_data_path}")
        return raw_data_path

    def run_phase2(
        self,
        raw_data_path: str,
        market_status: str = "neutral",
        klines_dict: Optional[Dict[str, list]] = None,
        date_str: str = "",
    ) -> List[OperationPlan]:
        """
        Phase 2 (模式B): 读取 raw_data.json → 执行 pipeline

        Args:
            raw_data_path: raw_data.json 文件路径
            market_status: 大盘行情状态
            klines_dict: K线字典
            date_str: 日期字符串

        Returns:
            操作计划列表
        """
        from data_transformer import DataTransformer
        from models import Stock

        # 加载 raw_data.json
        with open(raw_data_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # 重建 Stock 对象
        stocks = []
        for item in data:
            stock = Stock()
            for key, value in item.items():
                if hasattr(stock, key):
                    setattr(stock, key, value)
            stocks.append(stock)

        logger.info(f"从 {raw_data_path} 加载 {len(stocks)} 只股票")

        # 执行流水线
        return self.run(stocks, market_status, klines_dict, date_str)


def main(
    stocks: List[Stock],
    market_status: str = "neutral",
    klines_dict: Optional[dict] = None,
    date_str: str = "",
    output_dir: str = "outputs",
) -> List[OperationPlan]:
    """
    命令行入口

    Args:
        stocks: 候选股票列表
        market_status: 大盘行情状态
        klines_dict: K线字典
        date_str: 日期字符串
        output_dir: 输出目录

    Returns:
        操作计划列表
    """
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    pipeline = Pipeline(output_dir=output_dir)
    plans = pipeline.run(stocks, market_status, klines_dict, date_str)

    # 输出摘要
    if plans:
        print("\n" + "=" * 60)
        print("操作计划摘要")
        print("=" * 60)
        for p in plans:
            print(f"  {p.name}({p.code}): "
                  f"建仓 {p.entry_low}~{p.entry_high} | "
                  f"止损 {p.stop_loss}({-p.stop_loss_pct:.1f}%) | "
                  f"仓位 {p.max_position*100:.1f}% | "
                  f"持股 {p.hold_days}天")
    else:
        print("\n今日无操作计划")

    return plans
