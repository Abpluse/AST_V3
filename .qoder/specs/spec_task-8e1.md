# 选股逻辑整合方案 v4.0（修订版）

## 核心原则

以文件B(v2.3.1)分层漏斗(L1-L4)为骨架，融合文件A(v3.0)的ATR量化止损/支撑位/阻力位/仓位公式。三条红线：零幻觉、动态字段映射(非硬编码)、文档覆盖全流程+计算+数据源+接口+数据流转。

## 产出物

| 产出 | 路径 | 说明 |
|------|------|------|
| A. 整合知识文档 | `e:\Agent\xuqiu\docs\knowledge\选股逻辑全梳理_v4.0.md` | 完整技术规格文档 |
| B. 代码整合 | 项目现有代码 | config/filters/scoring/veto/planner等 |

---

## Task 1: 生成整合知识文档（完整技术规格）

生成 `选股逻辑全梳理_v4.0.md`，包含六大章节。所有内容严格来自两份源文件的真实逻辑，零幻觉。

### 文档结构

```
一、选股流程总览
二、各节点计算方式详解
三、接口文档（数据源API规格）
四、动态字段映射关系
五、数据流转关系
六、配置常量速查表
```

---

### 第一章: 选股流程总览

以文件B的分层漏斗为骨架，8步流程：

```
Step 1. 数据获取 → List[Stock] 统一数据对象
  输入: target_date
  输出: List[Stock] + raw_data.json
  依赖: 无

Step 2. L1 宽筛 → pool_A (<=100只) [三级兜底]
  输入: List[Stock] (全市场候选, ~122只)
  输出: pool_A (<=100只)
  依赖: Step 1

Step 3. L2 快筛 → pool_B (<=15只) [6级排除] + pool_T3(排除记录)
  输入: pool_A
  输出: pool_B (<=15只) + pool_T3
  依赖: Step 2

Step 4. K线批量获取 → {code: pd.DataFrame}
  输入: pool_B标的代码
  输出: {code: DataFrame} K线字典(含ATR_14)
  依赖: Step 3

Step 5. L3 9维评分 → pool_C (<=5只, 降序)
  输入: pool_B + 大盘状态 + K线字典
  输出: pool_C (<=5只), 含score_8d/m39_level/m50_triggered/m51_triggered
  依赖: Step 3 + Step 4

Step 6. L4 否决 → final_pool + vetoed_pool
  输入: pool_C + K线字典
  输出: final_pool(通过) + vetoed_pool(否决, 含l4_vetoed/l4_reason)
  依赖: Step 5

Step 7. 操作计划生成 → List[OperationPlan]
  输入: final_pool + K线(含ATR) + 财务状态
  输出: List[OperationPlan](entry/stop_loss/tp1-3/position/hold_days)
  依赖: Step 6 + Step 4

Step 8. 输出报告
  输入: 所有上游结果
  输出: candidate_pool.md + tomorrow_plan.md + pool_{a,b,c,t3}.json
  依赖: Step 7
```

**双入口模式**(来源: 文件B):
- 模式A (AI上下文): `run.py` → 全套CLI输出+日志, ~12K tokens
- 模式B (本地零token): `run.py --fetch-only` → `raw_data.json` → `run_pipeline.py`

---

### 第二章: 各节点计算方式详解

每个节点包含: **数据从哪来(数据源+命令) -> 怎么算(公式) -> 结果是什么(输出)**

#### 2.1 数据获取 (Step 1)

**数据源**: WeStock Data CLI(主) + WeStock Tool CLI(策略) + TDX MCP(交叉验证)
**命令清单**: (见第三章接口文档)

**数据获取流程** (来源: 文件B 2.2节):
```
fetch_market_data(target_date)
  1. _get_strategy_intersection(date)
     westock-tool strategy macd_golden,ma_long,major_force --limit 300
     → macd_set ∩ ma_set ∩ fund_set 三策略交集
     → 若交集 < 50只 → 降级为 macd_golden 宽筛

  2. 并行批量获取 (每批 BATCH_CHUNK=30只)
     _batch_fetch_technical(codes) → {code: {macd.DIF, kdj.KDJ_J, rsi.RSI_6, ma.MA_5/10/20}}
     _batch_fetch_fund_flow(codes) → {code: {MainNetFlow, JumboNetFlow, MainNetFlow5D}}
     _batch_fetch_quote(codes)    → {code: {price, change_pct, circ_market_cap, amount, pe_lyr, sector}}

  3. v2.0 补齐数据
     _batch_fetch_margin(codes)          → 融资余额 + 融资日增%
     _batch_fetch_finance(codes)         → 利润表(近4期) + 现金流量表(近4期)
     _fetch_sector_heat_detail()         → 行业板块排名/涨跌幅
     _batch_fetch_news_sentiment(codes)  → 公告关键词情感("利好"/"中性"/"利空")

  4. _assemble_stocks_v2() → List[Stock]
     build_stock() 逐只通过 WESTOCK_FIELD_MAP 映射组装

  5. _cross_verify_tdx_v2(stocks) → TDX双源合并
```

**Stock数据模型** (来源: 文件B 2.3节, 完整字段表):

| 类别 | 字段 | 类型 | 来源 |
|------|------|------|------|
| 基础 | code, name, price, change_pct, is_st, sector, market_type | str/float/bool/int | quote CLI |
| 均线 | ma5, ma10, ma20 | float | technical --group ma |
| MACD | dif, dea, macd_hist | float | technical --group macd |
| KDJ | kdj_k, kdj_d, kdj_j | float | technical --group kdj |
| RSI | rsi_6 | float | technical --group rsi |
| 资金流 | main_net_flow, jumbo_net_flow, main_flow_5d, lhb_net_buy, margin_day_chg | float/None | fund flow / margin / TDX |
| 成交/市值 | avg_amount, circ_market_cap | float | quote CLI |
| 财务 | pe_lyr, revenue_growth, operate_cash_flow, net_profit_growth | float/None | finance CLI |
| 板块 | sector_rank, sector_zaf, sector_daily_chg | int/float | sector ranking |
| 消息 | news_sentiment | str | notice list |
| 评分 | score_8d, score_fund_base, score_fund_adj, m39_level, m50_triggered, m51_triggered | float/str/bool | L3写入 |
| 否决 | l4_vetoed, l4_reason | bool/str | L4写入 |
| 波动率 | atr_14 | float | K线ATR(14) |
| 缠论 | chan_dynamic_mode | str | 缠论引擎 |

