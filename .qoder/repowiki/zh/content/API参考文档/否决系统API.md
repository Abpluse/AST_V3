# 否决系统API

<cite>
**本文引用的文件**   
- [veto.py](file://veto.py)
- [models.py](file://models.py)
- [config.py](file://config.py)
- [pipeline.py](file://pipeline.py)
- [report.py](file://report.py)
- [tests/test_veto.py](file://tests/test_veto.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能考虑](#性能考虑)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录](#附录)

## 简介
本文件为“否决系统模块”的API文档，聚焦于L4否决层对通过L3评分的股票执行11条否决规则。文档覆盖：
- apply_L4_vetoes() 函数与11条否决规则的判断逻辑、触发条件
- M21保护机制的工作原理
- 缠论否决规则M60/M61的应用场景与K线数据的作用
- 否决池 vetoed_pool 的数据结构与否决原因记录格式
- 否决规则的自定义扩展方法（新增条件与修改逻辑）
- 性能优化策略与大容量数据处理技巧
- 否决结果的统计与分析方法

## 项目结构
否决系统位于独立模块 veto.py，被流水线 pipeline.py 在L4阶段调用；Stock模型定义在 models.py；阈值参数集中在 config.py；报告输出使用 report.py；单元测试位于 tests/test_veto.py。

```mermaid
graph TB
subgraph "否决系统"
V["veto.py<br/>apply_L4_vetoes + 11条规则"]
end
subgraph "数据模型"
M["models.py<br/>Stock对象(含l4_vetoed/l4_reason)"]
C["config.py<br/>否决/评分/缠论参数"]
end
subgraph "流水线集成"
P["pipeline.py<br/>L4阶段调用否决"]
R["report.py<br/>输出否决结果"]
end
T["tests/test_veto.py<br/>用例验证11条规则"]
P --> V
V --> M
V --> C
P --> R
T --> V
```

图表来源
- [veto.py:21-51](file://veto.py#L21-L51)
- [models.py:146-150](file://models.py#L146-L150)
- [config.py:99-114](file://config.py#L99-L114)
- [pipeline.py:95-99](file://pipeline.py#L95-L99)
- [report.py:89-147](file://report.py#L89-L147)
- [tests/test_veto.py:1-204](file://tests/test_veto.py#L1-L204)

章节来源
- [veto.py:1-243](file://veto.py#L1-L243)
- [models.py:17-151](file://models.py#L17-L151)
- [config.py:99-114](file://config.py#L99-L114)
- [pipeline.py:95-99](file://pipeline.py#L95-L99)
- [report.py:89-147](file://report.py#L89-L147)
- [tests/test_veto.py:1-204](file://tests/test_veto.py#L1-L204)

## 核心组件
- apply_L4_vetoes(pool_C, klines_dict=None)
  - 输入：pool_C为L3通过的股票列表；klines_dict为可选的K线字典，键为股票代码，值为K线序列
  - 输出：(final_pool, vetoed_pool)，前者为通过L4的股票，后者为被否决的股票（附带否决原因）
  - 行为：逐条检查11条规则，首条触发即标记否决并记录原因
- _check_veto_rules(stock, klines_dict)
  - 内部规则编排器，按顺序评估M32、M34、M30、MACD死叉+M21、均线空头、M47修正、M48占位、M60顶背驰、M61下跌趋势、M22假金叉、M43 DIF穿透
- 专用规则函数
  - _check_macd_death_cross(stock)：MACD死叉判定与M21保护放行
  - _check_m60_top_divergence(stock, klines_dict)：缠论顶背驰否决（简化实现）
  - _check_m61_down_trend(stock, klines_dict)：缠论下跌趋势否决（简化实现）
  - _check_m22_false_golden_cross(stock)：假金叉否决
  - _check_m43_dif_penetration(stock, klines_dict)：DIF穿透否决（柱缩比例）

章节来源
- [veto.py:21-51](file://veto.py#L21-L51)
- [veto.py:54-116](file://veto.py#L54-L116)
- [veto.py:119-140](file://veto.py#L119-L140)
- [veto.py:143-162](file://veto.py#L143-L162)
- [veto.py:165-180](file://veto.py#L165-L180)
- [veto.py:183-205](file://veto.py#L183-L205)
- [veto.py:208-242](file://veto.py#L208-L242)

## 架构总览
否决系统在流水线中的位置如下：L1宽筛 → L2快筛 → L3评分 → L4否决 → 操作计划 → 报告。L4阶段由 apply_L4_vetoes 完成，并将否决结果写入 Stock.l4_vetoed 与 Stock.l4_reason，同时返回 vetoed_pool 供快照与报告使用。

```mermaid
sequenceDiagram
participant Pipe as "Pipeline.run()"
participant L3 as "score_pool_L3()"
participant L4 as "apply_L4_vetoes()"
participant Rules as "_check_veto_rules()"
participant Snap as "PoolSnapshot.vetoed/final"
participant Rep as "generate_reports()"
Pipe->>L3 : 传入pool_B与klines_dict
L3-->>Pipe : pool_C
Pipe->>L4 : 传入pool_C与klines_dict
L4->>Rules : 逐条检查11条规则
Rules-->>L4 : 返回第一条触发的否决原因或空串
L4-->>Pipe : (final_pool, vetoed_pool)
Pipe->>Snap : 保存final与vetoed
Pipe->>Rep : 生成报告(包含否决原因)
```

图表来源
- [pipeline.py:86-99](file://pipeline.py#L86-L99)
- [veto.py:21-51](file://veto.py#L21-L51)
- [veto.py:54-116](file://veto.py#L54-L116)
- [report.py:89-147](file://report.py#L89-L147)

## 详细组件分析

### API：apply_L4_vetoes
- 功能：对L3候选池执行11条否决规则，返回通过池与被否决池
- 关键行为：
  - 遍历pool_C，调用内部规则编排器
  - 若触发任一否决规则，设置 stock.l4_vetoed=True 与 stock.l4_reason=原因字符串，并加入vetoed_pool
  - 否则加入final_pool
- 返回值：(final_pool, vetoed_pool)

章节来源
- [veto.py:21-51](file://veto.py#L21-L51)

### 11条否决规则详解

#### 规则1：M32 涨停出货
- 触发条件：当日涨幅≥9.5% 且主力净流出<-3亿
- 作用：识别高位放量出货风险
- 数据来源：change_pct、main_net_flow
- 配置参考：M32_MAIN_FLOW=-3e8

章节来源
- [veto.py:66-69](file://veto.py#L66-L69)
- [config.py:102-103](file://config.py#L102-L103)

#### 规则2：M34 强制清仓
- 触发条件：当日涨幅>0 且5日主力净流出<-5亿 且 RSI_6>70
- 作用：捕捉短期强势但资金大幅流出的危险信号
- 数据来源：change_pct、main_flow_5d、rsi_6
- 配置参考：M34_FLOW_5D=-5e8、M34_RSI=70

章节来源
- [veto.py:71-75](file://veto.py#L71-L75)
- [config.py:105-107](file://config.py#L105-L107)

#### 规则3：M30 诱多陷阱
- 触发条件：公告情感为“利好” 且 主力净流出<-3亿
- 作用：防范利好消息下的主力派发
- 数据来源：news_sentiment、main_net_flow

章节来源
- [veto.py:77-80](file://veto.py#L77-L80)

#### 规则4：MACD死叉 + M21保护
- 触发条件：DIF<DEA 且 MACD柱<0；若无M21保护则否决
- M21保护原理：当主力净流入绝对值 > max(3亿, |DIF|×1亿) 时放行
- 数据来源：dif、dea、macd_hist、main_net_flow
- 配置参考：M21_BASE_THRESHOLD=3e8

章节来源
- [veto.py:82-84](file://veto.py#L82-L84)
- [veto.py:119-140](file://veto.py#L119-L140)
- [config.py:109-111](file://config.py#L109-L111)

#### 规则5：均线空头排列
- 触发条件：MA5<MA10<MA20
- 作用：过滤整体下行趋势标的
- 数据来源：ma5、ma10、ma20

章节来源
- [veto.py:86-89](file://veto.py#L86-L89)

#### 规则6：M47 资金技术矛盾（非否决，评分减半）
- 触发条件：m39_level∈{A+, A, B, B-} 且 DIF<0
- 作用：资金面与技术面不一致时降低评分权重（不进入否决池）
- 数据来源：m39_level、dif、score_total

章节来源
- [veto.py:91-95](file://veto.py#L91-L95)

#### 规则7：M48 大宗折价
- 状态：占位逻辑，当前跳过（待接入数据源）

章节来源
- [veto.py:97-98](file://veto.py#L97-L98)

#### 规则8：M60 顶背驰否决（缠论）
- 触发条件（简化实现）：kdj_j>110 且 dif<2.0
- 说明：完整缠论需要K线数据计算背驰；当前以KDJ+DIF近似替代
- 数据来源：kdj_j、dif；klines_dict用于存在性校验

章节来源
- [veto.py:100-102](file://veto.py#L100-L102)
- [veto.py:143-162](file://veto.py#L143-L162)

#### 规则9：M61 下跌趋势否决（缠论）
- 触发条件（简化实现）：DIF<0 且 MA5<MA10<MA20
- 说明：与规则5重叠，实际执行中规则5先触发
- 数据来源：dif、ma5、ma10、ma20

章节来源
- [veto.py:104-106](file://veto.py#L104-L106)
- [veto.py:165-180](file://veto.py#L165-L180)

#### 规则10：M22 假金叉否决
- 触发条件：DIF>DEA（金叉） 且 当日涨幅<1% 且 日均成交额<1亿
- 作用：识别金叉后动能不足、量能萎缩的弱信号
- 数据来源：dif、dea、change_pct、avg_amount

章节来源
- [veto.py:108-110](file://veto.py#L108-L110)
- [veto.py:183-205](file://veto.py#L183-L205)

#### 规则11：M43 DIF穿透否决
- 触发条件：DIF<0 且 MACD柱显著缩小（|macd_hist|/|dif| < 1-M43_BAR_SHRINK）
- 作用：识别DIF下穿零轴后动能快速衰减的情形
- 数据来源：dif、macd_hist；配置M43_BAR_SHRINK=0.80

章节来源
- [veto.py:112-114](file://veto.py#L112-L114)
- [veto.py:208-242](file://veto.py#L208-L242)
- [config.py:113-114](file://config.py#L113-L114)

### M21保护机制工作原理
- 目的：在MACD死叉出现时，若主力资金仍保持较强流入，则视为可容忍的技术回调而非卖出信号
- 阈值公式：threshold = max(M21_BASE_THRESHOLD, |DIF|×1e8)
- 放行条件：|main_net_flow| > threshold
- 否决条件：|main_net_flow| ≤ threshold 或无法获取资金流

```mermaid
flowchart TD
Start(["进入MACD死叉检查"]) --> CheckData{"DIF/DEA/Hist有效?"}
CheckData --> |否| ExitFalse["返回False(不否决)"]
CheckData --> |是| DeadCross{"DIF<DEA 且 Hist<0 ?"}
DeadCross --> |否| ExitFalse
DeadCross --> |是| CalcTh["计算阈值 = max(3亿, |DIF|×1亿)"]
CalcTh --> FlowCheck{"|main_net_flow| > 阈值 ?"}
FlowCheck --> |是| ExitTrue["返回False(放行)"]
FlowCheck --> |否| ReturnTrue["返回True(否决)"]
```

图表来源
- [veto.py:119-140](file://veto.py#L119-L140)
- [config.py:109-111](file://config.py#L109-L111)

### 缠论否决规则M60/M61应用场景
- M60顶背驰否决：用于识别价格创新高而动能指标未同步创新高的潜在反转点；简化实现以KDJ超买+DIF相对低位近似
- M61下跌趋势否决：用于识别无中枢支撑的下行趋势；简化实现以均线空头+DIF<0近似
- K线数据作用：提供历史序列以精确计算背驰、笔、中枢等缠论要素；当前实现仅做存在性校验，具体计算可在后续升级

章节来源
- [veto.py:143-162](file://veto.py#L143-L162)
- [veto.py:165-180](file://veto.py#L165-L180)

### 否决池 vetoed_pool 数据结构与记录格式
- 组成：Stock对象的列表
- 关键字段：
  - l4_vetoed: True表示被否决
  - l4_reason: 否决原因字符串（如“M32涨停出货”、“MACD死叉(无M21保护)”等）
- 用途：快照持久化、报告展示、统计分析

章节来源
- [models.py:146-150](file://models.py#L146-L150)
- [veto.py:44-47](file://veto.py#L44-L47)
- [pipeline.py:97-98](file://pipeline.py#L97-L98)
- [report.py:136-147](file://report.py#L136-L147)

### K线数据在否决判断中的作用与分析方法
- 参与否决的规则：M60、M61、M43（部分实现）
- 当前实现：
  - M60/M61：仅校验klines_dict是否存在对应代码；具体缠论计算采用简化指标近似
  - M43：基于DIF与MACD柱的比值进行柱缩判断，无需K线序列
- 建议扩展：
  - 引入K线序列计算真实背驰、笔、中枢，提升M60/M61准确性
  - 利用K线计算更稳健的MACD历史序列，完善M43柱缩比例的历史对比

章节来源
- [veto.py:152-162](file://veto.py#L152-L162)
- [veto.py:165-180](file://veto.py#L165-L180)
- [veto.py:208-242](file://veto.py#L208-L242)

### 否决规则的自定义扩展方法
- 新增否决条件步骤：
  1. 在 _check_veto_rules 末尾追加新的规则分支，返回否决原因字符串
  2. 如需复杂计算，新建专用函数（如 _check_xxx），并在主编排器中调用
  3. 将新规则编号纳入注释与测试用例
- 修改判断逻辑步骤：
  1. 定位对应规则分支或专用函数
  2. 调整阈值与条件表达式
  3. 更新 config.py 中的相关常量（如M43_BAR_SHRINK、M21_BASE_THRESHOLD等）
  4. 补充单元测试覆盖边界条件
- 示例路径参考：
  - 新增规则插入点：[veto.py:108-114](file://veto.py#L108-L114)
  - 专用函数模板：[veto.py:183-205](file://veto.py#L183-L205)、[veto.py:208-242](file://veto.py#L208-L242)
  - 配置项位置：[config.py:99-114](file://config.py#L99-L114)

章节来源
- [veto.py:108-114](file://veto.py#L108-L114)
- [veto.py:183-205](file://veto.py#L183-L205)
- [veto.py:208-242](file://veto.py#L208-L242)
- [config.py:99-114](file://config.py#L99-L114)

## 依赖关系分析
- 模块耦合：
  - veto.py 依赖 models.Stock 与 config 常量
  - pipeline.py 在L4阶段调用 veto.apply_L4_vetoes
  - report.py 读取 Stock.l4_vetoed 与 l4_reason 进行输出
- 外部依赖：
  - K线数据通过 klines_dict 注入，支持M60/M61/M43增强判断

```mermaid
graph LR
V["veto.py"] --> M["models.Stock"]
V --> C["config"]
P["pipeline.py"] --> V
R["report.py"] --> M
```

图表来源
- [veto.py:16-18](file://veto.py#L16-L18)
- [pipeline.py:17-18](file://pipeline.py#L17-L18)
- [report.py:89-147](file://report.py#L89-L147)

章节来源
- [veto.py:16-18](file://veto.py#L16-L18)
- [pipeline.py:17-18](file://pipeline.py#L17-L18)
- [report.py:89-147](file://report.py#L89-L147)

## 性能考虑
- 时间复杂度：O(N×R)，N为候选股票数，R为规则数量（固定11条），总体线性
- 空间复杂度：O(N)，存储final_pool与vetoed_pool
- 优化建议：
  - 提前短路：多数规则仅需少量字段，优先检查低成本条件以减少后续计算
  - 批量向量化：对大规模数据可使用pandas/numpy对指标比较进行向量化处理
  - 缓存K线计算：对M60/M61的缠论计算结果进行缓存，避免重复计算
  - I/O优化：klines_dict预加载并按code索引，减少查找开销
  - 并行处理：对pool_C分片并行执行规则检查（注意线程安全与共享状态）

[本节为通用指导，不涉及具体文件分析]

## 故障排查指南
- 常见问题：
  - 缺少K线数据导致M60/M61未生效：确认传入klines_dict包含目标代码
  - M43误判：检查dif与macd_hist符号与比值是否满足柱缩条件
  - M21保护失效：核对main_net_flow与DIF数值量级，确保阈值计算正确
- 调试手段：
  - 打印stock.l4_reason定位触发规则
  - 使用单元测试构造边界条件复现问题
  - 在pipeline日志中查看L4通过率与否决数量

章节来源
- [veto.py:143-162](file://veto.py#L143-L162)
- [veto.py:208-242](file://veto.py#L208-L242)
- [tests/test_veto.py:125-150](file://tests/test_veto.py#L125-L150)
- [tests/test_veto.py:177-189](file://tests/test_veto.py#L177-L189)

## 结论
否决系统通过11条规则对L3候选进行严格筛选，结合M21保护与缠论近似判断，有效过滤高风险标的。其API简洁、可扩展性强，便于后续接入更完善的缠论引擎与K线分析。配合合理的性能优化与统计方法，可满足大容量数据处理需求。

[本节为总结，不涉及具体文件分析]

## 附录

### 否决规则与配置对照表
- M32：涨停出货 → change_pct≥9.5 且 main_net_flow<-3e8
- M34：强制清仓 → change_pct>0 且 main_flow_5d<-5e8 且 rsi_6>70
- M30：诱多陷阱 → news_sentiment="利好" 且 main_net_flow<-3e8
- MACD死叉+M21：DIF<DEA 且 macd_hist<0；|main_net_flow|≤max(3e8,|DIF|×1e8)
- 均线空头：ma5<ma10<ma20
- M47：m39_level∈{A+,A,B,B-} 且 dif<0 → score_total×0.5
- M48：占位
- M60：kdj_j>110 且 dif<2.0（简化）
- M61：dif<0 且 ma5<ma10<ma20（简化）
- M22：dif>dea 且 change_pct<1.0 且 avg_amount<1e8
- M43：dif<0 且 |macd_hist|/|dif| < 1-M43_BAR_SHRINK

章节来源
- [veto.py:66-114](file://veto.py#L66-L114)
- [config.py:102-114](file://config.py#L102-L114)

### 否决结果统计与分析方法
- 统计维度：
  - 各规则触发次数与占比
  - 否决率（vetoed_pool大小/pool_C大小）
  - 不同市场状态下的否决分布
- 分析方法：
  - 汇总l4_reason计数，绘制规则热力图
  - 关联最终评分与否决原因，识别高影响规则
  - 回溯历史否决样本，评估误杀率与收益影响

章节来源
- [pipeline.py:97-99](file://pipeline.py#L97-L99)
- [report.py:136-147](file://report.py#L136-L147)