#!/usr/bin/env python3
"""
真实数据运行入口 (run_real.py)
=============================
使用 baostock + zzshare 获取真实行情数据，执行全流水线。

工作流程:
  1. baostock query_all_stock → 全量A股代码 (~5000只)
  2. 批量 fetch_quote → Pool 0 全量候选池
  3. Pool 1 预筛选 (可配置过滤)
  4. 仅对 Pool 1 候选获取 K线 + 技术指标计算
  5. Pipeline L1→L2→L3→L4→Planner→Report

用法:
  python run_real.py
"""

import os
import sys
import json
import logging
import time
from datetime import datetime

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def _bs_to_internal(bs_code: str) -> str:
    """sz.000977 → sz000977"""
    return bs_code.replace(".", "")


def _is_a_share_stock(bs_code: str) -> bool:
    """判断是否为A股 (排除指数/基金/债券)"""
    # Baostock 格式: sh.600xxx, sz.000xxx, sz.002xxx, sz.300xxx, sh.688xxx
    code_part = bs_code.split(".")[-1] if "." in bs_code else bs_code
    prefix = code_part[:3]
    # 指数/综合类 prefix: 000, 880, 881, 399
    if prefix in ("000", "880", "881", "399"):
        return False
    # B股
    if code_part.startswith("900") or code_part.startswith("200"):
        return False
    return True


def _fetch_all_codes(codes_limit: int = 5000) -> list:
    """从 baostock 获取全量A股代码"""
    import baostock as bs

    bs.login()
    try:
        rs = bs.query_all_stock(day=datetime.now().strftime("%Y-%m-%d"))
        all_codes = []
        if rs:
            while rs.next():
                row = rs.get_row_data()
                bs_code = row[0]
                trade_status = row[1]
                name = row[2]
                if trade_status != "1":
                    continue
                if not _is_a_share_stock(bs_code):
                    continue
                internal_code = _bs_to_internal(bs_code)
                all_codes.append(internal_code)
    finally:
        bs.logout()

    logger.info(f"baostock 全量A股: {len(all_codes)} 只")
    return all_codes[:codes_limit]