**财务计算** (来源: 文件B 2.5节):
- 营收增长率: `(rev_curr/rev_prev - 1) × 100` (lrb_rows最新期 vs 上年同期)
- 净利润增长率: `(np_curr/np_prev - 1) × 100`
- 消息情感: 遍历最近5条公告标题匹配关键词 → "利好"/"利空"/"中性"
- ATR(14): `TR = max(H-L, |H-Cprev|, |L-Cprev|)`, `ATR = TR.rolling(14).mean()`

#### 2.2 L1宽筛 (Step 2)

**三级兜底逻辑** (来源: 文件B 3.1-3.2节):

Stage 1 (严格) — 6组AND条件:
| # | 条件 | 函数 | 公式 |
|---|------|------|------|
| 1 | 主板+非ST | `_check_board_and_st()` | code NOT startswith EXCLUDED_PREFIXES AND not is_st |
| 2 | 均线方向 | `_check_ma_bullish()` | ma5 > ma20 |
| 3 | 主力净流入 | `_check_fund_liquidity()` | main_net_flow > 0 AND avg_amount >= 3000万 |
| 4 | 流通市值 | `_check_market_cap()` | circ_market_cap >= 10亿 |
| 5 | MACD零轴上 | `_check_macd_rule()` | DIF > 0 AND (DIF > DEA 或 2%<=涨幅<=9%) |
| - | 截断 | - | result[:POOL_A_MAX=100] |

Stage 2 (兜底): 同Stage1但条件3放宽为 main_net_flow > -3亿, 去重排除stage1
Stage 3 (移除主力流): 同Stage1但删除条件3, 去重排除stage1+stage2

**兜底触发**: Stage1 < POOL_A_MIN(50)? → Stage2; Stage1+Stage2 < L1_TARGET_MIN(10)? → Stage3

**v4.0新增前置排除** (来源: 文件A 候选池排除规则):
- M4: DIF < -2 且无M21强反转 → 排除
- M30: news_sentiment=="利好" AND main_net_flow < -3亿 → 排除
- M32: change_pct >= 9.5% AND main_net_flow < -3亿 → 排除
- M34: change_5d > 15% AND main_flow_5d < -5亿 AND rsi_6 > 70 → 排除

#### 2.3 L2快筛 (Step 3)

**6级优先级排除** (来源: 文件B 4.2节, 逐一检查, 首条触发即排除):

| 优先级 | 规则 | 条件 | config参数 |
|--------|------|------|-----------|
| 1 | 涨停排除 | change_pct >= 9.5% | LIMIT_UP_PCT |
| 2 | 龙虎榜过热 | lhb_net_buy > 3亿 AND margin_day_chg > 10% | L2_LHB_NET_BUY / L2_LHB_MARGIN_DAY_CHG |
| 3 | M14超买 | kdj_j > 110 AND rsi_6 > 85 AND change_pct > 0 | L2_M14_KDJ_J / L2_M14_RSI_6 |
| 4 | 5日主力流出 | main_flow_5d < -1亿 | L2_MAIN_FLOW_5D_EXCLUDE |
| 5 | M25集中度 | 同板块占比 >= 30% | L2_M25_CONC_THRESHOLD |
| 6 | PE<=0亏损 | pe_lyr <= 0 或 None | **标注不排除,仅记录T3** |

#### 2.4 K线批量获取 (Step 4)

命令: `westock-data kline <codes> --period=day --limit=120 --fq=qfq`
每批5只, 含ATR(14)计算。用途: L3缠论评分 + L4缠论否决。

#### 2.5 L3 9维评分 (Step 5)

**9维权重表** (来源: 文件B 6.2节):

| # | 维度 | 权重 | 满分 | 核心逻辑 |
|---|------|------|------|---------|
| 1 | 板块强度 | 15% | 18 | TOP3→18 / 5日涨>2%→18 / TOP10→12 / 其他→5 |
| 2 | MACD | 20% | 22 | 零轴上金叉有传导→22 / 无传导→17 / 死叉+反转→15 / 死叉→7 / 零轴下浅→7 / 深→3 |
| 3 | KDJ | 13% | 15 | 自适应触发线, 5级分层(见下) |
| 4 | RSI | 4% | 5 | 50<=RSI6<=65→5 / 65<RSI<=75→3 / 其他→1 |
| 5 | 资金流M39 | 22% | 25 | 5日>5亿→25 / 1-5亿→20 / 0-1亿→12 / -3~0亿→6 / -5~-3亿→3 / <-5亿→0; x M39系数 |
| 6 | 5日趋势 | 2% | 3 | main_flow_5d > 0 → 3分 |
| 7 | 次日风险 | 6% | 7 | 涨幅<3%→7 / 3-5%→5 / 5-10%→2 / >10%→0 |
| 8 | 集中度 | 4% | 5 | 同板块<30%→5 / 30-40%→2 / >40%→0 |
| 9 | 缠论结构 | 14% | 14 | 趋势4+买卖点5+中枢位置3-顶背驰惩罚5 |

加权总分: `score = dim_sector×0.15 + dim_macd×0.20 + dim_kdj×0.13 + dim_rsi×0.04 + dim_fund×0.22 + dim_trend×0.02 + dim_risk×0.06 + dim_conc×0.04 + dim_chan×0.14`

