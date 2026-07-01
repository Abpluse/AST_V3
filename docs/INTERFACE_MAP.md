# A股选股系统 — 数据接口映射方案

## 一、系统架构总览

```
run.py (CLI入口)
  │
  └─ Layer 1: 数据获取
       │  DataSourceManager (data_source_manager.py)
       │     ├─ register_all_adapters()          ← 按 type 自动注册
       │     └─ get_adapter() / get_fallback_source()
       │
       ├── westock (CLI, priority=1)           ← 全接口主数据源
       ├── westock_tool (CLI, priority=1)      ← 策略筛选专用
       ├── tdx (MCP, priority=2)               ← 交叉验证
       ├── tdx2db (DuckDB, priority=2)         ← 本地库补数
       ├── neodata (MCP, priority=3)           ← 自然语言搜索
       ├── [zzshare] (python_lib, priority=2)  ← 已接入
       └── [baostock] (python_lib, priority=2)  ← 已接入
           原始数据格式: {source_name: {code: {field: value}}}
                │
  ┌─ Layer 2: 数据转换
  │    DataTransformer.transform(raw_data_by_source, priority_sources)
  │       ├─ FieldMapper (field_mapper.py)     ← 从 field_mapping.yaml 加载映射规则
  │       ├─ DataValidator (data_validator.py)  ← 校验数据完整性
  │       └─ 派生字段计算 (data_transformer.py):
  │            ├─ calculate_kdj_from_klines()
  │            ├─ calculate_rsi_from_klines()
  │            ├─ calculate_ma_from_klines()
  │            ├─ calculate_atr_from_klines()
  │            └─ technical_indicators.py (calc_adx / calc_mfi / calc_atr_pct / calc_m12b_chg60 / calc_m45_sector_retrace / calc_m46_limit_high_turnover)
  │   输出: List[Stock] 统一对象
  │
  └─ Layer 3: 业务流水线 Pipeline.run(stocks, market_status, klines_dict)
       ├─ L1 宽筛  → filter_pool_L1()         filters.py
       ├─ L2 快筛  → filter_pool_L2()         filters.py
       ├─ L3 评分  → score_pool_L3()          scoring.py
       ├─ L4 否决  → apply_L4_vetoes()        veto.py
       ├─ 操作计划  → generate_plans()         planner.py
       └─ 报告     → generate_reports()       report.py
```

---

## 二、9大接口详细规范

### 2.1 fetch_kline — K线数据

| 属性 | 值 |
|------|-----|
| 定义 | DataSourceAdapter.fetch_kline(codes, limit=120) |
| 返回 | Dict[str, list] — {code: [{date, open, high, low, close, volume, amount}, ...]} |
| 用途 | L1: 计算5日均量; L3缠论评分需120根; M45板块回吐; 派生KDJ/RSI/MA/ADR/MFI/ATR |
| 数据源覆盖 | westock(CLI) ✓ | tdx(MCP) ✓ | tdx2db(DuckDB) ✓ | zzshare(daily) **高** | baostock(daily) **高** |
| Stock映射 | 无直接字段，计算后写入ma5/ma10/ma20/kdj_k/kdj_d/kdj_j/rsi_6/atr_14/atr_pct/adx/di_plus/di_minus/mfi |

### 2.2 fetch_technical — 技术指标

| 属性 | 值 |
|------|-----|
| 定义 | DataSourceAdapter.fetch_technical(codes) → Dict[str, dict] |
| 返回 | {code: {macd.DIF, macd.DEA, macd.BAR, kdj.KDJ_K, kdj.KDJ_D, kdj.KDJ_J, rsi.RSI_6, ma.MA_5, ma.MA_10, ma.MA_20}} |
| 用途 | L3评分核心输入: MACD(20%) + KDJ(13%) + RSI(4%) |
| 数据源覆盖 | westock(CLI) ✓ | tdx(MCP) ? | tdx2db(无,返回空) | zzshare(需通过daily自算) **中** | baostock(需通过daily自算) **中** |
| Stock映射 | dif, dea, macd_hist, kdj_k, kdj_d, kdj_j, rsi_6, ma5, ma10, ma20 |

### 2.3 fetch_quote — 行情报价

| 属性 | 值 |
|------|-----|
| 定义 | DataSourceAdapter.fetch_quote(codes) → Dict[str, dict] |
| 返回 | {code: {price, change_percent, circ_market_cap, amount, pe_lyr, sector, name, ...}} |
| 用途 | L1: change_pct / price / circ_market_cap / amount / pe_lyr 等基础过滤 |
| 数据源覆盖 | westock(CLI) ✓ | tdx(MCP) ✓ | tdx2db(DuckDB) ✓ | zzshare(daily+stock_basic) **中** | baostock(daily+stock_basic+industry) **高** |
| Stock映射 | price, change_pct, circ_market_cap, avg_amount, pe_lyr, sector, name, market_type |
| 备注 | pe_lyr仅westock/baostock直接; zzshare缺pe_lyr需计算; baostock通过peTTM直接获取 |

