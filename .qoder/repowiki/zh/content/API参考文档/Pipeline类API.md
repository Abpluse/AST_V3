# Pipeline类API

<cite>
**本文引用的文件**   
- [pipeline.py](file://pipeline.py)
- [run.py](file://run.py)
- [models.py](file://models.py)
- [report.py](file://report.py)
- [data_transformer.py](file://data_transformer.py)
- [tests/test_pipeline.py](file://tests/test_pipeline.py)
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
10. [附录：使用示例与最佳实践](#附录使用示例与最佳实践)

## 简介
本文件为 Pipeline 类的权威 API 文档，覆盖初始化参数、主入口 run() 的调用模式与约束、双入口 Phase1/Phase2 的数据流转与文件格式、PoolSnapshot 快照保存机制、日志输出格式与调试信息获取方式，并提供完整的使用场景示例与异常处理策略。

## 项目结构
Pipeline 位于 Layer 3（业务逻辑编排层），负责串联 L1→L2→L3→L4→计划生成→报告输出的完整流程；同时提供 Phase1/Phase2 双入口以支持“仅数据获取”和“离线执行流水线”两种工作流。

```mermaid
graph TB
subgraph "Layer 1: 数据获取"
R["run.py<br/>命令行入口"]
end
subgraph "Layer 2: 数据转换"
DT["data_transformer.py<br/>DataTransformer"]
end
subgraph "Layer 3: 业务流水线"
P["pipeline.py<br/>Pipeline"]
F1["filters.py<br/>L1/L2过滤"]
S["scoring.py<br/>L3评分"]
V["veto.py<br/>L4否决"]
PL["planner.py<br/>操作计划"]
end
subgraph "输出"
RP["report.py<br/>报告与快照持久化"]
FS["文件系统<br/>outputs/pools, outputs/daily"]
end
R --> DT
DT --> P
P --> F1
P --> S
P --> V
P --> PL
P --> RP
RP --> FS
```

图表来源
- [pipeline.py:25-114](file://pipeline.py#L25-L114)
- [report.py:17-65](file://report.py#L17-L65)
- [run.py:73-134](file://run.py#L73-L134)
- [data_transformer.py:27-92](file://data_transformer.py#L27-L92)

章节来源
- [pipeline.py:1-245](file://pipeline.py#L1-L245)
- [run.py:1-312](file://run.py#L1-L312)
- [report.py:1-187](file://report.py#L1-L187)
- [data_transformer.py:1-324](file://data_transformer.py#L1-L324)

## 核心组件
- Pipeline：核心编排器，封装 run()/run_phase1()/run_phase2() 三大入口，维护 PoolSnapshot 中间结果。
- models.PoolSnapshot：保存各阶段池快照与最终计划，供报告模块持久化。
- report.generate_reports：将快照写入 outputs/pools/{date}/ 与 outputs/daily/{date}/。
- data_transformer.DataTransformer：在 Phase1 中将原始数据转换为 Stock 列表并序列化到 raw_data.json。

章节来源
- [pipeline.py:25-198](file://pipeline.py#L25-L198)
- [models.py:276-295](file://models.py#L276-L295)
- [report.py:17-65](file://report.py#L17-L65)
- [data_transformer.py:27-92](file://data_transformer.py#L27-L92)

## 架构总览
下图展示 Pipeline 内部方法调用链与数据流向，包括双入口模式与快照持久化。

```mermaid
sequenceDiagram
participant CLI as "CLI/调用方"
participant P as "Pipeline"
participant DT as "DataTransformer"
participant F as "filters/scoring/veto/planner"
participant R as "report.generate_reports"
participant FS as "文件系统"
Note over CLI,P : 模式A：直接运行完整流水线
CLI->>P : run(stocks, market_status, klines_dict, date_str)
P->>F : L1/L2/L3/L4/计划
F-->>P : 各阶段池与计划
P->>R : generate_reports(snapshot, output_dir, date_str)
R->>FS : 写入 outputs/pools/{date}/*.json 与 outputs/daily/{date}/*.md
Note over CLI,P : 模式B：分两阶段
CLI->>P : run_phase1(raw_data_by_source, priority_sources)
P->>DT : transform(...)
DT-->>P : List[Stock]
P->>FS : 写入 outputs/raw_data.json
CLI->>P : run_phase2(raw_data_path, market_status, klines_dict, date_str)
P->>FS : 读取 outputs/raw_data.json
P->>P : run(...)
```

图表来源
- [pipeline.py:42-114](file://pipeline.py#L42-L114)
- [pipeline.py:116-198](file://pipeline.py#L116-L198)
- [report.py:17-65](file://report.py#L17-L65)

## 详细组件分析

### Pipeline 类概览
- 初始化参数
  - output_dir: str，默认 "outputs"。用于存放 raw_data.json、pools 快照与 daily 报告。
  - 构造时会创建空的 PoolSnapshot 实例，贯穿整个生命周期。
- 属性
  - snapshot: PoolSnapshot，记录 L1/L2/L3/L4 各阶段池、否决记录与最终计划。

章节来源
- [pipeline.py:34-41](file://pipeline.py#L34-L41)
- [models.py:276-295](file://models.py#L276-L295)

### run() 主入口
- 作用
  - 作为完整流水线的统一入口，依次执行 L1 宽筛 → L2 快筛 → L3 评分 → L4 否决 → 操作计划 → 报告生成。
- 参数
  - stocks: List[Stock]，必需。由 DataTransformer.transform 或 transform_and_validate 产出。
  - market_status: str，可选，默认 "neutral"。大盘状态，影响筛选阈值与评分修正。
  - klines_dict: Optional[Dict[str, list]]，可选，默认 None。K线字典，键为股票代码，值为K线列表。
  - date_str: str，可选，默认 ""。日期字符串，用于报告输出目录命名。
- 返回值
  - List[OperationPlan]，可能为空列表（任一阶段无通过标的时）。
- 关键约束与行为
  - stocks 为空：记录警告并直接返回空列表。
  - 任一步骤结果为空：记录警告并提前终止，返回空列表。
  - 每步完成后更新 snapshot 对应字段，便于后续报告与调试。
- 错误处理
  - 未捕获异常会向上传播；建议调用方对空结果进行分支处理。
- 日志
  - INFO/WARNING 级别日志，包含候选数量与各阶段通过数量。

章节来源
- [pipeline.py:42-114](file://pipeline.py#L42-L114)

#### run() 调用模式与参数规范
- stocks 类型约束
  - 必须为 Stock 对象列表。Stock 字段定义见 models.py。
- market_status 选项
  - 允许值："strong" / "neutral" / "weak"。默认 "neutral"。
- klines_dict 数据结构要求
  - 键：股票代码字符串。
  - 值：K线列表，元素为包含 date/open/high/low/close/volume/amount 等字段的字典。
  - 若传入 None，则 L3/L4 中需要 K线数据的步骤将无法计算相应指标。
- date_str 格式规范
  - 用于输出目录命名，常见格式如 "YYYYMMDD"。若为空，报告模块会使用当前日期。

章节来源
- [pipeline.py:42-114](file://pipeline.py#L42-L114)
- [report.py:33-40](file://report.py#L33-L40)
- [run.py:76](file://run.py#L76)

### run_phase1() 与 run_phase2() 双入口模式
- 适用场景
  - 模式B：先只拉取并转换数据，生成 raw_data.json；随后离线执行流水线，避免重复数据获取。
- run_phase1()
  - 输入：raw_data_by_source（多源原始数据）、priority_sources（可选，数据源优先级）。
  - 行为：调用 DataTransformer.transform 得到 Stock 列表，将其序列化为可 JSON 存储的结构，写入 {output_dir}/raw_data.json。
  - 返回：raw_data.json 的绝对路径。
  - 注意：写入前确保 output_dir 存在。
- run_phase2()
  - 输入：raw_data_path（raw_data.json 路径）、market_status、klines_dict、date_str。
  - 行为：从 raw_data.json 重建 Stock 列表，然后委托 self.run() 执行完整流水线。
  - 返回：List[OperationPlan]。
- raw_data.json 文件格式
  - 顶层为数组，每个元素为一个 Stock 的可序列化字典（字段名与 Stock 一致，非基本类型会被转为字符串或 None）。
  - 该格式保证跨进程/跨机器复用，无需保留 Python 对象。

章节来源
- [pipeline.py:116-158](file://pipeline.py#L116-L158)
- [pipeline.py:160-198](file://pipeline.py#L160-L198)
- [data_transformer.py:45-92](file://data_transformer.py#L45-L92)

### PoolSnapshot 快照保存机制与数据流转
- 快照字段
  - pool_a、pool_b、pool_t3、pool_c、vetoed、final、plans。
- 保存时机
  - run() 每阶段结束后立即写入对应 snapshot 字段。
- 持久化位置
  - report.generate_reports 会将各阶段池与计划写入：
    - outputs/pools/{date}/pool_a.json、pool_b.json、pool_t3.json、pool_c.json、vetoed.json
    - outputs/daily/{date}/candidate_pool.md、tomorrow_plan.md
- 数据流转
  - L1/L2/L3/L4 逐步缩小候选集，最终 plans 由 planner 基于 final 池生成，再由 report 落盘。

章节来源
- [models.py:276-295](file://models.py#L276-L295)
- [pipeline.py:67-114](file://pipeline.py#L67-L114)
- [report.py:17-65](file://report.py#L17-L65)

### 日志输出与调试信息
- 日志配置
  - pipeline.main 与 run.py 均使用 logging.basicConfig 设置 INFO 级别与时间戳+级别+消息格式。
- 关键日志点
  - 启动、各阶段通过数量、报告生成完成、Phase1 完成路径等。
- 调试建议
  - 检查 outputs/pools/{date}/ 下各阶段 JSON 以定位问题。
  - 查看 outputs/daily/{date}/ 下的 candidate_pool.md 与 tomorrow_plan.md 了解最终决策。
  - 若需更细粒度日志，可在调用方调整 logging 级别或增加自定义 handler。

章节来源
- [pipeline.py:221-228](file://pipeline.py#L221-L228)
- [run.py:28-32](file://run.py#L28-32)
- [report.py:17-65](file://report.py#L17-L65)

## 依赖关系分析
- Pipeline 依赖
  - filters.filter_pool_L1/filter_pool_L2
  - scoring.score_pool_L3
  - veto.apply_L4_vetoes
  - planner.generate_plans
  - report.generate_reports
  - models.Stock/OperationPlan/PoolSnapshot
  - data_transformer.DataTransformer（Phase1/Phase2）
- 外部交互
  - 文件系统：raw_data.json、pools 快照、daily 报告。
  - 日志系统：logging。

```mermaid
classDiagram
class Pipeline {
+__init__(output_dir="outputs")
+run(stocks, market_status="neutral", klines_dict=None, date_str="") OperationPlan[]
+run_phase1(raw_data_by_source, priority_sources=None) str
+run_phase2(raw_data_path, market_status="neutral", klines_dict=None, date_str="") OperationPlan[]
-snapshot : PoolSnapshot
}
class PoolSnapshot {
+pool_a : list
+pool_b : list
+pool_t3 : list
+pool_c : list
+vetoed : list
+final : list
+plans : list
}
class DataTransformer {
+transform(raw_data_by_source, priority_sources=None) Stock[]
}
class Report {
+generate_reports(snapshot, output_dir, date_str) dict
}
Pipeline --> PoolSnapshot : "维护"
Pipeline --> DataTransformer : "Phase1/Phase2"
Pipeline --> Report : "生成报告"
```

图表来源
- [pipeline.py:25-198](file://pipeline.py#L25-L198)
- [models.py:276-295](file://models.py#L276-L295)
- [data_transformer.py:27-92](file://data_transformer.py#L27-L92)
- [report.py:17-65](file://report.py#L17-L65)

章节来源
- [pipeline.py:1-245](file://pipeline.py#L1-L245)
- [models.py:1-301](file://models.py#L1-L301)
- [data_transformer.py:1-324](file://data_transformer.py#L1-L324)
- [report.py:1-187](file://report.py#L1-L187)

## 性能与可扩展性
- 早期短路：任一阶段结果为空即终止，减少无效计算。
- 快照落盘：中间结果持久化，便于断点续跑与回溯分析。
- 可扩展点
  - 新增过滤/评分/否决规则可通过 filters/scoring/veto 扩展。
  - 报告模板与字段可通过 report 扩展。
  - 数据源映射与校验通过 data_transformer/field_mapper/data_validator 扩展。

## 故障排查指南
- 常见问题
  - stocks 为空：检查上游数据获取与转换是否成功。
  - klines_dict 缺失或不完整：L3/L4 相关指标无法计算，可能导致通过率下降。
  - 输出目录权限不足：确认 output_dir 可写。
  - Phase2 找不到 raw_data.json：确认路径正确且 Phase1 已成功写入。
- 定位手段
  - 查看 outputs/pools/{date}/ 下各阶段 JSON，核对字段与数量。
  - 查看 outputs/daily/{date}/ 下 Markdown 报告，理解被否决原因与计划细节。
  - 提升日志级别，关注 WARNING/INFO 日志中的数量变化。

章节来源
- [pipeline.py:61-114](file://pipeline.py#L61-L114)
- [report.py:17-65](file://report.py#L17-L65)

## 结论
Pipeline 提供了统一的选股流水线入口与双入口模式，结合 PoolSnapshot 与报告模块实现了完整的中间结果持久化与可视化。通过严格的参数约束与清晰的日志输出，便于在不同环境（在线/离线）下稳定运行与排障。

## 附录：使用示例与最佳实践

### 典型用法一：完整流水线（模式A）
- 步骤
  - 准备 stocks（来自 DataTransformer.transform/transform_and_validate）。
  - 准备 klines_dict（可选但推荐）。
  - 调用 pipeline.run(stocks, market_status, klines_dict, date_str)。
- 参考实现
  - [tests/test_pipeline.py:91-128](file://tests/test_pipeline.py#L91-L128)

章节来源
- [tests/test_pipeline.py:91-128](file://tests/test_pipeline.py#L91-L128)

### 典型用法二：双入口模式（模式B）
- 步骤
  - Phase1：pipeline.run_phase1(raw_data_by_source, priority_sources)，得到 raw_data.json 路径。
  - Phase2：pipeline.run_phase2(raw_data_path, market_status, klines_dict, date_str)，得到操作计划。
- 参考实现
  - [tests/test_pipeline.py:157-205](file://tests/test_pipeline.py#L157-L205)

章节来源
- [tests/test_pipeline.py:157-205](file://tests/test_pipeline.py#L157-L205)

### 错误处理与异常策略
- 空输入处理
  - stocks 为空：run() 返回 []，调用方可据此跳过后续逻辑。
- 阶段空结果
  - 任一阶段结果为空：run() 返回 []，建议调用方打印日志并退出当日流程。
- 文件IO异常
  - Phase1/Phase2 读写 raw_data.json 时可能出现 IO 异常，建议在调用方捕获并提示用户检查路径与权限。
- 日志与诊断
  - 使用 INFO/WARNING 日志快速定位问题；必要时提升日志级别或添加自定义 handler。

章节来源
- [pipeline.py:61-114](file://pipeline.py#L61-L114)
- [pipeline.py:116-198](file://pipeline.py#L116-L198)

### 日志输出格式与调试信息
- 格式
  - 时间戳 + 级别 + 消息，例如：2026-01-01 10:00:00 [INFO] 流水线启动: N 只候选股票
- 关键信息
  - 候选数量、各阶段通过数量、报告生成完成、Phase1 完成路径等。
- 调试建议
  - 优先检查 outputs/pools/{date}/ 与 outputs/daily/{date}/ 的输出文件。
  - 对比不同 market_status 的结果差异，验证阈值与权重是否符合预期。

章节来源
- [pipeline.py:221-228](file://pipeline.py#L221-L228)
- [run.py:28-32](file://run.py#L28-32)
- [report.py:17-65](file://report.py#L17-L65)