**KDJ 5级分层** (来源: 文件B 6.3节 + 文件A M20涨停特例):
```
trigger = KDJ_TRIGGER[market_status]  # 强势=110, 中性=105, 弱势=100
j <= trigger              → 15分 (安全满分)
trigger < j <= trigger+5  → 10或7分 (根据DIF>0 & 资金流)
trigger+5 < j <= trigger+10 → 7/3/0分 (根据DIF>0 & 资金流)
j > trigger+10:
  涨停 & DIF>0            → 15分 (M20涨停特例, 来源:文件A)
  DIF>0 & 资金流入         → -5分 (强制减仓)
  else                     → -10分 (强制清仓)
```

**M39六级资金分级** (来源: 文件B 6.4节):
```
inout>0 & jumbo>0 & lhb>0     → A+ (三正)
inout>0 & jumbo>0 & lhb<-3亿  → B- (双正+龙虎卖)
inout>0 & jumbo>0             → A  (双正)
jumbo>0 or inout>0           → B  (单正)
main_flow_5d>0               → C  (5日正)
else                          → D  (双负)

M39_MULTIPLIER = {A+:1.1, A:1.0, B-:0.7, B:0.8, C:0.6, D:0.3}
```

**缠论评分** (来源: 文件B 6.5节):
```
趋势类型(4分): 上涨趋势→4 / 盘整→2 / 下跌→0
买卖点质量(5分): 一买→5 / 三买→4 / 有底背驰无精确买点→3 / 有买点无背驰→2 / 无→0
中枢位置(3分): 收盘>ZG+回抽确认→3 / 收盘>ZG未确认→2 / ZD<=收盘<=ZG→1 / ZD之下→0
顶背驰惩罚(-5分): 最近20日有顶背驰 → -5
score = max(0, 趋势+买卖点+中枢+惩罚)
```

**修正机制** (来源: 文件B 6.6节):
- M50: DIF in [-1,+1] → score×0.8
- M51: 板块日跌幅 < -5% → 板块分归零

**v4.0新增评分后修正** (来源: 文件A):
- M22: 金叉3日涨幅<1% → MACD维度扣5分

#### 2.6 L4否决 (Step 6)

**9+2条否决规则** (来源: 文件B 7.1节 + 文件A新增):

| # | 规则 | 条件 | 来源 |
|---|------|------|------|
| 1 | M32涨停出货 | change_pct>=9.5% AND main_net_flow<-3亿 | B |
| 2 | M34强制清仓 | change_pct>0 AND main_flow_5d<-5亿 AND rsi_6>70 | B |
| 3 | M30诱多陷阱 | news_sentiment=="利好" AND main_net_flow<-3亿 | B |
| 4 | MACD死叉 | DIF<DEA AND macd_hist<0 AND |main_net_flow|<=max(3亿,|DIF|×1亿) | B(M21保护) |
| 5 | 均线空头 | ma5<ma10<ma20 | B |
| 6 | M47资金技术矛盾 | m39_level为A/B AND DIF<0 → 评分×0.5 | B |
| 7 | M48大宗折价 | 数据源待接入 → 跳过 | B |
| 8 | M60顶背驰 | 最近5日有顶背驰+上升笔末端+DIF<前峰×0.85 | B(缠论) |
| 9 | M61下跌趋势 | trend_type=="下跌趋势"+无中枢+DIF<0 | B(缠论) |
| **10** | **M22假金叉** | **金叉3日涨幅<1%+量能萎缩** | **A(新增)** |
| **11** | **M43 DIF穿透** | **DIF从轴上穿到轴下+MACD柱缩>80%** | **A(新增)** |

M21保护阈值: `threshold = max(3亿, |DIF|×1亿)`, 主力流>阈值则放行

#### 2.7 操作计划 (Step 7)

**建仓价** (来源: 文件B 8.2节):
```
if price <= ma5 × 1.03: anchor = price
else: anchor = ma5
entry_low = anchor × 0.99, entry_high = anchor × 1.01
```

**止损位** (融合A+B):
```
方法1: ATR止损  → entry_high - atr_14 × 2.0         (来源: A+B)
方法2: 支撑位   → min(近20日Low) × (1-2%)            (来源: A)
方法3: 硬底线   → entry_high × 0.93                   (来源: B)
方法4: MA20兜底 → ma20 × 0.96                         (来源: B)
取max(方法1,2,3,4) = 最保守止损
约束: 止损幅度 3%-10%                                  (来源: A)
```

**止盈** (融合A+B):
```
TP基准(来源B): {85:(1.10,1.17,1.25), 80:(1.08,1.14,1.21), 70:(1.06,1.11,1.17), 0:(1.04,1.08,1.12)}
TP参考(来源A): min(entry_high + ATR×3, 阻力位) 作为TP3上限
tp1 = entry_high×ratio[0] (卖50%), tp2 (再卖30%), tp3 (清仓20%)
```

**仓位** (融合A+B):
```
基础(来源B): POSITION_MAP查表 {85:0.12, 70:0.08, 60:0.05, 0:0.03}
波动率折减(来源A): ATR%>3%→×0.5 / 2-3%→×0.8 / <2%→×1.0
集中度折减(来源A): 1 - (同板块已分配/25%)
观察期折减(来源A): M10观察期→×0.6
约束: 单只<=12%, 同板块<=25%, 现金>=10%
```

**持股天数** (来源: 文件B): {85:2天, 70:3天, 0:5天}

**缠论修正** (来源: 文件B 8.7节):
| 模式 | 触发 | 止盈 | 止损 | 仓位 | 持股 |
|------|------|------|------|------|------|
| bullish | 近20日底背驰 | ×1.05 | ×1.05 | 不变 | 不变 |
| bearish | 下跌趋势 | ×0.92 | 不变 | CHAN_BEARISH_POSITION_MAP查表 | 5天 |
| top_divergence | 近10日顶背驰+上升笔 | ×0.85 | ×0.85 | <=2% | 2天 |