### 2.4 fetch_fund_flow — 资金流向

| 属性 | 值 |
|------|-----|
| 定义 | DataSourceAdapter.fetch_fund_flow(codes) → Dict[str, dict] |
| 返回 | {code: {MainNetFlow, JumboNetFlow, MainNetFlow5D}} |
| 用途 | L3评分: M39资金维度(22%) |
| 数据源覆盖 | westock(CLI) ✓ | tdx(MCP) ✓(CAZAF) | tdx2db(无,返回空) | zzshare(仅lhb) **低** | baostock **无** |
| Stock映射 | main_net_flow, jumbo_net_flow, main_flow_5d, lhb_net_buy |

### 2.5 fetch_sector_ranking — 板块排名

| 属性 | 值 |
|------|-----|
| 定义 | DataSourceAdapter.fetch_sector_ranking() → Dict[str, dict] |
| 返回 | {行业名: {rank, zaf, daily_chg}} |
| 用途 | L2: M25集中度; L3: 板块评分(15%); M45板块回吐否决; M51修正 |
| 数据源覆盖 | westock(CLI) ✓ | tdx(MCP) ? | tdx2db(无,返回空) | zzshare(plates_list/rank/trend) **高** | baostock **无** |
| Stock映射 | sector_rank, sector_zaf, sector_daily_chg |

### 2.6 fetch_margin — 融资融券

| 属性 | 值 |
|------|-----|
| 定义 | DataSourceAdapter.fetch_margin(codes) → Dict[str, dict] |
| 返回 | {code: {融资余额, 融资日增%}} |
| 用途 | L2: T3排除(M21融资买超; M24融资增) |
| 数据源覆盖 | westock(CLI) ✓ | tdx(MCP) ? | tdx2db(DuckDB) ✓ | zzshare **无** | baostock **无** |
| Stock映射 | margin_day_chg |

### 2.7 fetch_finance_lrb — 利润表

| 属性 | 值 |
|------|-----|
| 定义 | DataSourceAdapter.fetch_finance_lrb(codes) → Dict[str, list] |
| 返回 | {code: [{report_date, OperatingRevenue, NPParentCompanyOwners, ...}, ...]} |
| 用途 | L1: M3营收增长; L1: M4净利增长 |
| 数据源覆盖 | westock(CLI) ✓ | tdx(MCP) ? | tdx2db(DuckDB) ✓ | zzshare **无** | baostock(profit_data) **高** |
| Stock映射 | revenue_growth, net_profit_growth |

### 2.8 fetch_finance_xjll — 现金流量表

| 属性 | 值 |
|------|-----|
| 定义 | DataSourceAdapter.fetch_finance_xjll(codes) → Dict[str, list] |
| 返回 | {code: [{report_date, OperateCashFlow, ...}, ...]} |
| 用途 | L1: M5现金流过滤 |
| 数据源覆盖 | westock(CLI) ✓ | tdx(MCP) ? | tdx2db(DuckDB) ✓ | zzshare **无** | baostock(cash_flow) **中** |
| Stock映射 | operate_cash_flow |

### 2.9 fetch_notice — 公告

| 属性 | 值 |
|------|-----|
| 定义 | DataSourceAdapter.fetch_notice(codes) → Dict[str, list] |
| 返回 | {code: [{title, date, sentiment, ...}]} |
| 用途 | L1: M7消息面过滤 |
| 数据源覆盖 | westock(CLI) ✓ | tdx(MCP) ? | tdx2db(无) | zzshare **无** | baostock **无** |
| Stock映射 | news_sentiment('利好'/'中性'/'利空') |

---

## 三、各数据源能力矩阵

| 接口 | westock | tdx | tdx2db | neodata | zzshare | baostock |
|------|---------|-----|--------|---------|---------|----------|
| fetch_quote | **全量** | 部分 | **全量** | - | 部分(daily) | **高**(含peTTM) |
| fetch_kline | **全量** | 部分 | **全量** | - | **全量**(daily) | **全量**(daily) |
| fetch_technical | **全量** | 部分 | 空(自算) | - | 自算(daily派生) | 自算(daily派生) |
| fetch_fund_flow | **全量** | 部分(CAZAF) | 空 | - | 低(lhb) | 无 |
| fetch_sector_ranking | **全量** | - | 空 | - | **全量**(plates) | 无 |
| fetch_margin | **全量** | - | 部分 | - | 无 | 无 |
| fetch_finance_lrb | **全量** | - | 部分 | - | 无 | **高**(profit_data+growth) |
| fetch_finance_xjll | **全量** | - | 部分 | - | 无 | **中**(cash_flow) |
| fetch_notice | **全量** | - | 空 | NLP | 无 | 无 |
| 独有能力 | - | 实时报价 | - | 自然语言搜索 | 涨停/情绪/热度/主题/AI研报 | 财务(利润表/成长)/peTTM/行业 |

