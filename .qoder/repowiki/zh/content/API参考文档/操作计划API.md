# 操作计划API

<cite>
**本文引用的文件**
- [planner.py](file://planner.py)
- [models.py](file://models.py)
- [config.py](file://config.py)
- [scoring.py](file://scoring.py)
- [veto.py](file://veto.py)
- [data_transformer.py](file://data_transformer.py)
- [tests/test_planner.py](file://tests/test_planner.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与复杂度](#性能与复杂度)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录：自定义配置与执行建议](#附录自定义配置与执行建议)

## 简介
本文件为“操作计划生成模块”的完整API文档，聚焦于 generate_plans() 函数及其内部算法。内容覆盖：
- 建仓价计算策略（MA5锚定机制与价格区间）
- 四层次损计算与风险管理体系
- 三档止盈策略（评分查表法与ATR约束）
- 仓位管理算法（波动率折减、集中度调整与观察期折减）
- OperationPlan对象结构与字段含义
- 自定义配置方法（止损/止盈参数、仓位控制策略）
- 与K线数据和技术指标的关联
- 执行指导与风险管理建议

## 项目结构
操作计划生成位于L3/L4流程之后，输入为通过筛选与评分的股票池，输出为每只股票的操作计划。关键文件职责如下：
- planner.py：操作计划生成主逻辑（generate_plans及内部计算函数）
- models.py：Stock与OperationPlan等核心数据结构定义
- config.py：全局阈值、权重、查表与辅助函数
- scoring.py：L3评分与缠论动态模式写入（影响计划修正）
- veto.py：L4否决规则（影响最终进入计划的标的）
- data_transformer.py：技术指标计算（如ATR），供上游使用
- tests/test_planner.py：操作计划相关用例验证

```mermaid
graph TB
A["数据源与指标<br/>data_transformer.py"] --> B["评分与缠论模式<br/>scoring.py"]
B --> C["否决过滤<br/>veto.py"]
C --> D["操作计划生成<br/>planner.py"]
D --> E["结果模型<br/>models.py"]
D --> F["全局配置<br/>config.py"]
```

图表来源
- [planner.py:1-50](file://planner.py#L1-L50)
- [scoring.py:24-92](file://scoring.py#L24-L92)
- [veto.py:21-51](file://veto.py#L21-L51)
- [data_transformer.py:288-324](file://data_transformer.py#L288-L324)
- [models.py:169-218](file://models.py#L169-L218)
- [config.py:117-176](file://config.py#L117-L176)

章节来源
- [planner.py:1-50](file://planner.py#L1-L50)
- [models.py:169-218](file://models.py#L169-L218)
- [config.py:117-176](file://config.py#L117-L176)

## 核心组件
- generate_plans(final_pool, klines_dict=None) → List[OperationPlan]
  - 遍历final_pool，逐只调用内部函数生成单只计划，并累计板块分配与总分配用于集中度约束。
- _generate_single_plan(stock, klines_dict, sector_allocations, total_allocated)
  - 依次计算：建仓价→止损位→三档止盈→仓位→持股天数，填充OperationPlan。
- _calc_anchor_price(stock)
  - MA5锚定：若现价≤MA5×1.03则锚定为现价，否则锚定为MA5；建仓区间为锚定价±1%。
- _calc_stop_loss(stock, entry_high, klines)
  - 四层取max（最保守）：ATR止损、支撑位、硬底线、MA20兜底；再受3%-10%幅度约束。
- _calc_take_profit(stock, entry_high)
  - 基于评分查表得到TP系数，结合缠论模式修正；后续可叠加ATR上限约束（见附录）。
- _calc_position(stock, plan, sector_allocations, total_allocated)
  - 基础查表→波动率折减→集中度折减→观察期折减→缠论仓位上限→三约束（单只≤12%、同板块≤25%、现金≥10%）。

章节来源
- [planner.py:19-103](file://planner.py#L19-L103)
- [planner.py:106-126](file://planner.py#L106-L126)
- [planner.py:128-192](file://planner.py#L128-L192)
- [planner.py:195-232](file://planner.py#L195-L232)
- [planner.py:235-318](file://planner.py#L235-L318)
- [models.py:169-218](file://models.py#L169-L218)
- [config.py:117-176](file://config.py#L117-L176)

## 架构总览
操作计划生成的端到端流程如下：

```mermaid
sequenceDiagram
participant L4 as "L4否决(veto.py)"
participant PL as "计划生成(planner.py)"
participant CFG as "配置(config.py)"
participant MOD as "模型(models.py)"
participant DT as "指标(data_transformer.py)"
L4-->>PL : final_pool(通过否决的股票)
PL->>PL : 初始化sector_allocations,total_allocated
loop 对每只股票
PL->>PL : _generate_single_plan()
PL->>PL : _calc_anchor_price()
PL->>DT : 读取klines(可选)
PL->>PL : _calc_stop_loss(entry_high,klines)
PL->>PL : _calc_take_profit(entry_high)
PL->>PL : _calc_position(sector_allocations,total_allocated)
PL->>CFG : get_hold_days_by_score(score_total)
PL-->>MOD : 返回OperationPlan
PL->>PL : 更新sector_allocations,total_allocated
end
PL-->>L4 : 返回plans
```

图表来源
- [planner.py:19-103](file://planner.py#L19-L103)
- [config.py:237-282](file://config.py#L237-L282)
- [data_transformer.py:288-324](file://data_transformer.py#L288-L324)
- [models.py:169-218](file://models.py#L169-L218)

## 详细组件分析

### 建仓价计算（MA5锚定机制与价格区间）
- 锚定价选择：
  - 若现价 ≤ MA5 × 1.03：锚定价 = 现价
  - 否则：锚定价 = MA5
- 建仓区间：
  - entry_low = round(anchor × 0.99, 2)
  - entry_high = round(anchor × 1.01, 2)
- 设计意图：在价格贴近或低于短期均线时以现价锚定，避免追高；偏离较大时回落到MA5附近入场。

```mermaid
flowchart TD
Start(["开始"]) --> Check["判断 price <= ma5*1.03 ?"]
Check --> |是| AnchorPrice["anchor = price"]
Check --> |否| AnchorMA5["anchor = ma5"]
AnchorPrice --> Range["entry_low=round(anchor*0.99,2)<br/>entry_high=round(anchor*1.01,2)"]
AnchorMA5 --> Range
Range --> End(["结束"])
```

图表来源
- [planner.py:106-126](file://planner.py#L106-L126)
- [planner.py:75-79](file://planner.py#L75-L79)

章节来源
- [planner.py:106-126](file://planner.py#L106-L126)
- [planner.py:75-79](file://planner.py#L75-L79)

### 四层次损计算与风险管理体系
- 四层止损（取最大值，即最保守）：
  1) ATR止损：entry_high − atr_14 × ATR_STOP_MULT
  2) 支撑位止损：近20日最低价 × (1 − SUPPORT_BUFFER)
  3) 硬底线：entry_high × HARD_FLOOR
  4) MA20兜底：ma20 × MA20_FLOOR_MULT
- 幅度约束：止损幅度被限制在 STOP_LOSS_MIN_PCT ~ STOP_LOSS_MAX_PCT 之间（默认3%~10%）。
- 风险体系要点：
  - 多因子融合降低单一信号失效风险
  - 幅度约束防止过紧或过宽导致频繁触发或风险暴露过大
  - 支持位缓冲避免贴低假破

```mermaid
flowchart TD
S(["开始"]) --> M1["方法1: ATR止损"]
S --> M2["方法2: 支撑位止损"]
S --> M3["方法3: 硬底线"]
S --> M4["方法4: MA20兜底"]
M1 --> Max["取max(可用方法)"]
M2 --> Max
M3 --> Max
M4 --> Max
Max --> Clamp{"止损幅度是否在3%~10%?"}
Clamp --> |否| Adjust["按最小/最大幅度收紧或放宽"]
Clamp --> |是| Return["返回(stop_loss, stop_loss_pct)"]
Adjust --> Return
```

图表来源
- [planner.py:128-192](file://planner.py#L128-L192)
- [config.py:144-159](file://config.py#L144-L159)

章节来源
- [planner.py:128-192](file://planner.py#L128-L192)
- [config.py:144-159](file://config.py#L144-L159)

### 三档止盈策略（评分查表法与ATR约束）
- 评分查表：
  - 根据 score_total 查 TP_SCORE_MAP 获取三档系数 (TP1, TP2, TP3)
  - 对应目标价：tp_i = entry_high × 系数[i]
- 缠论修正：
  - bullish：止盈上调（乘数 > 1）
  - bearish/top_divergence：止盈下调（乘数 < 1）
- ATR约束（建议实现）：
  - 可将 tp3 上限设为 min(entry_high + ATR×3, 阻力位)，以规避过度乐观的目标价
  - 当前代码未强制该上限，可在外部封装中追加校验

```mermaid
flowchart TD
TStart(["开始"]) --> Lookup["score_total查表得(tp1_ratio,tp2_ratio,tp3_ratio)"]
Lookup --> Calc["tp1=entry_high*r1<br/>tp2=entry_high*r2<br/>tp3=entry_high*r3"]
Calc --> ChanMode{"chan_dynamic_mode"}
ChanMode --> |bullish| Bull["tp*=CHAN_BULLISH_TP_MULT"]
ChanMode --> |bearish| Bear["tp*=CHAN_BEARISH_TP_MULT"]
ChanMode --> |top_divergence| TopDiv["tp*=CHAN_TOP_DIV_TP_MULT"]
ChanMode --> |空| Keep["保持不变"]
Bull --> TReturn["返回(tp1,tp2,tp3)"]
Bear --> TReturn
TopDiv --> TReturn
Keep --> TReturn
```

图表来源
- [planner.py:195-232](file://planner.py#L195-L232)
- [config.py:135-142](file://config.py#L135-L142)

章节来源
- [planner.py:195-232](file://planner.py#L195-L232)
- [config.py:135-142](file://config.py#L135-L142)

### 仓位管理算法（波动率折减、集中度调整与观察期折减）
- 基础仓位：根据 score_total 查 POSITION_MAP
- 波动率折减：
  - 计算 atr_pct = atr_14 / price
  - >3%：×VOLATILITY_MULT_HIGH（默认0.5）
  - 2%~3%：×VOLATILITY_MULT_MED（默认0.8）
  - <2%：×VOLATILITY_MULT_LOW（默认1.0，不记录）
- 集中度折减：
  - 当同板块已有分配时，按已分配比例相对25%上限进行线性折减，最低保留10%
- 观察期折减：
  - 首次建仓且无缠论模式时，×OBSERVATION_POSITION_MULT（默认0.6）
- 缠论仓位修正：
  - bearish：按评分查表限定仓位上限
  - top_divergence：固定上限（默认2%）
- 三约束：
  - 单只≤12%
  - 同板块≤25%
  - 现金≥10%（总分配≤90%）

```mermaid
flowchart TD
PStart(["开始"]) --> Base["查表基础仓位"]
Base --> Vol["波动率折减(按atr_pct分档)"]
Vol --> Conc["集中度折减(同板块已分配)"]
Conc --> Obs["观察期折减(首次建仓)"]
Obs --> ChanPos["缠论仓位上限(bearish/top_div)"]
ChanPos --> C1["约束1: 单只≤12%"]
C1 --> C2["约束2: 同板块≤25%"]
C2 --> C3["约束3: 现金≥10%"]
C3 --> PReturn["返回position与明细字符串"]
```

图表来源
- [planner.py:235-318](file://planner.py#L235-L318)
- [config.py:120-176](file://config.py#L120-L176)

章节来源
- [planner.py:235-318](file://planner.py#L235-L318)
- [config.py:120-176](file://config.py#L120-L176)

### OperationPlan对象结构与字段含义
- code/name：标的标识
- entry_low/entry_high/anchor_price：建仓区间与锚定价
- stop_loss/stop_loss_pct：止损价与止损幅度（百分比）
- tp1/tp2/tp3：三档止盈价
- max_position：最大仓位比例（小数）
- hold_days：建议持股天数
- position_detail：仓位计算明细说明
- chan_mode：缠论修正模式
- score_total：综合评分

章节来源
- [models.py:169-218](file://models.py#L169-L218)

## 依赖关系分析
- planner.py 依赖：
  - models.Stock、models.OperationPlan
  - config 中的查表与阈值
  - 可选 klines_dict（用于支撑位止损）
- scoring.py 提供 chan_dynamic_mode 与 score_total，间接影响计划修正与持仓天数
- data_transformer.py 提供ATR等技术指标，供上游填充到 Stock.atr_14
- veto.py 决定哪些股票进入 final_pool，从而进入计划生成阶段

```mermaid
graph LR
SC["scoring.py"] --> PL["planner.py"]
VETO["veto.py"] --> PL
DT["data_transformer.py"] --> SC
CFG["config.py"] --> PL
MOD["models.py"] --> PL
```

图表来源
- [planner.py:1-50](file://planner.py#L1-L50)
- [scoring.py:24-92](file://scoring.py#L24-L92)
- [veto.py:21-51](file://veto.py#L21-L51)
- [data_transformer.py:288-324](file://data_transformer.py#L288-L324)
- [config.py:117-176](file://config.py#L117-L176)
- [models.py:169-218](file://models.py#L169-L218)

章节来源
- [planner.py:1-50](file://planner.py#L1-L50)
- [scoring.py:24-92](file://scoring.py#L24-L92)
- [veto.py:21-51](file://veto.py#L21-L51)
- [data_transformer.py:288-324](file://data_transformer.py#L288-L324)
- [config.py:117-176](file://config.py#L117-L176)
- [models.py:169-218](file://models.py#L169-L218)

## 性能与复杂度
- 时间复杂度：
  - generate_plans：O(N)，N为final_pool规模
  - 单只计划：常数时间（查表、简单算术、少量列表切片）
- 空间复杂度：
  - O(N) 存储plans
  - 额外字典 sector_allocations 与 total_allocated 跟踪分配
- 优化建议：
  - 批量预计算ATR/均线等技术指标，减少重复计算
  - 将查表函数缓存（score→值映射）以提升吞吐

[本节为通用性能讨论，无需具体文件引用]

## 故障排查指南
- 常见异常与定位：
  - anchor_price为0或None：检查price/ma5是否缺失
  - 止损幅度越界：确认ATR_STOP_MULT、SUPPORT_BUFFER、HARD_FLOOR、MA20_FLOOR_MULT与STOP_LOSS_MIN/MAX_PCT配置
  - 止盈不合理：核对TP_SCORE_MAP与缠论修正系数
  - 仓位超限：检查POSITION_MAP、波动率折减、集中度折减与三约束
- 测试用例参考：
  - 建仓价、ATR止损、支撑位止损、多层止损取max、止损幅度约束、三档止盈、基础仓位查表、波动率折减、仓位约束、bearish仓位上限

章节来源
- [tests/test_planner.py:52-195](file://tests/test_planner.py#L52-L195)

## 结论
操作计划生成模块以“评分驱动+多因子风控”为核心，通过MA5锚定建仓、四层次损、三档止盈与多维度仓位控制，形成稳健的交易计划。缠论模式作为动态修正因子，进一步贴合趋势与结构变化。建议在实盘中结合ATR上限约束与资金曲线监控，持续校准参数。

[本节为总结性内容，无需具体文件引用]

## 附录：自定义配置与执行建议

### 自定义配置方法
- 止损/止盈参数调整
  - ATR_STOP_MULT：调整ATR止损敏感度
  - SUPPORT_BUFFER/RESISTANCE_BUFFER：支撑/阻力缓冲
  - HARD_FLOOR/MA20_FLOOR_MULT：硬底线与均线兜底强度
  - STOP_LOSS_MIN_PCT/STOP_LOSS_MAX_PCT：止损幅度边界
  - TP_SCORE_MAP：不同评分区间的三档止盈系数
- 仓位控制策略修改
  - POSITION_MAP/HOLD_DAYS_MAP：评分→仓位/持股天数的映射
  - VOLATILITY_*：波动率折减档位与系数
  - SECTOR_MAX_POSITION_PCT/SINGLE_STOCK_MAX_POSITION/M26_CASH_RESERVE：集中度与现金保留
  - OBSERVATION_POSITION_MULT：观察期折减
  - CHAN_*：缠论模式修正系数与仓位上限

章节来源
- [config.py:117-213](file://config.py#L117-L213)

### 与K线数据与技术指标的关联
- K线数据用途：
  - 支撑位止损：使用近20日最低价
  - ATR计算：由data_transformer.calculate_atr_from_klines提供
- 技术指标应用：
  - MA5/MA20：锚定与兜底
  - ATR(14)：波动率度量与止损/止盈约束
  - MACD/KDJ/RSI：评分与缠论模式判定（间接影响计划修正）

章节来源
- [planner.py:158-172](file://planner.py#L158-L172)
- [data_transformer.py:288-324](file://data_transformer.py#L288-L324)
- [scoring.py:302-357](file://scoring.py#L302-L357)

### 执行指导与风险管理建议
- 执行顺序：
  - 先确定entry_high，再计算止损与止盈，最后确定仓位
- 风险控制：
  - 严格遵循止损幅度约束与三约束
  - 在高波动环境下优先采用更保守的ATR倍数与仓位折减
  - 关注缠论模式修正，尤其在bearish/top_divergence下降低预期收益与仓位
- 复盘与调参：
  - 统计各模式的胜率与盈亏比，微调TP_SCORE_MAP与波动率折减档位
  - 结合资金曲线评估集中度折减与观察期折减效果

[本节为通用执行建议，无需具体文件引用]