def main():
    date_str = datetime.now().strftime("%Y%m%d")
    start_total = time.time()

    # ============================================
    # Step 1: 获取全量股票代码
    # ============================================
    import config as cfg

    codes_limit = getattr(cfg, "POOL_0_MAX", 5000)
    logger.info("=" * 50)
    logger.info("Step 1: 获取全量A股代码")
    logger.info("=" * 50)
    all_codes = _fetch_all_codes(codes_limit)
    if not all_codes:
        logger.error("未获取到任何股票代码，终止")
        return

    # ============================================
    # Step 2: 批量获取基础行情 → Pool 0
    # ============================================
    logger.info("=" * 50)
    logger.info("Step 2: 批量获取基础行情 (baostock + zzshare)")
    logger.info("=" * 50)

    from adapters.baostock_adapter import BaostockAdapter
    from adapters.zzshare_adapter import ZzshareAdapter
    from data_transformer import DataTransformer
    from data_source_manager import get_data_source_manager

    bs = BaostockAdapter()
    zz = ZzshareAdapter()

    # baostock 批量 fetch_quote (可能慢, 分批)
    BATCH = 100
    raw_baostock = {}
    ts = time.time()
    for i in range(0, len(all_codes), BATCH):
        batch = all_codes[i:i + BATCH]
        batch_data = bs.fetch_quote(batch)
        raw_baostock.update(batch_data)
        elapsed = time.time() - ts
        pct = min(100, (i + BATCH) * 100 / len(all_codes))
        logger.info(f"  baostock 进度: {pct:.0f}% ({len(raw_baostock)}/{len(all_codes)}) - {elapsed:.0f}s")
        if len(raw_baostock) >= codes_limit:
            break

    # zzshare 批量 fetch_quote (仅补充名称)
    raw_zzshare = zz.fetch_quote(all_codes) if all_codes else {}

    logger.info(f"baostock: {len(raw_baostock)} 只 | zzshare: {len(raw_zzshare)} 只")

    # 组装原始数据
    raw_data_by_source = {}
    if raw_baostock:
        raw_data_by_source["baostock"] = raw_baostock
    if raw_zzshare:
        raw_data_by_source["zzshare"] = raw_zzshare

    if not raw_data_by_source:
        logger.error("所有数据源均无返回，终止")
        return

    # ============================================
    # Step 3: 构建 Pool 0 (基础行情 + 流通市值计算)
    # ============================================
    logger.info("=" * 50)
    logger.info("Step 3: 构建 Pool 0 全量候选池")
    logger.info("=" * 50)

    manager = get_data_source_manager()
    priority_sources = manager.get_priority_sources()
    transformer = DataTransformer()
    pool_0 = transformer.transform(raw_data_by_source, priority_sources)
    logger.info(f"Pool 0 构建完成: {len(pool_0)} 只股票")

    # 为 Pool 0 计算流通市值 (不需要K线, 直接从 amount/turn 计算)
    for s in pool_0:
        if s.circ_market_cap is None and s.avg_amount is not None and s.turnover is not None and s.turnover > 0:
            s.circ_market_cap = (s.avg_amount / (s.turnover / 100)) / 1e8

    print(f"\nPool 0 基础行情统计:")
    has_price = sum(1 for s in pool_0 if s.price is not None)
    has_pe = sum(1 for s in pool_0 if s.pe_lyr is not None)
    has_sector = sum(1 for s in pool_0 if s.sector)
    logger.info(f"  有价格: {has_price} | 有PE: {has_pe} | 有行业: {has_sector}")

    # ============================================
    # Step 4: Pool 1 预筛选
    # ============================================
    from prefilter import filter_pool_1

    pool_1 = filter_pool_1(pool_0)
    pool_0_codes = len(pool_0)
    pool_1_codes = len(pool_1)
    excluded = pool_0_codes - pool_1_codes

    print(f"\nPool 1 预筛选:")
    print(f"  Pool 0 (全量): {pool_0_codes} 只")
    print(f"  Pool 1 (通过): {pool_1_codes} 只 (排除: {excluded} 只)")

    if not pool_1:
        logger.warning("Pool 1 无通过标的，终止")
        return

    # ============================================
    # Step 5: 仅对 Pool 1 获取K线 + 技术指标计算
    # ============================================
    logger.info("=" * 50)
    logger.info("Step 5: 获取 K线 + 技术指标计算 (仅 Pool 1 候选)")
    logger.info("=" * 50)

    pool_1_codes_list = [s.code for s in pool_1]
    klines = {}
    ts = time.time()

    # 对 Pool 1 分批获取 K线
    for i in range(0, len(pool_1_codes_list), BATCH):
        batch_codes = pool_1_codes_list[i:i + BATCH]
        batch_klines = bs.fetch_kline(batch_codes, limit=120)
        if batch_klines:
            klines.update(batch_klines)
        elapsed = time.time() - ts
        pct = min(100, (i + BATCH) * 100 / len(pool_1_codes_list))
        logger.info(f"  K线进度: {pct:.0f}% ({len(klines)}/{len(pool_1_codes_list)}) - {elapsed:.0f}s")

    logger.info(f"K线获取完成: {len(klines)} / {len(pool_1_codes_list)} 只")

    # K线派生填充
    if klines:
        pool_1 = transformer.enrich_with_klines(pool_1, klines)
        logger.info("K线派生填充完成")

    # 打印 Pool 1 明细
    print(f"\nPool 1 候选明细 ({len(pool_1)} 只):")
    for s in pool_1:
        print(f"  {s.code} | {s.name} | {s.sector} | "
              f"价格:{s.price} | PE:{s.pe_lyr} | "
              f"流通市值:{getattr(s, 'circ_market_cap', 'N/A')} | "
              f"MA5:{getattr(s, 'ma5', 'N/A')}")

    # ============================================
    # Step 6: Pipeline 执行 L1→L2→L3→L4→Planner→Report
    # ============================================
    logger.info("=" * 50)
    logger.info("Step 6: Pipeline 执行")
    logger.info("=" * 50)

    from pipeline import Pipeline

    pipeline = Pipeline(output_dir="outputs")
    plans = pipeline.run(pool_1, market_status="neutral", klines_dict=klines, date_str=date_str)

    # ---- 输出摘要 ----
    from run import _print_summary
    _print_summary(pipeline.snapshot, plans)

    # ---- 保存 JSON ----
    os.makedirs("outputs", exist_ok=True)
    out_path = os.path.join("outputs", f"real_data_{date_str}.json")
    serializable = []
    for s in pool_1:
        d = {}
        for field in s.__dataclass_fields__:
            value = getattr(s, field)
            if isinstance(value, (str, int, float, bool, list, dict)):
                d[field] = value
            elif value is None:
                d[field] = None
            else:
                d[field] = str(value)
        serializable.append(d)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(serializable, f, ensure_ascii=False, indent=2)
    logger.info(f"Pool 1 数据已保存: {out_path}")

    total_elapsed = time.time() - start_total
    logger.info(f"总耗时: {total_elapsed:.0f}s")

    return plans


if __name__ == "__main__":
    main()