---

## 四、Stock 模型字段与数据源映射完整关系

### Stock 46个字段的映射来源

| Stock字段 | westock | tdx | tdx2db | zzshare | baostock |
|-----------|---------|-----|--------|---------|----------|
| code | - | - | - | - | - |
| name | raw | - | - | stock_basic | stock_basic.code_name |
| price | price/last | last | close/price/last | daily.close | daily.close |
| change_pct | change_percent/change_pct | - | change_percent/change_pct | daily.pct_chg | daily.pctChg |
| is_st | 计算 | - | - | - | K线isST字段 |
| sector | raw | - | - | stock_basic.industry | stock_industry.industry |
| market_type | 计算 | - | - | - | - |
| ma5 | ma.MA_5 | - | ma.MA_5/MA_5/ma5 | 自算 | 自算 |
| ma10 | ma.MA_10 | - | ma.MA_10/MA_10/ma10 | 自算 | 自算 |
| ma20 | ma.MA_20 | - | ma.MA_20/MA_20/ma20 | 自算 | 自算 |
| dif | macd.DIF | CAST_DIF | macd.DIF/DIF/CAST_DIF | 自算 | 自算 |
| dea | macd.DEA | - | macd.DEA/DEA | 自算 | 自算 |
| macd_hist | macd.BAR | - | macd.BAR/BAR/MACD | 自算 | 自算 |
| kdj_k | kdj.KDJ_K | - | kdj.KDJ_K/KDJ_K | 自算 | 自算 |
| kdj_d | kdj.KDJ_D | - | kdj.KDJ_D/KDJ_D | 自算 | 自算 |
| kdj_j | kdj.KDJ_J | - | kdj.KDJ_J/KDJ_J | 自算 | 自算 |
| rsi_6 | rsi.RSI_6 | - | rsi.RSI_6/RSI_6/RSI | 自算 | 自算 |
| adx | - | adx | adx/ADX/DX_ADX | 自算 | 自算 |
| di_plus | - | di_plus | di_plus/DI_PLUS/PLUS_DI | 自算 | 自算 |
| di_minus | - | di_minus | di_minus/DI_MINUS/MINUS_DI | 自算 | 自算 |
| mfi | - | mfi | mfi/MFI | 自算 | 自算 |
| turnover | turnover/turnover_rate/换手率 | turnover | turnover/turnover_rate/换手率 | - | daily.turn |
| main_net_flow | MainNetFlow | CAZAF(主力净流入) | - | lhb(龙虎榜) | - |
| jumbo_net_flow | JumboNetFlow | - | - | - | - |
| main_flow_5d | MainNetFlow5D | - | - | - | - |
| lhb_net_buy | - | - | - | lhb_detail | - |
| margin_day_chg | FinanceValueDOD | - | - | - | - |
| avg_amount | amount(亿→元) | - | amount/AMOUNT(亿→元) | daily.amount | daily.amount |
| circ_market_cap | circ_market_cap/流通市值(亿→元) | - | circ_market_cap/流通市值(亿→元) | - | - |
| pe_lyr | pe_lyr | - | pe_lyr/PE/pe | - | **daily.peTTM** |
| revenue_growth | 财务派生 | - | 财务派生 | - | **growth_data.YOYNI** |
| net_profit_growth | 财务派生 | - | 财务派生 | - | **growth_data.YOYEPSBasic** |
| operate_cash_flow | 财务派生 | - | 财务派生 | - | cash_flow.CFOToGr |
| sector_rank | 板块排名派生 | - | - | plates_rank | - |
| sector_zaf | 板块排名派生 | - | - | plates_trend | - |
| sector_daily_chg | 板块排名派生 | - | - | plates_trend | - |
| news_sentiment | 公告派生 | - | - | - | - |
| change_5d | change_5d/change_percent_5d | change_5d | change_5d/chg_5d | 自算 | 自算 |
| chg_60d | chg_60d/change_percent_60d | chg_60d | chg_60d/change_60d | 自算 | 自算 |
| atr_14 | - | - | - | 自算 | 自算 |
| atr_pct | - | atr_pct | - | 自算 | 自算 |
| support_level | - | support_level | - | 自算 | 自算 |
| resistance_level | - | resistance_level | - | 自算 | 自算 |

