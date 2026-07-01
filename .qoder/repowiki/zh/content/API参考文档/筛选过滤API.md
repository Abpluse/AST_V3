# 筛选过滤API

<cite>
**本文引用的文件**   
- [filters.py](file://filters.py)
- [config.py](file://config.py)
- [models.py](file://models.py)
- [pipeline.py](file://pipeline.py)
- [tests/test_filters_L1.py](file://tests/test_filters_L1.py)
- [tests/test_filters_L2.py](file://tests/test_filters_L2.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与批量处理建议](#性能与批量处理建议)
8. [故障排查与调试指南](#故障排查与调试指南)
9. [结论](#结论)
10. [附录：扩展与自定义](#附录扩展与自定义)

## 简介
本文件为“筛选过滤模块”的API文档，聚焦以下目标：
- 记录 filter_pool_L1() 的L1宽筛逻辑、三级兜底机制及 market_status 参数的影响。
- 说明 filter_pool_L2() 的L2快筛规则、六级排除条件的优先级与执行顺序。
- 解释 T3 排除记录的生成机制与返回值结构。
- 详述前置排除规则 M4/M30/M32/M34 的实现与触发条件。
- 提供筛选规则的自定义扩展方法（新增条件、修改阈值）。
- 给出筛选性能优化建议与批量处理最佳实践。
- 包含筛选结果分析与调试方法。

## 项目结构
筛选过滤相关代码主要位于 filters.py，配合 models.py 的数据模型、config.py 的全局配置以及 pipeline.py 的流水线编排；测试用例位于 tests/ 下。

```mermaid
graph TB
A["filters.py<br/>L1/L2筛选实现"] --> B["models.py<br/>Stock数据模型"]
A --> C["config.py<br/>全局阈值与辅助函数"]
D["pipeline.py<br/>流水线编排"] --> A
E["tests/test_filters_L1.py<br/>L1测试"] --> A
F["tests/test_filters_L2.py<br/>L2测试"] --> A
```

图表来源
- [filters.py:1-338](file://filters.py#L1-L338)
- [models.py:17-167](file://models.py#L17-L167)
- [config.py:1-299](file://config.py#L1-L299)
- [pipeline.py:40-114](file://pipeline.py#L40-L114)
- [tests/test_filters_L1.py:1-136](file://tests/test_filters_L1.py#L1-L136)
- [tests/test_filters_L2.py:1-108](file://tests/test_filters_L2.py#L1-L108)

章节来源
- [filters.py:1-338](file://filters.py#L1-L338)
- [models.py:17-167](file://models.py#L17-L167)
- [config.py:1-299](file://config.py#L1-L299)
- [pipeline.py:40-114](file://pipeline.py#L40-L114)
- [tests/test_filters_L1.py:1-136](file://tests/test_filters_L1.py#L1-L136)
- [tests/test_filters_L2.py:1-108](file://tests/test_filters_L2.py#L1-L108)

## 核心组件
- L1宽筛 filter_pool_L1(stocks, market_status="neutral")
  - 前置排除：M4/M30/M32/M34
  - 三级兜底：Stage1严格 → Stage2放宽主力流 → Stage3移除主力流约束
  - 容量控制：截断至 POOL_A_MAX
- L2快筛 filter_pool_L2(pool_A)
  - 六级优先级排除（首条命中即排除）
  - 输出 (pool_B, pool_T3)，并按板块强度排序后截断至 POOL_B_MAX

章节来源
- [filters.py:26-79](file://filters.py#L26-L79)
- [filters.py:82-129](file://filters.py#L82-L129)
- [filters.py:132-241](file://filters.py#L132-L241)
- [filters.py:248-338](file://filters.py#L248-L338)
- [config.py:14-43](file://config.py#L14-L43)
- [models.py:17-167](file://models.py#L17-L167)

## 架构总览
L1/L2筛选在流水线中的位置如下：

```mermaid
sequenceDiagram
participant U as "调用方"
participant P as "Pipeline.run()"
participant L1 as "filter_pool_L1()"
participant L2 as "filter_pool_L2()"
participant S as "后续评分/否决等"
U->>P : 传入 stocks, market_status
P->>L1 : 执行L1宽筛(含market_status参数)
L1-->>P : 返回 pool_A
P->>L2 : 执行L2快筛
L2-->>P : 返回 pool_B, pool_T3
P->>S : 继续L3评分/L4否决/计划生成
S-->>U : 最终操作计划
```

图表来源
- [pipeline.py:40-114](file://pipeline.py#L40-L114)
- [filters.py:26-79](file://filters.py#L26-L79)
- [filters.py:248-338](file://filters.py#L248-L338)

## 详细组件分析

### L1宽筛：filter_pool_L1()
- 输入
  - stocks: Stock对象列表
  - market_status: 大盘行情状态 ("strong"/"neutral"/"weak")
- 输出
  - 通过L1的股票列表（长度不超过 POOL_A_MAX）
- 关键流程
  - 前置排除：_apply_pre_exclusions() 先执行 M4/M30/M32/M34
  - 三级兜底：
    - Stage1严格：主板+非ST、均线多头、主力净流入>0且日均成交额达标、流通市值达标、MACD零轴上
    - Stage2放宽：同Stage1但主力净流入放宽至 > -3亿
    - Stage3移除主力流：仅保留主板+非ST、均线多头、流通市值、MACD零轴上
  - 容量控制：结果截断到 POOL_A_MAX
- market_status 的影响
  - 当前L1实现未直接使用 market_status 参数；该参数由上层传入并在后续阶段（如KDJ评分）使用。若需将市场状态引入L1，可在Stage判断中接入 get_kdj_trigger(market_status) 或新增基于行情的阈值分支。

```mermaid
flowchart TD
Start(["进入L1"]) --> Pre["前置排除 M4/M30/M32/M34"]
Pre --> S1["Stage1严格检查"]
S1 --> CheckA{"池大小 < POOL_A_MIN ?"}
CheckA -- 否 --> TruncA["截断到POOL_A_MAX"]
CheckA -- 是 --> S2["Stage2放宽主力流"]
S2 --> CheckB{"池大小 < L1_TARGET_MIN ?"}
CheckB -- 否 --> TruncA
CheckB -- 是 --> S3["Stage3移除主力流约束"]
S3 --> TruncA
TruncA --> End(["返回pool_A"])
```

图表来源
- [filters.py:26-79](file://filters.py#L26-L79)
- [filters.py:82-129](file://filters.py#L82-L129)
- [filters.py:132-241](file://filters.py#L132-L241)
- [config.py:14-27](file://config.py#L14-L27)

章节来源
- [filters.py:26-79](file://filters.py#L26-L79)
- [filters.py:82-129](file://filters.py#L82-L129)
- [filters.py:132-241](file://filters.py#L132-L241)
- [config.py:14-27](file://config.py#L14-L27)
- [tests/test_filters_L1.py:45-136](file://tests/test_filters_L1.py#L45-L136)

### 前置排除规则：M4/M30/M32/M34
- M4：当 DIF < -2 且无M21强反转时排除
  - M21强反转判定：主力净流入 > max(M21_BASE_THRESHOLD, |DIF|×1e8)
- M30：消息面“利好”且主力净流出 > 3亿（诱多陷阱）
- M32：涨停附近（涨幅≥LIMIT_UP_PCT）且主力净流出 > 3亿（出货信号）
- M34：当日涨幅>15%近似替代5日大涨，同时5日主力净流出 > 5亿且RSI(6)>70（清仓信号）

```mermaid
flowchart TD
In(["候选股票"]) --> M4["M4: DIF<-2 且 无M21保护?"]
M4 -- 是 --> Drop1["排除"]
M4 -- 否 --> M30["M30: 利好且流出>3亿?"]
M30 -- 是 --> Drop2["排除"]
M30 -- 否 --> M32["M32: 涨停且流出>3亿?"]
M32 -- 是 --> Drop3["排除"]
M32 -- 否 --> M34["M34: 大涨+流出>5亿+RSI>70?"]
M34 -- 是 --> Drop4["排除"]
M34 -- 否 --> Out(["保留"])
```

图表来源
- [filters.py:82-129](file://filters.py#L82-L129)
- [config.py:101-112](file://config.py#L101-L112)

章节来源
- [filters.py:82-129](file://filters.py#L82-L129)
- [config.py:101-112](file://config.py#L101-L112)
- [tests/test_filters_L1.py:75-121](file://tests/test_filters_L1.py#L75-L121)

### L2快筛：filter_pool_L2()
- 输入
  - pool_A: L1通过的股票列表
- 输出
  - pool_B: 通过L2的股票列表（按板块强度排序后截断至 POOL_B_MAX）
  - pool_T3: 排除记录列表（每条记录附带排除原因）
- 六级排除优先级（首条命中即排除）
  1) 涨停排除：change_pct ≥ LIMIT_UP_PCT
  2) 龙虎榜过热：lhb_net_buy > 3亿 AND margin_day_chg > 10%
  3) M14超买：kdj_j > 110 AND rsi_6 > 85 AND change_pct > 0
  4) 5日主力流出：main_flow_5d < -1亿（加强：当日主力净流出也触发）
  5) M25集中度：同板块占比 ≥ 30%（当前简化实现，实际计算在评分层）
  6) PE≤0：仅记录T3，不排除
- 排序与容量
  - 按 sector_rank 升序（越小越强），再按 score_total 降序
  - 截断至 POOL_B_MAX

```mermaid
flowchart TD
In(["进入L2"]) --> R1["1. 涨停排除"]
R1 --> |命中| T3A["加入T3并跳过"]
R1 --> |未命中| R2["2. 龙虎榜过热"]
R2 --> |命中| T3B["加入T3并跳过"]
R2 --> |未命中| R3["3. M14超买"]
R3 --> |命中| T3C["加入T3并跳过"]
R3 --> |未命中| R4["4. 5日主力流出"]
R4 --> |命中| T3D["加入T3并跳过"]
R4 --> |未命中| R5["5. M25集中度"]
R5 --> |命中| T3E["加入T3并跳过"]
R5 --> |未命中| R6["6. PE<=0(仅记录)"]
R6 --> Pass["进入pool_B"]
Pass --> Sort["按板块强度与总分排序"]
Sort --> Cap["截断至POOL_B_MAX"]
Cap --> Out(["返回 pool_B, pool_T3"])
```

图表来源
- [filters.py:248-338](file://filters.py#L248-L338)
- [config.py:36-43](file://config.py#L36-L43)

章节来源
- [filters.py:248-338](file://filters.py#L248-L338)
- [config.py:36-43](file://config.py#L36-L43)
- [tests/test_filters_L2.py:46-108](file://tests/test_filters_L2.py#L46-L108)

### T3排除记录与返回值结构
- 返回值
  - pool_B: 通过L2的股票列表
  - pool_T3: 被排除的股票列表（用于审计与回溯）
- 记录字段
  - 每个被排除的Stock对象会写入 l4_reason 字段，值为形如 "L2_涨停排除" 的描述字符串，便于定位原因
- 设计要点
  - 即使某条规则“仅记录不排除”，也会写入T3以便追踪（例如PE≤0）

章节来源
- [filters.py:248-338](file://filters.py#L248-L338)
- [models.py:146-156](file://models.py#L146-L156)

### MACD零轴上规则（L1内部）
- 条件：DIF > 0 且 (DIF > DEA 或 涨幅在 BREAKOUT_LOW~BREAKOUT_HIGH 之间)
- 作用：确保趋势处于相对强势区间

章节来源
- [filters.py:217-241](file://filters.py#L217-L241)
- [config.py:32-34](file://config.py#L32-L34)

## 依赖关系分析
- filters.py 依赖
  - models.Stock：统一数据对象，所有筛选逻辑只读写此对象
  - config：阈值、权重、辅助函数（如 get_kdj_trigger）
- pipeline.py 作为编排者，将 market_status 传入 L1，并在后续阶段使用
- tests 覆盖关键路径与边界条件

```mermaid
graph LR
F["filters.py"] --> M["models.py"]
F --> C["config.py"]
P["pipeline.py"] --> F
T1["tests/test_filters_L1.py"] --> F
T2["tests/test_filters_L2.py"] --> F
```

图表来源
- [filters.py:1-338](file://filters.py#L1-L338)
- [models.py:17-167](file://models.py#L17-L167)
- [config.py:1-299](file://config.py#L1-L299)
- [pipeline.py:40-114](file://pipeline.py#L40-L114)
- [tests/test_filters_L1.py:1-136](file://tests/test_filters_L1.py#L1-L136)
- [tests/test_filters_L2.py:1-108](file://tests/test_filters_L2.py#L1-L108)

章节来源
- [filters.py:1-338](file://filters.py#L1-L338)
- [models.py:17-167](file://models.py#L17-L167)
- [config.py:1-299](file://config.py#L1-L299)
- [pipeline.py:40-114](file://pipeline.py#L40-L114)
- [tests/test_filters_L1.py:1-136](file://tests/test_filters_L1.py#L1-L136)
- [tests/test_filters_L2.py:1-108](file://tests/test_filters_L2.py#L1-L108)

## 性能与批量处理建议
- 向量化与预过滤
  - 对空值字段进行快速剔除（如 ma5/ma20/dif/dea/main_net_flow 为空直接丢弃），减少后续判断开销
- 短路逻辑
  - 多级条件采用“早失败早返回”策略，避免不必要的浮点比较
- 内存与拷贝
  - 尽量原地标记（如设置临时标志位）而非频繁创建新列表；仅在必要时切片截断
- 排序优化
  - L2结束后仅对 pool_B 排序，且优先使用稳定键（sector_rank）以减少二次排序成本
- 批量处理
  - 以批次方式调用 filter_pool_L1/filter_pool_L2，避免单次过大列表导致峰值内存
- 日志与采样
  - 对大规模样本抽样打印中间统计（各Stage通过率、T3原因分布），便于监控异常

[本节为通用指导，不直接分析具体文件]

## 故障排查与调试指南
- 常见问题
  - 结果为空：检查是否因均线空头、MACD零轴下、前缀排除等导致全部淘汰
  - T3过多：关注涨停、龙虎榜过热、M14超买、5日主力流出等高频原因
  - 容量不足：确认 POOL_A_MIN/L1_TARGET_MIN 阈值是否过于严格
- 定位手段
  - 查看 pool_T3 中每条记录的 l4_reason 字段，快速定位排除原因
  - 在 _check_stage1/_check_stage2/_check_stage3 与 _check_L2_exclusion 处增加日志输出
  - 使用单元测试构造典型场景（参考 tests/ 下的用例）复现问题
- 回归验证
  - 调整阈值后运行对应测试用例，确保行为符合预期

章节来源
- [filters.py:132-241](file://filters.py#L132-L241)
- [filters.py:295-338](file://filters.py#L295-L338)
- [models.py:146-156](file://models.py#L146-L156)
- [tests/test_filters_L1.py:45-136](file://tests/test_filters_L1.py#L45-L136)
- [tests/test_filters_L2.py:46-108](file://tests/test_filters_L2.py#L46-L108)

## 结论
- L1宽筛通过“前置排除 + 三级兜底”保障候选池规模与质量；L2快筛以“六级优先级”快速剔除高风险标的。
- T3记录提供了完整的可追溯性，便于复盘与调参。
- market_status 目前主要在评分阶段生效；如需在L1引入市场状态，可通过 get_kdj_trigger 或新增分支实现。

[本节为总结性内容，不直接分析具体文件]

## 附录：扩展与自定义

### 新增筛选条件（示例）
- 在 L1 新增前置规则
  - 在 _apply_pre_exclusions() 中添加新的 if 分支，满足条件则 continue 跳过
  - 在 config.py 中新增阈值常量，供新规则引用
- 在 L2 新增排除级别
  - 在 _check_L2_exclusion() 中插入新的优先级分支，返回对应的中文原因
  - 在 config.py 中定义相应阈值

章节来源
- [filters.py:82-129](file://filters.py#L82-L129)
- [filters.py:295-338](file://filters.py#L295-L338)
- [config.py:1-299](file://config.py#L1-L299)

### 修改阈值
- 在 config.py 中集中维护阈值（如 MAIN_FLOW_FALLBACK、LIMIT_UP_PCT、L2_M14_KDJ_J 等）
- 修改后运行对应测试用例，确保行为一致

章节来源
- [config.py:14-43](file://config.py#L14-L43)
- [tests/test_filters_L1.py:45-136](file://tests/test_filters_L1.py#L45-L136)
- [tests/test_filters_L2.py:46-108](file://tests/test_filters_L2.py#L46-L108)

### 关于 market_status 的集成建议
- 当前 L1 未使用该参数；建议在需要时将 KDJ 自适应触发线引入L1判断（例如在均线或MACD分支中加入市场状态敏感阈值）
- 使用 config.get_kdj_trigger(market_status) 获取不同市场的触发线，保持与评分层一致

章节来源
- [config.py:218-234](file://config.py#L218-L234)
- [pipeline.py:40-114](file://pipeline.py#L40-L114)