---

### 第三章: 接口文档（数据源API规格）

#### 3.1 WeStock Data CLI (主数据源)

| 子命令 | 调用方式 | 返回字段 | 用途 |
|--------|---------|---------|------|
| technical | `westock-data technical <codes> --group macd,kdj,rsi,ma` | macd.DIF/DEA/BAR, kdj.KDJ_J/K/D, rsi.RSI_6, ma.MA_5/10/20 | 技术指标 |
| fund flow | `westock-data fund flow <codes>` | MainNetFlow, JumboNetFlow, MainNetFlow5D | 资金流向 |
| quote | `westock-data quote <codes>` | price, change_percent, circulating_market_cap, amount, pe_lyr, sector | 行情报价 |
| fund margin | `westock-data fund margin <codes>` | FinanceValueDOD (融资日增%) | 融资融券 |
| finance lrb | `westock-data finance <codes> --type lrb --num 4` | OperatingRevenue, NPParentCompanyOwners (近4期) | 利润表 |
| finance xjll | `westock-data finance <codes> --type xjll --num 4` | 经营现金流 (近4期) | 现金流量表 |
| sector | `westock-data sector ranking industry_list_sw1 --limit 30` | 板块名/排名/5日涨幅/涨跌幅 | 板块热度 |
| notice | `westock-data notice list <codes> --limit 5` | 公告标题列表 | 情感分析 |
| kline | `westock-data kline <codes> --limit=120 --fq=qfq` | date/open/high/low/close/volume/amount | 日K线 |

#### 3.2 WeStock Tool CLI (策略筛选)

| 命令 | 调用方式 | 返回 | 用途 |
|------|---------|------|------|
| strategy | `westock-tool strategy macd_golden,ma_long,major_force --limit 300` | 三策略各自命中code集合 | 候选池初筛 |

降级策略: 三策略交集 < 50只 → 降级为 macd_golden 单策略宽筛

#### 3.3 TDX Connector MCP (交叉验证)

| 工具 | 调用方式 | 返回字段 | 用途 |
|------|---------|---------|------|
| tdx_quotes | `tdx_quotes(codes)` | last(现价), 流通市值, 主力净流入, 龙虎榜 | 交叉验证 |
| tdx_api_data | `tdx_api_data(TdxShareCW.ph_agf10_cw_lyb)` | 财务报表数据 | 财务对比 |

#### 3.4 NeoData Financial Search (补充源, 来源: 文件A)

| 工具 | 调用方式 | 用途 |
|------|---------|------|
| neodata-financial-search | 自然语言查询 | WeStock+TDX同时失败时的极端回退 |

#### 3.5 模块间接口规格

**fetch_market_data → raw_data.json**:
```json
{
  "candidates": [{"code": "sz000977", "name": "浪潮信息", ...}],
  "tech_data": {"sz000977": {"macd": {"DIF": 0.85, ...}, ...}},
  "fund_data": {"sz000977": {"MainNetFlow": 1.2e8, ...}},
  "quote_data": {"sz000977": {"price": 25.20, ...}},
  "klines": {"sz000977": [{"date": "...", "open": ..., ...}]}
}
```

**L1 filter_pool_L1(List[Stock]) → pool_a.json**:
```json
[{"code": "sz000977", "stage": 1, "reason": "pass_stage1"}, ...]
```

**L3 score_pool_L3(pool_B, market_status, klines) → pool_c.json**:
```json
[{
  "code": "sz000977",
  "score_8d": 82.5,
  "dim_detail": {"sector": 18, "macd": 22, "kdj": 15, ...},
  "m39_level": "A",
  "m50_triggered": false,
  "m51_triggered": false
}, ...]
```

**L4 apply_L4_vetoes(pool_C, klines) → pool_c.json(updated)**:
```json
[{
  "code": "sz000977",
  "l4_vetoed": false,
  "l4_reason": null
}, ...]
```

**OperationPlan**:
```json
{
  "code": "sz000977",
  "entry_low": 24.95, "entry_high": 25.45,
  "stop_loss": 23.80, "stop_loss_pct": 5.5,
  "tp1": 27.99, "tp2": 29.82, "tp3": 31.82,
  "max_position": 0.08,
  "hold_days": 3,
  "chan_mode": "bullish"
}
```

---

### 第四章: 动态字段映射关系

#### 4.1 设计原则

**禁止硬编码**: 业务逻辑中不得直接写 `raw_data["macd.DIF"]` 等数据源特定键名。

**FieldRegistry注册表模式**:
```
每个数据源注册一个 FieldRegistry:
  - source_name: 数据源标识 ("westock" / "tdx" / "neodata")
  - priority: 优先级 (1=主源, 2=回退, 3=补充)
  - field_map: {Stock属性名 → [该源可能的原始键名列表]}
  - converters: {Stock属性名 → 转换函数} (如 亿→元 ×1e8)

运行时:
  FieldRegistryManager.build_stock(raw_data_by_source)
  → 按priority遍历registries
  → 对每个Stock属性, 调用registry.resolve(attr, raw_data)
  → resolve()按field_map中的候选键名列表逐一查找
  → 找到则应用converter转换并返回
  → 所有源都未找到 → 返回None
```

#### 4.2 完整映射表 (全部来自两份源文件)