---

## 五、执行链路图

```
run.py
  │
  │  Layer 1 (数据获取)
  ├── DataSourceManager.get_priority_sources()
  │     └─ [westock(pri=1), tdx(pri=2), tdx2db(pri=2), zzshare(pri=2), baostock(pri=2), neodata(pri=3)]
  │
  ├── 对每个数据源调用对应的 adapter.fetch_*()
  │     ├─ westock_adapter → westock-data CLI → raw_data["westock"]
  │     ├─ tdx_adapter     → tdx MCP tool     → raw_data["tdx"]
  │     ├─ tdx2db_adapter  → DuckDB SQL       → raw_data["tdx2db"]
  │     ├─ zzshare_adapter → zzshare API      → raw_data["zzshare"]
  │     ├─ baostock_adapter→ baostock API     → raw_data["baostock"]
  │     └─ neodata_adapter → neodata MCP      → raw_data["neodata"]
  │
  │  Layer 2 (数据转换)
  ├── DataTransformer.transform(raw_data_by_source, priority_sources)
  │     └─ _build_stock():
  │          按 priority 遍历数据源:
  │            FieldMapper.map_field(source, attr, raw_data)
  │              ← field_mapping.yaml 定义的 raw_keys
  │              ← 高优先级源先填充，低优先级源填空缺
  │          派生字段计算:
  │            calculate_kdj_from_klines(klines)
  │            calculate_rsi_from_klines(klines)
  │            calculate_ma_from_klines(klines)
  │            calculate_atr_from_klines(klines)
  │          → List[Stock]
  │
  │  Layer 3 (业务流水线)
  └── Pipeline.run(stocks, market_status, klines)
        ├─ L1 宽筛    filter_pool_L1(stocks, market_status)    → pool_A
        ├─ L2 快筛    filter_pool_L2(pool_A)                  → pool_B
        ├─ L3 评分    score_pool_L3(pool_B, market_status, klines) → pool_C
        ├─ L4 否决    apply_L4_vetoes(pool_C, klines)         → final_pool
        ├─ 操作计划   generate_plans(final_pool, klines)      → [OperationPlan]
        └─ 报告       generate_reports(snapshot)              → 文件
```

---

## 六、关键发现与建议

### 6.1 数据覆盖缺口

| 缺口 | 影响 | 建议 |
|------|------|------|
| circ_market_cap 仅 westock/tdx2db 提供 | zzshare不能为这些字段补数 | 接入后需保留westock/tdx2db作为这些字段的主源 |
| pe_lyr 仅 westock/baostock 直接提供 | zzshare缺此字段 | baostock通过peTTM直接补充，可作pe_lyr回退源 |
| 资金流(MainNetFlow)仅westock完整 | tdx只有CAZAF, zzshare只有lhb | zzshare的lhb只能做补充验证 |
| 融资融券仅westock/tdx2db | zzshare/baostock完全不覆盖 | 保持现状 |
| 财务数据仅westock/tdx2db | zzshare完全不覆盖 | **baostock已补利润表+成长+现金流** |

### 6.2 zzshare独特价值

| zzshare独有数据 | 用途 |
|-----------------|------|
| 涨停原因/涨停情绪 | M32/M46精细化(可否决/可加分) |
| 板块热门原因 | 板块评分信号增强 |
| 市场情绪/风格 | 大盘状态判定(strong/neutral/weak)输入 |
| 同花顺热度 | 补充选股候选 |
| 主题成分股 | 扩展候选来源 |

### 6.3 数据源互补总结

| 数据源 | 赋值 | 短板 |
|--------|------|------|
| westock | **全接口覆盖**(priority=1) | 依赖CLI工具 |
| tdx | 实时+CAZAF资金流 | 字段少 |
| tdx2db | 本地库大量历史数据 | 财务不完整,缺资金流/板块 |
| zzshare | **涨停/情绪/板块排名**(免费开源) | 无财务/pe_lyr/资金流 |
| baostock | **财务(利润表/成长/现金流)+peTTM+行业分类**(免费开源) | 无板块排名/资金流/涨停 |
| neodata | 自然语言搜索NLP | 仅备选 |

---

*文档版本: v1.1*  
*覆盖范围: 9个标准接口 + 6个已注册数据源(westock/westock_tool/tdx/tdx2db/zzshare/baostock/neodata)*  
*关联文件: data_source_manager.py, field_mapping.yaml, field_mapping.py, field_mapper.py, data_transformer.py, models.py, pipeline.py*
