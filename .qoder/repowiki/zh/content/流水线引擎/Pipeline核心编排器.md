# Pipeline核心编排器

<cite>
**本文引用的文件**   
- [pipeline.py](file://pipeline.py)
- [filters.py](file://filters.py)
- [scoring.py](file://scoring.py)
- [veto.py](file://veto.py)
- [planner.py](file://planner.py)
- [report.py](file://report.py)
- [models.py](file://models.py)
- [config.py](file://config.py)
- [run.py](file://run.py)
- [technical_indicators.py](file://technical_indicators.py)
- [tests/test_pipeline.py](file://tests/test_pipeline.py)
</cite>

## 目录
1. [引言](#引言)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与可扩展性](#性能与可扩展性)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录：配置与使用示例](#附录配置与使用示例)

## 引言
本文件系统化文档化 Pipeline 类的核心编排器设计，覆盖以下关键主题：
- 流水线阶段划分机制：L1宽筛、L2快筛、L3评分、L4否决、操作计划生成、报告生成的完整执行流程
- 状态管理机制：PoolSnapshot中间结果快照的数据结构与持久化策略
- 错误处理与异常恢复：各阶段的失败处理逻辑与容错策略
- 生命周期管理：从初始化到执行的完整过程
- 实例化配置选项与使用示例
- 性能监控与调试工具使用方法

## 项目结构
本项目采用分层模块化组织方式：
- 数据层：数据源适配、字段映射、校验与转换（由 run.py 和 data_transformer/field_mapper 等模块负责）
- 业务层（Layer 3）：筛选、评分、否决、计划、报告
- 模型与配置：统一数据结构 Stock、OperationPlan、PoolSnapshot；全局参数集中管理于 config.py

```mermaid
graph TB
subgraph "入口"
RUN["run.py<br/>双入口模式"]
end
subgraph "Pipeline编排"
PIPE["pipeline.py<br/>Pipeline.run()"]
end
subgraph "业务阶段"
L1["filters.py<br/>filter_pool_L1/L2"]
L3["scoring.py<br/>score_pool_L3"]
L4["veto.py<br/>apply_L4_vetoes"]
PLAN["planner.py<br/>generate_plans"]
RPT["report.py<br/>generate_reports"]
end
subgraph "模型与配置"
MODELS["models.py<br/>Stock/OperationPlan/PoolSnapshot"]
CFG["config.py<br/>全局常量/查表函数"]
TECH["technical_indicators.py<br/>衍生指标计算"]
end
RUN --> PIPE
PIPE --> L1
PIPE --> L3
PIPE --> L4
PIPE --> PLAN
PIPE --> RPT
L1 --> MODELS
L3 --> MODELS
L4 --> MODELS
PLAN --> MODELS
RPT --> MODELS
L3 --> CFG
L4 --> CFG
PLAN --> CFG
TECH --> L3
TECH --> L4
```

图表来源
- [pipeline.py:25-114](file://pipeline.py#L25-L114)
- [filters.py:26-290](file://filters.py#L26-L290)
- [scoring.py:25-96](file://scoring.py#L25-L96)
- [veto.py:22-52](file://veto.py#L22-L52)
- [planner.py:19-49](file://planner.py#L19-L49)
- [report.py:17-65](file://report.py#L17-L65)
- [models.py:17-329](file://models.py#L17-L329)
- [config.py:12-326](file://config.py#L12-L326)
- [technical_indicators.py:151-200](file://technical_indicators.py#L151-L200)

章节来源
- [run.py:73-134](file://run.py#L73-L134)
- [pipeline.py:25-114](file://pipeline.py#L25-L114)

## 核心组件
- Pipeline：核心编排器，串联 L1→L2→L3→L4→计划→报告，维护 PoolSnapshot 中间快照
- filters：实现 L1宽筛（三级兜底）与 L2快筛（6级优先级排除）
- scoring：实现 L3九维加权评分及多项修正（M50/M51/M22/M12b）
- veto：实现 L4否决规则（含缠论相关否决）
- planner：根据最终池生成建仓/止损/止盈/仓位/持股天数等操作计划
- report：输出候选池与次日计划的 Markdown 以及各阶段 JSON 快照
- models：定义 Stock、OperationPlan、PoolSnapshot 等核心数据结构
- config：集中管理阈值、权重、查表函数与 YAML 动态覆盖
- technical_indicators：提供 ADX/DI、MFI、M12b、M45、M46 等衍生指标计算

章节来源
- [pipeline.py:25-114](file://pipeline.py#L25-L114)
- [filters.py:26-290](file://filters.py#L26-L290)
- [scoring.py:25-96](file://scoring.py#L25-L96)
- [veto.py:22-52](file://veto.py#L22-L52)
- [planner.py:19-49](file://planner.py#L19-L49)
- [report.py:17-65](file://report.py#L17-L65)
- [models.py:17-329](file://models.py#L17-L329)
- [config.py:12-326](file://config.py#L12-L326)
- [technical_indicators.py:151-200](file://technical_indicators.py#L151-L200)

## 架构总览
Pipeline 的端到端执行序列如下：

```mermaid
sequenceDiagram
participant CLI as "run.py"
participant P as "Pipeline"
participant F as "filters.py"
participant S as "scoring.py"
participant V as "veto.py"
participant PL as "planner.py"
participant R as "report.py"
participant M as "models.py"
participant C as "config.py"
participant T as "technical_indicators.py"
CLI->>P : 调用 run(stocks, market_status, klines_dict, date_str)
P->>F : filter_pool_L1(stocks, market_status)
F-->>P : pool_A
P->>F : filter_pool_L2(pool_A)
F-->>P : pool_B, pool_T3
P->>S : score_pool_L3(pool_B, market_status, klines_dict)
S->>C : 读取权重/阈值
S->>T : 计算衍生指标(如ADX/M12b/M45/M46)
S-->>P : pool_C
P->>V : apply_L4_vetoes(pool_C, klines_dict)
V->>C : 读取否决阈值
V-->>P : final_pool, vetoed_pool
P->>PL : generate_plans(final_pool, klines_dict)
PL->>C : 查表(仓位/止盈/持股天数)
PL-->>P : plans
P->>R : generate_reports(snapshot, output_dir, date_str)
R-->>CLI : 返回文件路径字典
P-->>CLI : 返回 plans
```

图表来源
- [pipeline.py:42-114](file://pipeline.py#L42-L114)
- [filters.py:26-290](file://filters.py#L26-L290)
- [scoring.py:25-96](file://scoring.py#L25-L96)
- [veto.py:22-52](file://veto.py#L22-L52)
- [planner.py:19-49](file://planner.py#L19-L49)
- [report.py:17-65](file://report.py#L17-L65)
- [config.py:12-326](file://config.py#L12-L326)
- [technical_indicators.py:151-200](file://technical_indicators.py#L151-L200)

## 详细组件分析

### Pipeline 类与生命周期
- 初始化
  - 构造时创建输出目录与 PoolSnapshot 中间快照对象
- 运行入口
  - run(): 顺序执行 L1→L2→L3→L4→计划→报告，每步将中间结果写入 snapshot
  - run_phase1(): 仅做数据获取与转换，输出 raw_data.json
  - run_phase2(): 从 raw_data.json 重建 Stock 列表并执行 run()
- 生命周期要点
  - 空输入快速返回
  - 任一阶段结果为空则提前终止并记录日志
  - 报告生成后返回操作计划列表

```mermaid
classDiagram
class Pipeline {
+string output_dir
+PoolSnapshot snapshot
+run(stocks, market_status, klines_dict, date_str) OperationPlan[]
+run_phase1(raw_data_by_source, priority_sources) string
+run_phase2(raw_data_path, market_status, klines_dict, date_str) OperationPlan[]
}
class PoolSnapshot {
+list pool_a
+list pool_b
+list pool_t3
+list pool_c
+list vetoed
+list final
+list plans
}
Pipeline --> PoolSnapshot : "持有中间快照"
```

图表来源
- [pipeline.py:25-114](file://pipeline.py#L25-L114)
- [models.py:304-323](file://models.py#L304-L323)

章节来源
- [pipeline.py:25-114](file://pipeline.py#L25-L114)
- [models.py:304-323](file://models.py#L304-L323)

### L1宽筛（三级兜底）
- 前置排除：M4/M30/M32/M34 四类高风险信号优先剔除
- Stage1严格：主板+非ST、均线方向、主力净流入、流通市值、MACD零轴上
- Stage2兜底：放宽主力净流入阈值
- Stage3去资金流：移除主力净流入条件，确保候选池不枯竭
- 截断至 POOL_A_MAX

```mermaid
flowchart TD
Start(["进入L1"]) --> Pre["应用前置排除(M4/M30/M32/M34)"]
Pre --> S1["Stage1严格过滤"]
S1 --> CheckA{"pool_A < POOL_A_MIN ?"}
CheckA -- 是 --> S2["Stage2放宽主力流"]
CheckA -- 否 --> TruncA["截断至POOL_A_MAX"]
S2 --> CheckB{"pool_A < L1_TARGET_MIN ?"}
CheckB -- 是 --> S3["Stage3移除主力流条件"]
CheckB -- 否 --> TruncA
S3 --> TruncA
TruncA --> End(["返回pool_A"])
```

图表来源
- [filters.py:26-79](file://filters.py#L26-L79)
- [filters.py:82-127](file://filters.py#L82-L127)
- [filters.py:130-212](file://filters.py#L130-L212)
- [config.py:12-48](file://config.py#L12-L48)

章节来源
- [filters.py:26-79](file://filters.py#L26-L79)
- [filters.py:82-127](file://filters.py#L82-L127)
- [filters.py:130-212](file://filters.py#L130-L212)
- [config.py:12-48](file://config.py#L12-L48)

### L2快筛（6级优先级排除）
- 逐级检查：涨停、龙虎榜过热、M14超买、5日主力流出、集中度、PE<=0（仅记录）
- 按板块强度排序并截断至 POOL_B_MAX
- 同时输出 pool_T3 排除记录

```mermaid
flowchart TD
Start(["进入L2"]) --> ForEach["遍历pool_A"]
ForEach --> Rule1{"涨停?"}
Rule1 -- 是 --> T3["加入pool_T3并记录原因"]
Rule1 -- 否 --> Rule2{"龙虎榜过热?"}
Rule2 -- 是 --> T3
Rule2 -- 否 --> Rule3{"M14超买?"}
Rule3 -- 是 --> T3
Rule3 -- 否 --> Rule4{"5日主力流出?"}
Rule4 -- 是 --> T3
Rule4 -- 否 --> Rule5{"集中度>=30%?"}
Rule5 -- 是 --> T3
Rule5 -- 否 --> Rule6{"PE<=0? (仅记录)"}
Rule6 --> Pass["加入pool_B"]
Pass --> Sort["按板块强度排序"]
Sort --> Trunc["截断至POOL_B_MAX"]
Trunc --> End(["返回pool_B,pool_T3"])
```

图表来源
- [filters.py:246-290](file://filters.py#L246-L290)
- [filters.py:293-336](file://filters.py#L293-L336)
- [config.py:36-48](file://config.py#L36-L48)

章节来源
- [filters.py:246-290](file://filters.py#L246-L290)
- [filters.py:293-336](file://filters.py#L293-L336)
- [config.py:36-48](file://config.py#L36-L48)

### L3评分（九维加权与修正）
- 维度：板块强度、MACD、KDJ、RSI、资金流、5日趋势、次日风险、集中度、缠论结构
- 权重与满分来自 config，归一化后加权求和
- 修正机制：
  - M50：DIF在[-1,+1]区间时总分×0.8
  - M51：板块日跌幅<-5%时板块分贡献归零
  - M22：金叉后短期涨幅不足扣减MACD贡献
  - M12b：60日涨跌幅获利盘惩罚（高/极高）
- 输出 pool_C（截断至 POOL_C_MAX）

```mermaid
flowchart TD
Start(["进入L3"]) --> ScoreDims["计算9维得分"]
ScoreDims --> M39["计算M39资金分级与修正"]
M39 --> Weighted["计算8维与9维加权总分"]
Weighted --> M50["应用M50修正"]
M50 --> M51["应用M51修正"]
M51 --> M22["应用M22假金叉修正"]
M22 --> M12b["应用M12b获利盘惩罚"]
M12b --> Sort["按总分降序排列"]
Sort --> Trunc["截断至POOL_C_MAX"]
Trunc --> End(["返回pool_C"])
```

图表来源
- [scoring.py:25-96](file://scoring.py#L25-L96)
- [scoring.py:426-470](file://scoring.py#L426-L470)
- [scoring.py:473-579](file://scoring.py#L473-L579)
- [config.py:53-118](file://config.py#L53-L118)
- [technical_indicators.py:151-187](file://technical_indicators.py#L151-L187)

章节来源
- [scoring.py:25-96](file://scoring.py#L25-L96)
- [scoring.py:426-470](file://scoring.py#L426-L470)
- [scoring.py:473-579](file://scoring.py#L473-L579)
- [config.py:53-118](file://config.py#L53-L118)
- [technical_indicators.py:151-187](file://technical_indicators.py#L151-L187)

### L4否决（11条原版+4条新增）
- 否决规则包括：涨停出货、强制清仓、诱多陷阱、MACD死叉无保护、均线空头、资金技术矛盾（评分减半）、大宗折价（待接入）、顶背驰、下跌趋势、假金叉、DIF穿透、板块回吐、涨停高换手
- 首条触发即标记否决并记录原因
- 支持缠论否决（需要K线数据）

```mermaid
flowchart TD
Start(["进入L4"]) --> ForEach["遍历pool_C"]
ForEach --> CheckRules["逐条检查否决规则"]
CheckRules --> AnyTrigger{"是否触发否决?"}
AnyTrigger -- 是 --> Mark["标记l4_vetoed/l4_reason并加入vetoed"]
AnyTrigger -- 否 --> Keep["保留至final_pool"]
Mark --> Next["继续下一条股票"]
Keep --> Next
Next --> End(["返回final_pool,vetoed_pool"])
```

图表来源
- [veto.py:22-52](file://veto.py#L22-L52)
- [veto.py:55-125](file://veto.py#L55-L125)
- [veto.py:128-149](file://veto.py#L128-L149)
- [veto.py:152-189](file://veto.py#L152-L189)
- [veto.py:192-248](file://veto.py#L192-L248)
- [veto.py:251-301](file://veto.py#L251-L301)
- [config.py:122-139](file://config.py#L122-L139)
- [technical_indicators.py:190-200](file://technical_indicators.py#L190-L200)

章节来源
- [veto.py:22-52](file://veto.py#L22-L52)
- [veto.py:55-125](file://veto.py#L55-L125)
- [veto.py:128-149](file://veto.py#L128-L149)
- [veto.py:152-189](file://veto.py#L152-L189)
- [veto.py:192-248](file://veto.py#L192-L248)
- [veto.py:251-301](file://veto.py#L251-L301)
- [config.py:122-139](file://config.py#L122-L139)
- [technical_indicators.py:190-200](file://technical_indicators.py#L190-L200)

### 操作计划生成
- 建仓锚定价：MA5或现价
- 止损位：四层取最保守（ATR、支撑位、硬底线、MA20），并约束幅度在3%-10%
- 三档止盈：基于评分查表，结合缠论模式修正
- 仓位计算：查表基础仓位 × 波动率折减 × 集中度折减 × 观察期折减，受单只/同板块/现金保留三重约束
- 持股天数：基于评分查表

```mermaid
flowchart TD
Start(["进入计划生成"]) --> Anchor["计算锚定价"]
Anchor --> StopLoss["计算止损(四层取max, 约束3%-10%)"]
StopLoss --> TakeProfit["计算三档止盈(评分查表+缠论修正)"]
TakeProfit --> Position["计算仓位(查表+折减+约束)"]
Position --> HoldDays["确定持股天数(评分查表)"]
HoldDays --> End(["返回OperationPlan"])
```

图表来源
- [planner.py:19-49](file://planner.py#L19-L49)
- [planner.py:106-126](file://planner.py#L106-L126)
- [planner.py:128-192](file://planner.py#L128-L192)
- [planner.py:195-232](file://planner.py#L195-L232)
- [planner.py:235-318](file://planner.py#L235-L318)
- [config.py:144-200](file://config.py#L144-L200)

章节来源
- [planner.py:19-49](file://planner.py#L19-L49)
- [planner.py:106-126](file://planner.py#L106-L126)
- [planner.py:128-192](file://planner.py#L128-L192)
- [planner.py:195-232](file://planner.py#L195-L232)
- [planner.py:235-318](file://planner.py#L235-L318)
- [config.py:144-200](file://config.py#L144-L200)

### 报告生成与快照持久化
- 输出目录结构：pools/{date}/ 保存各阶段池快照JSON；daily/{date}/ 保存候选池与次日计划Markdown
- 快照字段：包含代码、名称、价格、评分、M39等级、缠论模式、否决原因等关键字段
- 报告内容：
  - candidate_pool.md：T1通过、T2否决、T3排除记录
  - tomorrow_plan.md：每只标的的建仓区间、止损、止盈、仓位、持股天数

```mermaid
flowchart TD
Start(["进入报告生成"]) --> MkDirs["创建pools/daily目录"]
MkDirs --> SaveJson["保存pool_a/b/t3/c/vetoed为JSON"]
SaveJson --> GenCandidate["生成candidate_pool.md"]
GenCandidate --> GenPlan["生成tomorrow_plan.md"]
GenPlan --> End(["返回文件路径字典"])
```

图表来源
- [report.py:17-65](file://report.py#L17-L65)
- [report.py:68-100](file://report.py#L68-L100)
- [report.py:103-153](file://report.py#L103-L153)
- [report.py:156-186](file://report.py#L156-L186)
- [models.py:304-323](file://models.py#L304-L323)

章节来源
- [report.py:17-65](file://report.py#L17-L65)
- [report.py:68-100](file://report.py#L68-L100)
- [report.py:103-153](file://report.py#L103-L153)
- [report.py:156-186](file://report.py#L156-L186)
- [models.py:304-323](file://models.py#L304-L323)

## 依赖关系分析
- Pipeline 对 filters/scoring/veto/planner/report 存在强耦合，但通过 Stock/OperationPlan/PoolSnapshot 解耦数据形态
- scoring/veto/planner 大量依赖 config 中的阈值与查表函数
- scoring/veto 在需要时使用 technical_indicators 进行衍生指标计算
- run.py 作为双入口，协调数据获取、转换与流水线执行

```mermaid
graph LR
PIPE["pipeline.py"] --> FIL["filters.py"]
PIPE --> SCR["scoring.py"]
PIPE --> VET["veto.py"]
PIPE --> PLA["planner.py"]
PIPE --> REP["report.py"]
SCR --> CFG["config.py"]
VET --> CFG
PLA --> CFG
SCR --> TECH["technical_indicators.py"]
VET --> TECH
PIPE --> MOD["models.py"]
FIL --> MOD
SCR --> MOD
VET --> MOD
PLA --> MOD
REP --> MOD
```

图表来源
- [pipeline.py:25-114](file://pipeline.py#L25-L114)
- [filters.py:26-290](file://filters.py#L26-L290)
- [scoring.py:25-96](file://scoring.py#L25-L96)
- [veto.py:22-52](file://veto.py#L22-L52)
- [planner.py:19-49](file://planner.py#L19-L49)
- [report.py:17-65](file://report.py#L17-L65)
- [models.py:17-329](file://models.py#L17-L329)
- [config.py:12-326](file://config.py#L12-L326)
- [technical_indicators.py:151-200](file://technical_indicators.py#L151-L200)

章节来源
- [pipeline.py:25-114](file://pipeline.py#L25-L114)
- [filters.py:26-290](file://filters.py#L26-L290)
- [scoring.py:25-96](file://scoring.py#L25-L96)
- [veto.py:22-52](file://veto.py#L22-L52)
- [planner.py:19-49](file://planner.py#L19-L49)
- [report.py:17-65](file://report.py#L17-L65)
- [models.py:17-329](file://models.py#L17-L329)
- [config.py:12-326](file://config.py#L12-L326)
- [technical_indicators.py:151-200](file://technical_indicators.py#L151-L200)

## 性能与可扩展性
- 阶段裁剪：L1/L2/L3/L4均设置最大池容量，避免后续阶段计算压力过大
- 早期短路：任一阶段结果为空立即终止，减少无效计算
- 指标复用：technical_indicators 提供向量化/批量计算能力，便于扩展更多衍生指标
- 配置驱动：YAML可覆盖默认阈值与权重，便于A/B测试与策略调优
- 建议优化点：
  - 对大池场景引入并行批处理（如多线程/进程池）
  - 缓存 K线衍生指标以减少重复计算
  - 将否决规则与评分维度抽象为插件式策略，便于热插拔

[本节为通用指导，无需具体文件引用]

## 故障排查指南
- 常见空结果问题
  - L1为空：检查前置排除与Stage1条件是否过严，适当调整阈值
  - L2为空：核查涨停/龙虎榜/超买/资金流出等排除规则
  - L3为空：确认K线数据完整性与衍生指标可用性
  - L4为空：关注缠论否决与资金技术矛盾导致的评分减半
- 日志定位
  - 使用 logging 输出各阶段数量变化，快速定位瓶颈
- 快照与报告
  - 检查 outputs/pools/{date}/ 下JSON是否生成，核对关键字段
  - 查看 outputs/daily/{date}/ 下Markdown报告，验证计划合理性
- 单元测试参考
  - 集成测试覆盖了完整流水线、数据源回退与双入口模式

章节来源
- [pipeline.py:61-114](file://pipeline.py#L61-L114)
- [report.py:17-65](file://report.py#L17-L65)
- [tests/test_pipeline.py:91-205](file://tests/test_pipeline.py#L91-L205)

## 结论
Pipeline 以清晰的分阶段编排为核心，配合严格的阈值与权重体系，实现了从宽筛到精选再到交易计划的自动化闭环。其状态快照与报告输出提供了良好的可观测性与可追溯性。通过配置驱动与衍生指标引擎，系统具备良好的可扩展性与调参灵活性。

[本节为总结性内容，无需具体文件引用]

## 附录：配置与使用示例

### Pipeline 实例化与运行
- 基本用法
  - 直接传入 stocks 列表与可选的 klines_dict、market_status、date_str
  - 指定 output_dir 控制报告与快照输出位置
- 双入口模式
  - Phase1：仅数据获取与转换，输出 raw_data.json
  - Phase2：从 raw_data.json 重建 Stock 并执行流水线

章节来源
- [pipeline.py:34-41](file://pipeline.py#L34-L41)
- [pipeline.py:116-158](file://pipeline.py#L116-L158)
- [pipeline.py:160-198](file://pipeline.py#L160-L198)
- [run.py:73-134](file://run.py#L73-L134)

### 配置项概览
- 池容量：POOL_A_MAX、POOL_A_MIN、POOL_B_MAX、POOL_C_MAX、L1_TARGET_MIN
- 过滤阈值：成交额、流通市值、主力流、涨停判定、L2各项阈值
- 评分权重与满分：板块、MACD、KDJ、RSI、资金流、趋势、风险、集中度、缠论
- 否决参数：M32/M34/M21/M43等
- 计划参数：止损倍数、硬底线、MA20兜底、止损幅度约束、仓位约束、波动率折减
- 缠论参数：模式修正系数、bearish/top_divergence仓位上限、顶背驰参数
- YAML覆盖：支持运行时加载 config.yaml 覆盖上述常量

章节来源
- [config.py:12-326](file://config.py#L12-L326)
- [config.py:337-544](file://config.py#L337-L544)

### 使用示例（参考测试）
- 集成测试展示了：
  - 完整流水线执行与断言
  - 数据源回退（westock→tdx）
  - 双入口Phase1/Phase2流程

章节来源
- [tests/test_pipeline.py:91-205](file://tests/test_pipeline.py#L91-L205)