| Stock属性 | WeStock CLI 键名 (priority=1) | TDX MCP 键名 (priority=2) | 单位转换 | 来源 |
|-----------|------------------------------|--------------------------|---------|------|
| price | ["price", "last"] | ["last"] | 无 | B:2.4 |
| change_pct | ["change_percent", "change_pct"] | — | 无 | B:2.4 |
| circ_market_cap | ["circulating_market_cap", "circ_market_cap"] | — | ×1e8 (亿→元) | B:2.4 |
| avg_amount | ["amount"] | ["amount"] | ×1e8 (亿→元) | B:2.4 |
| ma5 | ["ma.MA_5"] | 从K线计算 | 无 | B:2.4 |
| ma10 | ["ma.MA_10"] | 从K线计算 | 无 | B:2.4 |
| ma20 | ["ma.MA_20"] | 从K线计算 | 无 | B:2.4 |
| dif | ["macd.DIF"] | ["CAST_DIF"] | 无 | B:2.4, A:2.4 |
| dea | ["macd.DEA"] | — | 无 | B:2.4 |
| macd_hist | ["macd.BAR"] | — | 无 | B:2.4 |
| kdj_k | ["kdj.KDJ_K"] | 从K线计算 | 无 | B:2.3 |
| kdj_d | ["kdj.KDJ_D"] | 从K线计算 | 无 | B:2.3 |
| kdj_j | ["kdj.KDJ_J"] | 从K线计算 | 无 | B:2.4 |
| rsi_6 | ["rsi.RSI_6"] | 从K线计算 | 无 | B:2.4 |
| main_net_flow | ["MainNetFlow"] | ["CAZAF"] | 无 | B:2.4, A:2.4 |
| jumbo_net_flow | ["JumboNetFlow"] | — | 无 | B:2.2 |
| main_flow_5d | ["MainNetFlow5D"] | — | 无 | B:2.4 |
| lhb_net_buy | (TDX tdx_quotes提供) | — | 无 | B:2.3 |
| margin_day_chg | ["FinanceValueDOD"] | — | 无 | B:2.4 |
| pe_lyr | ["pe_lyr"] (quote) | — | 无 | B:2.2 |
| revenue_growth | (finance lrb计算) | — | (curr/prev-1)×100 | B:2.5 |
| net_profit_growth | (finance lrb计算) | — | (curr/prev-1)×100 | B:2.5 |
| operate_cash_flow | (finance xjll) | — | 无 | B:2.3 |
| sector_rank | (sector ranking) | — | 无 | B:2.3 |
| sector_zaf | (sector ranking) | — | 无 | B:2.3 |
| sector_daily_chg | (sector ranking) | — | 无 | B:2.3 |
| news_sentiment | (notice list 关键词匹配) | — | "利好"/"中性"/"利空" | B:2.5 |
| is_st | (quote, name含"ST") | — | bool | B:3.2 |
| sector | (quote) | — | str | B:2.2 |
| atr_14 | (kline计算) | (kline计算) | 无 | B:2.5, A:5.1 |

#### 4.3 单位转换规则

| 属性 | 原始单位 | Stock存储 | raw_data.json存储 | 来源 |
|------|---------|----------|-----------------|------|
| circ_market_cap | 亿 | ×1e8 → 元 | ÷1e8 → 亿 | B:2.4 |
| avg_amount | 亿 | ×1e8 → 元 | ÷1e8 → 亿 | B:2.4 |

#### 4.4 回退机制

```
WeStock Data 失败 (空数据 / 超时>30s / 报错)
  → TDX MCP 接管
    → NeoData Financial Search 补充 (仅自然语言搜索场景)

回退字段映射 (来源: 文件A 2.4节):
  WeStock main_net_in → TDX CAZAF
  WeStock macd.dif   → TDX CAST_DIF
  WeStock kdj.j      → 从K线重新计算
```

---

### 第五章: 数据流转关系

#### 5.1 全流程数据流图

```
[数据获取层 fetcher]
  WeStock Data CLI ──┐
  WeStock Tool CLI ──┼──→ raw_data (tech/fund/quote/margin/finance/sector/notice/kline)
  TDX Connector MCP ─┘
       │
       ▼
[字段映射层 data_model]
  FieldRegistryManager.build_stock()
  raw_data → List[Stock] (统一数据对象)
       │
       ▼
[序列化层]
  raw_data.json ← Phase 1输出 / Phase 2输入
  (candidates + tech_data + fund_data + quote_data + klines)
       │
       ▼ (run_pipeline 反序列化)
[L1 宽筛 filter_pool_L1()]
  输入: List[Stock] (~122只)
  读取字段: code, is_st, ma5, ma20, main_net_flow, avg_amount, circ_market_cap, dif, dea, change_pct
  输出: pool_A (<=100只) → pool_a.json
       │
       ▼
[L2 快筛 filter_pool_L2()]
  输入: pool_A
  读取字段: change_pct, lhb_net_buy, margin_day_chg, kdj_j, rsi_6, main_flow_5d, sector, pe_lyr
  输出: pool_B (<=15只) + pool_T3 → pool_b.json + pool_t3.json
       │
       ▼
[K线批量获取 fetch_kline_batch()]
  输入: pool_B标的代码
  命令: westock-data kline --limit=120 --fq=qfq
  输出: {code: pd.DataFrame} (含ATR_14计算)
       │
       ▼
[L3 9维评分 score_pool_L3()]
  输入: pool_B + market_status + K线字典
  读取字段: sector_rank, sector_zaf, dif, dea, macd_hist, kdj_j, rsi_6,
           main_net_flow, jumbo_net_flow, main_flow_5d, lhb_net_buy,
           change_pct, sector, K线(缠论)
  写入字段: score_8d, m39_level, m50_triggered, m51_triggered, chan_dynamic_mode
  输出: pool_C (<=5只, 降序) → pool_c.json
       │
       ▼
[L4 否决 apply_L4_vetoes()]
  输入: pool_C + K线字典
  读取字段: change_pct, main_net_flow, main_flow_5d, rsi_6, news_sentiment,
           dif, dea, macd_hist, ma5, ma10, ma20, m39_level, K线(缠论)
  写入字段: l4_vetoed, l4_reason
  输出: final_pool + vetoed_pool
       │
       ▼
[操作计划 generate_plans()]
  输入: final_pool + K线(含ATR) + 财务状态
  读取字段: price, ma5, ma20, atr_14, score_8d, chan_dynamic_mode, sector
  输出: List[OperationPlan] (entry/stop_loss/tp1-3/position/hold_days)
       │
       ▼
[输出报告]
  candidate_pool.md  → T1(通过)/T2(否决)/T3(L2排除) 候选池
  tomorrow_plan.md   → 次日操作计划(含执行优先级)
  pool_{a,b,c,t3}.json → 中间池快照
```

