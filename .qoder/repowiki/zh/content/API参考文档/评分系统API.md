# 评分系统API

<cite>
**本文引用的文件**   
- [scoring.py](file://scoring.py)
- [models.py](file://models.py)
- [config.py](file://config.py)
- [data_transformer.py](file://data_transformer.py)
- [pipeline.py](file://pipeline.py)
- [report.py](file://report.py)
- [filters.py](file://filters.py)
- [tests/test_scoring.py](file://tests/test_scoring.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与可扩展性](#性能与可扩展性)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录：调优与阈值建议](#附录：调优与阈值建议)

## 简介
本文件为“评分系统模块”的完整API文档，聚焦于L3层9维加权评分模型、M39资金分级机制、修正机制（M50/M51/M22）、K线数据处理与技术指标计算、评分结果数据结构与排序规则、市场状态关联逻辑、异常检测与修复方法，以及模型调优指南。所有说明均基于仓库源码实现，便于读者快速定位到具体代码位置。

## 项目结构
评分系统位于L3层，入口函数为 score_pool_L3()，负责：
- 对每只股票进行9维评分（板块强度、MACD、KDJ、RSI、资金流、5日趋势、次日风险、集中度、缠论结构）
- 计算M39资金分级并写入Stock对象
- 执行M50/M51/M22修正
- 按总分降序排列并截断至POOL_C_MAX

```mermaid
graph TB
A["输入: pool_B (<=15只)"] --> B["score_pool_L3()"]
B --> C["各维度评分<br/>_score_sector/_score_macd/_score_kdj/_score_rsi/_score_fund/_score_trend/_score_risk/_score_concentration"]
B --> D["缠论评分 _score_chan(klines_dict, stock)"]
B --> E["M39资金分级 _calc_m39(stock)"]
B --> F["加权计算 _calc_weighted_score(含/不含缠论)"]
B --> G["修正机制<br/>_apply_m50 / _apply_m51 / _apply_m22"]
B --> H["排序并截断至POOL_C_MAX"]
H --> I["输出: pool_C (<=5只)"]
```

图表来源
- [scoring.py:23-92](file://scoring.py#L23-L92)
- [config.py:15-18](file://config.py#L15-L18)

章节来源
- [scoring.py:23-92](file://scoring.py#L23-L92)
- [config.py:15-18](file://config.py#L15-L18)

## 核心组件
- 主入口函数
  - score_pool_L3(pool_B, market_status, klines_dict=None) → List[Stock]
    - 职责：遍历pool_B，逐股完成9维评分、M39分级、加权总分、修正机制、排序与截断
    - 关键参数：market_status用于KDJ自适应触发线；klines_dict用于缠论评分
    - 返回：按score_total降序的前POOL_C_MAX只股票
- 维度评分函数
  - _score_sector(stock) → int
  - _score_macd(stock) → int
  - _score_kdj(stock, market_status) → int
  - _score_rsi(stock) → int
  - _score_fund(stock) → int
  - _score_trend(stock) → int
  - _score_risk(stock) → int
  - _score_concentration(stock) → int
  - _score_chan(klines, stock) → int
- M39资金分级
  - _calc_m39(stock) → (level, base, adjusted)
- 加权与修正
  - _calc_weighted_score(dim_scores, exclude_chan=False) → float
  - _apply_m50(score_total, stock) → (score, triggered)
  - _apply_m51(score_total, dim_scores, stock) → (score, triggered)
  - _apply_m22(score_total, stock) → float

章节来源
- [scoring.py:23-92](file://scoring.py#L23-L92)
- [scoring.py:99-357](file://scoring.py#L99-L357)
- [scoring.py:364-397](file://scoring.py#L364-L397)
- [scoring.py:404-524](file://scoring.py#L404-L524)

## 架构总览
评分系统与上下游的交互如下：
- pipeline.py调用score_pool_L3()，传入market_status和klines_dict
- scoring.py读取config中的权重、阈值、满分等配置
- models.py定义Stock统一数据对象，承载评分结果与中间字段
- data_transformer.py提供K线→技术指标的计算工具（KDJ、RSI、MA、ATR），供上游或扩展使用
- report.py在报告中展示M39等级、缠论模式等信息

```mermaid
sequenceDiagram
participant P as "pipeline.py"
participant S as "scoring.score_pool_L3()"
participant C as "config"
participant M as "models.Stock"
participant T as "data_transformer"
participant R as "report.py"
P->>S : 传入 pool_B, market_status, klines_dict
loop 对每只股票
S->>S : 计算9维评分
S->>T : 可选 : 使用K线计算缠论相关指标
S->>C : 读取权重/阈值/满分
S->>S : 计算M39分级
S->>S : 加权总分(含/不含缠论)
S->>S : 应用M50/M51/M22修正
S->>M : 写入score_8d/score_total/dim_detail/m39_level等
end
S-->>P : 返回排序后的pool_C
P->>R : 生成报告(包含M39/缠论/板块等)
```

图表来源
- [pipeline.py:86](file://pipeline.py#L86)
- [scoring.py:23-92](file://scoring.py#L23-L92)
- [config.py:49-96](file://config.py#L49-L96)
- [models.py:128-145](file://models.py#L128-L145)
- [report.py:119](file://report.py#L119)

## 详细组件分析

### 9维加权评分模型与计算公式
- 维度与权重（总和=1.0）
  - 板块强度 15%
  - MACD 20%
  - KDJ 13%
  - RSI 4%
  - 资金流M39 22%
  - 5日趋势 2%
  - 次日风险 6%
  - 集中度 4%
  - 缠论结构 14%
- 各维度满分
  - 板块18、MACD22、KDJ15、RSI5、资金25、趋势3、风险7、集中度5、缠论14
- 归一化与加权公式
  - 对每个维度：normalized = max(0, score) / max_score
  - 总分 = Σ normalized × weight × 100
  - 支持两种总分：不含缠论的score_8d与含缠论的score_total
- 权重与满分来源于config常量，便于集中调优

章节来源
- [scoring.py:404-448](file://scoring.py#L404-L448)
- [config.py:49-69](file://config.py#L49-L69)

#### 各维度评分规则摘要
- 板块强度（满分18）
  - TOP3或5日涨>2% → 18
  - TOP10 → 12
  - 其他 → 5
- MACD（满分22）
  - 零轴上金叉且有传导（柱递增）→ 22
  - 零轴上金叉无传导 → 17
  - 死叉+反转 → 15
  - 零轴下浅 → 7
  - 零轴下深 → 3
- KDJ（满分15，自适应触发线）
  - J <= trigger → 15
  - trigger < J <= trigger+5 → 10/7（结合DIF>0且主力净流入>0）
  - trigger+5 < J <= trigger+10 → 7/3/0（结合DIF与资金流）
  - J > trigger+10：涨停特例（≥涨停阈值且DIF>0）→ 15；否则根据资金流扣分为-5或-10
  - trigger由market_status决定
- RSI（满分5）
  - 50≤RSI6≤65 → 5
  - 65<RSI6≤75 → 3
  - 其他 → 1
- 资金流（满分25）
  - 5日>5亿 → 25；1~5亿 → 20；0~1亿 → 12；-3~0亿 → 6；-5~-3亿 → 3；<-5亿 → 0
- 5日趋势（满分3）
  - main_flow_5d>0 → 3；否则 → 0
- 次日风险（满分7）
  - |涨幅|<3% → 7；3~5% → 5；5~10% → 2；>10% → 0
- 集中度（满分5）
  - 简化实现：有板块信息得5分，否则2分（完整集中度需全市场分布数据）
- 缠论结构（满分14）
  - 简化实现：趋势类型(0-4)+买卖点(0-5)+中枢位置(0-3)+顶背驰惩罚(-5)，最终max(0, sum)
  - 同时写入chan_dynamic_mode用于后续策略调整

章节来源
- [scoring.py:99-118](file://scoring.py#L99-L118)
- [scoring.py:121-149](file://scoring.py#L121-L149)
- [scoring.py:152-196](file://scoring.py#L152-L196)
- [scoring.py:199-215](file://scoring.py#L199-L215)
- [scoring.py:218-245](file://scoring.py#L218-L245)
- [scoring.py:248-258](file://scoring.py#L248-L258)
- [scoring.py:261-282](file://scoring.py#L261-L282)
- [scoring.py:285-299](file://scoring.py#L285-L299)
- [scoring.py:302-357](file://scoring.py#L302-L357)
- [config.py:71-74](file://config.py#L71-L74)

### M39资金分级机制
- 六级判定（依据当日主力净流入、超大单净流入、龙虎榜净买入、5日主力净流入）
  - A+：三者皆正
  - B-：双正且龙虎榜净卖出>3亿
  - A：双正
  - B：单正
  - C：5日正
  - D：双负
- 基础分：采用资金流维度得分（满分25）
- 修正后分：base × multiplier（multiplier来自M39_MULTIPLIER映射）
- 返回值：(m39_level, fund_base, fund_adj)，并写入Stock对应字段

```mermaid
flowchart TD
Start(["进入_calc_m39"]) --> Read["读取main_net_flow/jumbo_net_flow/lhb_net_buy/main_flow_5d"]
Read --> Judge{"A+/B-/A/B/C/D?"}
Judge --> Base["_score_fund(stock)得到基础分"]
Base --> Multi["查表M39_MULTIPLIER得到乘数"]
Multi --> Adjust["adjusted = base × multiplier"]
Adjust --> Return(["返回(level, base, adjusted)"])
```

图表来源
- [scoring.py:364-397](file://scoring.py#L364-L397)
- [config.py:76-84](file://config.py#L76-L84)

章节来源
- [scoring.py:364-397](file://scoring.py#L364-L397)
- [config.py:76-84](file://config.py#L76-L84)

### 修正机制 M50/M51/M22
- M50：当DIF∈[-1,+1]时，将当前总分乘以0.8（标记m50_triggered=True）
- M51：当板块日跌幅<-5%时，从总分中扣除板块维度的贡献（使板块分归零），标记m51_triggered=True
- M22：若处于金叉状态（DIF>DEA）且近3日累计涨幅<1%，则从总分中减去MACD维度对应的扣分贡献（等价于MACD维度扣5分）。当前实现以change_pct近似代替3日累计涨幅，待数据源接入后完善

```mermaid
flowchart TD
S(["进入修正流程"]) --> M50["_apply_m50: DIF∈[-1,+1]?"]
M50 --> |是| M50Adj["score×0.8; m50_triggered=True"]
M50 --> |否| M51["_apply_m51: 板块日跌幅<-5%?"]
M50Adj --> M51
M51 --> |是| M51Adj["扣除板块贡献; m51_triggered=True"]
M51 --> |否| M22["_apply_m22: 金叉且近3日涨幅<1%?"]
M51Adj --> M22
M22 --> |是| M22Adj["扣除MACD对应贡献(≈扣5分)"]
M22 --> |否| End(["结束"])
M22Adj --> End
```

图表来源
- [scoring.py:451-524](file://scoring.py#L451-L524)
- [config.py:86-96](file://config.py#L86-L96)

章节来源
- [scoring.py:451-524](file://scoring.py#L451-L524)
- [config.py:86-96](file://config.py#L86-L96)

### K线数据处理与技术指标计算
- KDJ计算
  - 窗口周期默认N（如6），RSV=(C-Ln)/(Hn-Ln)×100，K、D平滑迭代，J=3K-2D
- RSI计算
  - 周期默认6，平均上涨/下跌幅度比RS=AvgGain/AvgLoss，RSI=100-100/(1+RS)
- MA计算
  - 简单移动平均，取最近period根收盘价均值
- ATR计算
  - TR=max(H-L, |H-Cprev|, |L-Cprev|)，ATR=TR的period期均值
- 这些工具函数可被上游或扩展模块调用，为评分与风控提供基础指标

章节来源
- [data_transformer.py:180-222](file://data_transformer.py#L180-L222)
- [data_transformer.py:225-267](file://data_transformer.py#L225-L267)
- [data_transformer.py:270-285](file://data_transformer.py#L270-L285)
- [data_transformer.py:288-323](file://data_transformer.py#L288-L323)

### 评分结果的数据结构与排序规则
- Stock对象新增字段（由L3写入）
  - score_8d：不含缠论的加权总分
  - score_total：含缠论的加权总分
  - dim_detail：各维度得分明细字典
  - m39_level：资金分级（A+/A/B-/B/C/D）
  - score_fund_base/score_fund_adj：M39基础分与修正分
  - m50_triggered/m51_triggered：修正触发标志
- 排序与截断
  - 按score_total降序排列
  - 截取前POOL_C_MAX只（默认5）

章节来源
- [models.py:128-145](file://models.py#L128-L145)
- [scoring.py:86-92](file://scoring.py#L86-L92)
- [config.py:15-18](file://config.py#L15-L18)

### 与市场环境状态的关联逻辑
- KDJ自适应触发线
  - strong → 较高触发线（更宽松）
  - neutral → 中等触发线
  - weak → 较低触发线（更严格）
- 通过config.get_kdj_trigger(market_status)获取，影响KDJ评分分支

章节来源
- [scoring.py:167-196](file://scoring.py#L167-L196)
- [config.py:71-74](file://config.py#L71-L74)
- [config.py:219-234](file://config.py#L219-L234)

### 评分异常检测与修复方法
- 缺失值保护
  - 多数维度在字段为None时返回默认分数，避免崩溃
- 数值边界处理
  - 总分经max(0, ...)确保非负
  - 缠论总分max(0, sum)避免负分
- 修正机制作为安全阀
  - M50抑制DIF在[-1,+1]区间的过度乐观
  - M51在板块大跌时剔除板块加分
  - M22在假金叉情形下降低MACD贡献
- 测试覆盖
  - tests/test_scoring.py覆盖了各维度评分、M39分级、M50/M51/M22修正、池容量上限等场景

章节来源
- [scoring.py:133-149](file://scoring.py#L133-L149)
- [scoring.py:302-357](file://scoring.py#L302-L357)
- [scoring.py:451-524](file://scoring.py#L451-L524)
- [tests/test_scoring.py:57-203](file://tests/test_scoring.py#L57-L203)

## 依赖关系分析
- scoring.py依赖
  - models.Stock：统一数据载体
  - config：权重、阈值、满分、乘数、触发线等
  - data_transformer（间接）：K线→技术指标工具
- pipeline.py调用
  - 在L3阶段调用score_pool_L3()，并传入market_status与klines_dict
- report.py消费
  - 展示M39等级、缠论模式、板块信息等

```mermaid
graph LR
SC["scoring.py"] --> MD["models.py"]
SC --> CF["config.py"]
SC --> DT["data_transformer.py"]
PL["pipeline.py"] --> SC
RP["report.py"] --> MD
```

图表来源
- [scoring.py:19-21](file://scoring.py#L19-L21)
- [pipeline.py:86](file://pipeline.py#L86)
- [report.py:119](file://report.py#L119)

章节来源
- [scoring.py:19-21](file://scoring.py#L19-L21)
- [pipeline.py:86](file://pipeline.py#L86)
- [report.py:119](file://report.py#L119)

## 性能与可扩展性
- 时间复杂度
  - 对N只股票，每只进行常数时间的维度评分与修正，整体O(N)
- 空间复杂度
  - 主要存储dim_detail与Stock新增字段，O(N)
- 可扩展点
  - 缠论评分可从简化实现替换为完整引擎（参考_score_chan注释）
  - M22可用真实3日累计涨幅替代change_pct近似
  - 集中度评分可接入全市场板块分布数据实现精确计算

章节来源
- [scoring.py:302-357](file://scoring.py#L302-L357)
- [scoring.py:499-524](file://scoring.py#L499-L524)

## 故障排查指南
- 症状：某维度得分异常低
  - 检查对应字段是否为None（如kdj_j、rsi_6、dif/dea/macd_hist等）
  - 确认数据来源是否已正确填充
- 症状：M50/M51/M22频繁触发导致分数偏低
  - 核查DIF区间、板块日跌幅、金叉与涨幅条件是否符合预期
  - 必要时调整config中的阈值或乘数
- 症状：缠论评分始终为0
  - 检查是否传入klines_dict及stock.code是否存在
  - 确认ma5/ma20/kdj_j等字段是否有效
- 症状：Pool_C数量超过上限
  - 确认config.POOL_C_MAX设置与排序逻辑是否正确执行

章节来源
- [scoring.py:451-524](file://scoring.py#L451-L524)
- [scoring.py:86-92](file://scoring.py#L86-L92)
- [config.py:15-18](file://config.py#L15-L18)

## 结论
评分系统以清晰的9维加权模型为核心，配合M39资金分级与M50/M51/M22修正机制，形成稳健的选股打分流程。通过config集中管理权重与阈值，便于调参与回测；通过Stock统一对象承载评分结果，便于下游消费与报告展示。未来可在缠论评分、M22涨幅统计、集中度计算等方面进一步精细化。

## 附录：调优与阈值建议
- 权重调整
  - 若资金驱动特征显著，可适当提高WEIGHT_FUND，相应降低次要维度权重
  - 若技术面主导，可提高WEIGHT_MACD/WEIGHT_KDJ/WEIGHT_CHAN
- 阈值设置
  - KDJ触发线：根据历史胜率与回撤表现，微调strong/neutral/weak三档
  - M50区间与乘数：在震荡市中适当扩大区间或降低乘数以抑制噪声
  - M51板块跌幅阈值：极端行情下可放宽至-3%以更快剔除弱势板块
  - M22假金叉：引入真实3日累计涨幅，并将惩罚力度与波动率挂钩
- 缠论评分
  - 用完整缠论引擎替换简化实现，提升趋势与买卖点识别精度
- 集中度评分
  - 接入全市场板块分布，实现精确的同板块集中度计算
- 验证方式
  - 使用tests/test_scoring.py构造典型场景，逐步回归验证改动效果

章节来源
- [config.py:49-96](file://config.py#L49-L96)
- [scoring.py:152-196](file://scoring.py#L152-L196)
- [scoring.py:302-357](file://scoring.py#L302-L357)
- [tests/test_scoring.py:57-203](file://tests/test_scoring.py#L57-L203)