#### 5.2 数据依赖关系表

| 步骤 | 输入数据 | 输出数据 | 依赖步骤 |
|------|---------|---------|---------|
| 数据获取 | target_date | List[Stock], raw_data.json | 无 |
| L1宽筛 | List[Stock] | pool_A | 数据获取 |
| L2快筛 | pool_A | pool_B, pool_T3 | L1宽筛 |
| K线获取 | pool_B代码 | {code: DataFrame} | L2快筛 |
| L3评分 | pool_B + K线 | pool_C (含评分) | L2快筛 + K线获取 |
| L4否决 | pool_C + K线 | final_pool + vetoed | L3评分 + K线获取 |
| 操作计划 | final_pool + K线 | OperationPlan列表 | L4否决 + K线获取 |
| 输出报告 | 所有上游 | md + json | 操作计划 |

#### 5.3 输出文件结构

```
outputs/
├── raw/YYYYMMDD/raw_data.json       # Phase 1产出
├── pools/YYYYMMDD/
│   ├── pool_a.json                   # L1活跃池快照
│   ├── pool_b.json                   # L2观察池快照
│   ├── pool_t3.json                  # T3排除记录
│   └── pool_c.json                   # L3精选池快照
├── daily/YYYYMMDD/
│   ├── candidate_pool.md             # 候选池报告(T1/T2/T3)
│   └── tomorrow_plan.md              # 次日操作计划(含执行优先级)
└── logs/YYYYMMDD/run.log             # 运行日志
```

---

### 第六章: 配置常量速查表

合并两文件全部阈值。标注来源文件。

#### 6.1 池容量

| 参数 | 值 | 来源 |
|------|-----|------|
| POOL_A_MAX | 100 | B |
| POOL_A_MIN | 50 | B |
| POOL_B_MAX | 15 | B |
| POOL_C_MAX | 5 | B |
| L1_TARGET_MIN | 10 | B |

#### 6.2 过滤阈值

| 参数 | 值 | 来源 |
|------|-----|------|
| VOLUME_MIN | 3e7 (3000万) | B |
| MKT_CAP_MIN | 1e9 (10亿) | B |
| MAIN_FLOW_MIN | 0 | B |
| MAIN_FLOW_FALLBACK | -3e8 (-3亿) | B |
| EXCLUDED_PREFIXES | ('688','689','300','301','302') | A+B合并 |
| BREAKOUT_LOW/HIGH | 2% / 9% | B |
| LIMIT_UP_PCT | 9.5% | B |
| L2_MAIN_FLOW_5D_EXCLUDE | -1e8 (-1亿) | B |
| L2_LHB_NET_BUY | 3e8 (3亿) | B |
| L2_LHB_MARGIN_DAY_CHG | 10% | B |
| L2_M14_KDJ_J | 110 | B |
| L2_M14_RSI_6 | 85 | B |
| L2_M25_CONC_THRESHOLD | 0.3 (30%) | B |

#### 6.3 评分参数

| 参数 | 值 | 来源 |
|------|-----|------|
| 9维权重 | 板块15%+MACD20%+KDJ13%+RSI4%+资金22%+趋势2%+风险6%+集中度4%+缠论14% | B |
| KDJ_TRIGGER | 强势=110, 中性=105, 弱势=100 | A+B相同 |
| M39_MULTIPLIER | A+:1.1, A:1.0, B-:0.7, B:0.8, C:0.6, D:0.3 | B |
| M50_THRESHOLD | DIF in [-1,+1] → ×0.8 | B |
| M51_THRESHOLD | 板块日跌<-5% → 归零 | B |
| M22_MIN_CHANGE_3D | 1% (3日涨幅) | **A(新增)** |

#### 6.4 否决参数

| 参数 | 值 | 来源 |
|------|-----|------|
| M32_MAIN_FLOW | <-3e8 | A+B相同 |
| M34_FLOW_5D | <-5e8 | A+B相同 |
| M34_RSI | >70 | A+B相同 |
| M21_THRESHOLD | max(3e8, |DIF|×1e8) | B |
| M43_BAR_SHRINK | >0.80 (80%柱缩) | **A(新增)** |

#### 6.5 操作计划参数

| 参数 | 值 | 来源 |
|------|-----|------|
| POSITION_MAP | {85:0.12, 70:0.08, 60:0.05, 0:0.03} | B |
| HOLD_DAYS_MAP | {85:2, 70:3, 0:5} | B |
| TP_SCORE_MAP | {85:(1.10,1.17,1.25), 80:(1.08,1.14,1.21), 70:(1.06,1.11,1.17), 0:(1.04,1.08,1.12)} | B |
| ATR_STOP_MULT | 2.0 | A+B相同 |
| HARD_FLOOR | 0.93 (93%) | B |
| SUPPORT_BUFFER | 0.02 (2%) | **A(新增)** |
| RESISTANCE_BUFFER | 0.02 (2%) | **A(新增)** |
| STOP_LOSS_MIN_PCT | 0.03 (3%) | **A(新增)** |
| STOP_LOSS_MAX_PCT | 0.10 (10%) | **A(新增)** |
| TARGET_PRICE_MIN_PCT | 0.05 (5%) | **A(新增)** |
| TARGET_PRICE_MAX_PCT | 0.20 (20%) | **A(新增)** |
| M26_CASH_RESERVE | 0.10 (10%) | **A(新增)** |
| SECTOR_MAX_POSITION_PCT | 0.25 (25%) | **A(新增)** |
| OBSERVATION_POSITION_MULT | 0.6 | **A(新增)** |

#### 6.6 缠论修正参数

| 参数 | 值 | 来源 |
|------|-----|------|
| CHAN_BULLISH_TP/SL_MULT | 1.05 | B |
| CHAN_BEARISH_TP_MULT | 0.92 | B |
| CHAN_BEARISH_POSITION_MAP | {80:0.06, 70:0.04, 0:0.02} | B |
| CHAN_TOP_DIV_TP/SL_MULT | 0.85 | B |
| CHAN_TOP_DIV_MAX_POS | 0.02 (2%) | B |

---

## Task 2-8: 代码整合

### Task 2: 修改 config.py
补充第六章中所有标注"新增"的常量。合并排除前缀为 `('688','689','300','301','302')`。

### Task 3: 修改数据获取层 — 动态字段映射
重构为 FieldRegistry 注册表模式(详见第四章4.1节设计)。消除所有 `raw_data["macd.DIF"]` 类硬编码。

### Task 4: 修改 filters.py — L1补充前置排除
新增4条(详见第二章2.2节"v4.0新增前置排除")。

### Task 5: 修改 scoring.py — L3补充KDJ第5级+M22修正
KDJ补充M20涨停特例 + 评分后M22假金叉扣5分。

### Task 6: 修改 veto.py — L4补充M22/M43否决
新增第10条M22 + 第11条M43。

### Task 7: 修改 planner.py — 融合操作计划
止损融合(ATR/支撑位/硬底线/MA20四层+3%-10%约束) + 仓位融合(查表×波动率×集中度×观察期+三约束)。

### Task 8: 验证
pytest + 常量引用检查 + 字段映射回退路径验证 + 文档公式与config对应。

---

## 执行顺序

Task 1(文档) → Task 2(config) → Task 3(字段映射) → Task 4(L1) → Task 5(L3) → Task 6(L4) → Task 7(操作计划) → Task 8(验证)

---

## 需要给AI的提示词

```
你是一个A股量化选股系统开发工程师。请严格执行以下约束:

【零幻觉约束】
1. 所有公式/阈值/条件必须来自文件A(v3.0)或文件B(v2.3.1)
2. 不得凭空发明规则或阈值
3. 每个新增规则标注"来源: 文件A"或"来源: 文件B"
4. 两份文件都未定义的字段标注"[待确认]"

【动态字段映射约束】
1. 禁止业务逻辑中硬编码数据源字段名(如直接写raw_data["macd.DIF"])
2. 所有字段访问通过 FieldRegistry.resolve()
3. 每个数据源独立注册field_map，互不耦合
4. 新增数据源只需新建registry实例，不修改现有代码

【接口文档约束】
1. 每个数据源必须列出: 命令/参数/返回字段/用途
2. 每个模块间接口必须定义: 输入数据结构/输出数据结构
3. 每个Stock字段必须标注: 来自哪个数据源的哪个命令

【数据流转约束】
1. 每个步骤标注: 读取哪些Stock字段 + 写入哪些Stock字段
2. 画出完整的数据依赖链(哪个步骤依赖哪个步骤的输出)
3. 标注每步的输出持久化文件(JSON/MD)

【文档完整性约束】
1. 每个计算节点: 数据从哪来 → 怎么算 → 结果是什么
2. 所有阈值标注对应的config参数名
3. 数据流转画出上下游依赖关系图
```
# 选股逻辑整合方案 v4.0（修订版）

## 核心原则

以文件B(v2.3.1)分层漏斗(L1-L4)为骨架，融合文件A(v3.0)的ATR量化止损/支撑位/阻力位/仓位公式。三条红线：零幻觉、动态字段映射(非硬编码)、文档覆盖全流程+计算+数据源。

## 产出物

| 产出 | 路径 | 说明 |
|------|------|------|
| A. 整合知识文档 | `e:\Agent\xuqiu\docs\knowledge\选股逻辑全梳理_v4.0.md` | 流程+计算+数据源+动态映射 |
| B. 代码整合 | 项目现有代码 | config/filters/scoring/veto/planner等 |

---

## Task 1: 生成整合知识文档

生成 `选股逻辑全梳理_v4.0.md`，四大章节，所有内容来自两份源文件的真实逻辑。

### 第一章: 选股流程总览 (8步分层漏斗)

```
Step 1. 数据获取 → Stock统一对象
Step 2. L1 宽筛 → pool_A (<=100只) [三级兜底]
Step 3. L2 快筛 → pool_B (<=15只) [6级排除]
Step 4. K线批量获取 → {code: DataFrame}
Step 5. L3 9维评分 → pool_C (<=5只) [含缠论+M39+M50/M51]
Step 6. L4 否决 → final_pool [9+2条]
Step 7. 操作计划 → OperationPlan
Step 8. 输出报告 → md + JSON
```

每步标注: 输入/输出/依赖步骤。

### 第二章: 各节点计算方式详解

每个节点包含: 数据从哪来(数据源+命令) -> 怎么算(公式) -> 结果是什么(输出)

| 节点 | 内容要点 |
|------|---------|
| 数据获取 | 三源命令清单、返回字段、批量分片、回退机制 |
| L1宽筛 | 三级兜底条件(严格/放宽/移除主力流)+6组AND+阈值 |
| L2快筛 | 6级排除(涨停/龙虎榜/M14/5日流出/集中度/PE) |
| K线获取 | 每批5只/120日前复权/ATR(14)公式 |
| L3评分 | 9维权重表+每维度分段评分公式 |
| KDJ分层 | 自适应触发线+5级分层(含M20涨停特例) |
| M39分级 | 六级判定条件+修正系数表 |
| 缠论评分 | 4子维(趋势+买卖点+中枢-顶背驰) |
| M50/M51 | DIF区间修正+板块跌幅修正 |
| L4否决 | 9条(原)+2条(新M22/M43)完整公式 |
| M21保护 | threshold = max(3亿, |DIF|x1亿) |
| 缠论否决 | M60顶背驰+M61下跌趋势 |
| 操作计划 | 建仓(MA5锚定)+止损(三层)+止盈(三档+ATR)+仓位(查表+波动率)+缠论修正 |

### 第三章: 数据源与动态字段映射

**动态映射设计**(非硬编码):
```
FieldRegistry 注册表模式:
  每个数据源注册: source_name + field_map + unit_convert + priority
  运行时: build_stock() → 遍历registry → 按候选键名查找 → 转换 → 填充Stock
  新增数据源: 只需新建registry实例，不改现有代码
```

**映射表**(全部来自源文件真实字段):

| Stock属性 | WeStock键名 | TDX键名 | 单位转换 |
|-----------|------------|---------|---------|
| price | price,last | last | 无 |
| circ_market_cap | circulating_market_cap | - | x1e8 |
| dif | macd.DIF | CAST_DIF | 无 |
| main_net_flow | MainNetFlow | CAZAF | 无 |
| kdj_j | kdj.KDJ_J | 从K线算 | 无 |
| rsi_6 | rsi.RSI_6 | 从K线算 | 无 |
| ... | (完整列表见源文件B 2.4节) | ... | ... |

**数据源命令清单**(来自文件B 2.1节):
- WeStock: technical/fund flow/quote/margin/finance/sector/notice/kline
- WeStock Tool: strategy三策略交集
- TDX MCP: tdx_quotes/tdx_api_data
- NeoData: 自然语言搜索补充(文件A)

### 第四章: 配置常量速查表

合并两文件全部阈值，标注来源。关键新增项:
- M22_MIN_CHANGE_3D=1% / M43_BAR_SHRINK=80% (来自A)
- SUPPORT_BUFFER=2% / RESISTANCE_BUFFER=2% (来自A)
- STOP_LOSS_MIN=3% / MAX=10% (来自A)
- M26_CASH_RESERVE=10% / SECTOR_MAX=25% (来自A)
- EXCLUDED_PREFIXES=('688','689','300','301','302') (A+B合并)

---

## Task 2: 修改 config.py

补充文件A独有常量(见第四章速查表中"新增"项)。合并排除前缀为5个。

---

## Task 3: 修改数据获取层 — 动态字段映射

重构字段映射为 FieldRegistry 注册表模式:

```python
class FieldRegistry:
    def __init__(self, source_name, priority):
        self._field_map = {}    # {Stock属性: [原始键名列表]}
        self._converters = {}   # {Stock属性: 转换函数}

    def register(self, stock_attr, raw_keys, converter=None): ...
    def resolve(self, stock_attr, raw_data): ...

class FieldRegistryManager:
    def add_registry(self, registry): ...  # 按priority排序
    def build_stock(self, raw_data_by_source) -> Stock: ...  # 按优先级回退
```

消除所有业务逻辑中的硬编码字段名(如 `raw_data["macd.DIF"]`)。

---

## Task 4: 修改 filters.py — L1补充前置排除

新增4条前置排除(来自文件A):
- M4: DIF<-2 且无M21强反转
- M30: 消息利好+资金流出(诱多陷阱)
- M32: 涨停+主力流出>3亿(出货)
- M34: 5日涨>15%+流出>5亿+RSI>70(清仓)

---

## Task 5: 修改 scoring.py — L3补充KDJ第5级+M22修正

- KDJ: 补充M20涨停特例(J>trigger+5时不扣分)
- 评分后修正: M22假金叉(MACD维度扣5分)

---

## Task 6: 修改 veto.py — L4补充M22/M43否决

新增2条否决规则:
- M22: 金叉3日涨幅<1%+量能萎缩 -> 否决
- M43: DIF轴上穿到轴下+柱缩>80% -> 否决

---

## Task 7: 修改 planner.py — 融合操作计划

止损融合: max(ATRx2, 支撑位, 硬底线93%, MA20x0.96) + 3%-10%约束
仓位融合: 评分查表 x ATR波动率折减 x 集中度折减 x 观察期折减 + 单只12%/同板块25%约束

---

## Task 8: 验证

1. 运行 pytest tests/ -v
2. 检查所有新增常量被正确引用
3. 确认字段映射回退路径: WeStock->TDX->None
4. 文档公式与config参数一一对应

---

## 执行顺序

Task 1(文档) -> Task 2(config) -> Task 3(字段映射) -> Task 4(L1) -> Task 5(L3) -> Task 6(L4) -> Task 7(操作计划) -> Task 8(验证)

---

## 需要给AI的提示词

```
你是一个A股量化选股系统开发工程师。请严格执行以下约束:

【零幻觉约束】
1. 所有公式/阈值/条件必须来自文件A(v3.0)或文件B(v2.3.1)
2. 不得凭空发明规则或阈值
3. 每个新增规则标注"来源: 文件A"或"来源: 文件B"
4. 两份文件都未定义的字段标注"[待确认]"

【动态字段映射约束】
1. 禁止业务逻辑中硬编码数据源字段名
2. 所有字段访问通过 FieldRegistry.resolve()
3. 每个数据源独立注册field_map，互不耦合
4. 新增数据源只需新建registry实例

【文档完整性约束】
1. 每个计算节点: 数据从哪来 -> 怎么算 -> 结果是什么
2. 所有阈值标注config参数名
3. 数据流转画出上下游依赖
```