# API参考文档

<cite>
**本文引用的文件**   
- [pipeline.py](file://pipeline.py)
- [data_transformer.py](file://data_transformer.py)
- [field_mapper.py](file://field_mapper.py)
- [field_mapping.py](file://field_mapping.py)
- [data_validator.py](file://data_validator.py)
- [filters.py](file://filters.py)
- [scoring.py](file://scoring.py)
- [veto.py](file://veto.py)
- [planner.py](file://planner.py)
- [report.py](file://report.py)
- [models.py](file://models.py)
- [config.py](file://config.py)
- [run.py](file://run.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与并发](#性能与并发)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录：使用示例与最佳实践](#附录使用示例与最佳实践)

## 简介
本API参考文档面向AST_V3选股系统的集成开发者，覆盖Pipeline主入口、数据转换、字段映射、数据校验、筛选过滤、评分算法、否决规则、操作计划生成及报告输出等模块。文档提供方法签名、参数说明、返回值类型、异常处理与错误码约定，并给出典型调用模式与最佳实践建议。

## 项目结构
系统采用分层设计：
- Layer 1 数据获取（由外部数据源适配器负责）
- Layer 2 数据转换（DataTransformer + FieldMapper + DataValidator）
- Layer 3 业务流水线（L1/L2筛选 → L3评分 → L4否决 → 操作计划 → 报告）

```mermaid
graph TB
subgraph "Layer 1"
DS["数据源管理器<br/>get_data_source_manager()"]
end
subgraph "Layer 2"
DT["DataTransformer.transform()"]
FM["FieldMapper.map_field()/map_fields()"]
DV["DataValidator.validate()"]
end
subgraph "Layer 3"
F1["filter_pool_L1()"]
F2["filter_pool_L2()"]
S3["score_pool_L3()"]
V4["apply_L4_vetoes()"]
P["generate_plans()"]
R["generate_reports()"]
end
PIPE["Pipeline.run() / run_phase1() / run_phase2()"]
DS --> DT
DT --> FM
DT --> DV
PIPE --> F1 --> F2 --> S3 --> V4 --> P --> R
```

图表来源
- [pipeline.py:25-114](file://pipeline.py#L25-L114)
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [data_validator.py:15-92](file://data_validator.py#L15-L92)
- [filters.py:26-338](file://filters.py#L26-L338)
- [scoring.py:24-93](file://scoring.py#L24-L93)
- [veto.py:21-52](file://veto.py#L21-L52)
- [planner.py:19-49](file://planner.py#L19-L49)
- [report.py:17-65](file://report.py#L17-L65)

章节来源
- [pipeline.py:25-114](file://pipeline.py#L25-L114)
- [run.py:73-134](file://run.py#L73-L134)

## 核心组件
- Pipeline：流水线编排器，串联L1→L2→L3→L4→计划→报告；支持双入口模式（完整执行/分阶段执行）。
- DataTransformer：多源原始数据到统一Stock对象的组装器，协调FieldMapper与DataValidator。
- FieldMapper：配置驱动的字段映射器，支持候选键名、单位转换器。
- DataValidator：对Stock进行完整性校验，区分阻断性错误与非阻断警告。
- filters：L1宽筛与L2快筛，含前置排除与多级兜底逻辑。
- scoring：L3九维评分与修正机制（M50/M51/M22），资金分级M39。
- veto：L4否决规则（11条），含缠论否决与保护放行。
- planner：操作计划生成（建仓价、止损、三档止盈、仓位、持股天数）。
- report：中间池快照与Markdown报告输出。
- models：核心数据结构（Stock、OperationPlan、ValidationResult、PoolSnapshot等）。
- config：全局阈值、权重、查表与辅助函数。

章节来源
- [models.py:17-301](file://models.py#L17-L301)
- [config.py:12-299](file://config.py#L12-L299)

## 架构总览
```mermaid
sequenceDiagram
participant CLI as "命令行/上层调用"
participant Pipe as "Pipeline"
participant DT as "DataTransformer"
participant FM as "FieldMapper"
participant DV as "DataValidator"
participant F1 as "filter_pool_L1"
participant F2 as "filter_pool_L2"
participant S3 as "score_pool_L3"
participant V4 as "apply_L4_vetoes"
participant PL as "generate_plans"
participant RP as "generate_reports"
CLI->>Pipe : run(stocks, market_status, klines_dict, date_str)
Pipe->>F1 : filter_pool_L1(stocks, market_status)
F1-->>Pipe : pool_A
Pipe->>F2 : filter_pool_L2(pool_A)
F2-->>Pipe : pool_B, pool_T3
Pipe->>S3 : score_pool_L3(pool_B, market_status, klines_dict)
S3-->>Pipe : pool_C
Pipe->>V4 : apply_L4_vetoes(pool_C, klines_dict)
V4-->>Pipe : final_pool, vetoed_pool
Pipe->>PL : generate_plans(final_pool, klines_dict)
PL-->>Pipe : plans
Pipe->>RP : generate_reports(snapshot, output_dir, date_str)
RP-->>CLI : 文件路径列表
Pipe-->>CLI : plans
```

图表来源
- [pipeline.py:42-114](file://pipeline.py#L42-L114)
- [filters.py:26-293](file://filters.py#L26-L293)
- [scoring.py:24-93](file://scoring.py#L24-L93)
- [veto.py:21-52](file://veto.py#L21-L52)
- [planner.py:19-49](file://planner.py#L19-L49)
- [report.py:17-65](file://report.py#L17-L65)

## 详细组件分析

### Pipeline（流水线引擎）
- 类与方法
  - class Pipeline
    - __init__(output_dir: str = "outputs")
      - 参数：output_dir 报告输出目录
      - 行为：初始化输出目录与PoolSnapshot快照对象
    - run(stocks: List[Stock], market_status: str = "neutral", klines_dict: Optional[Dict[str, list]] = None, date_str: str = "") -> List[OperationPlan]
      - 功能：执行完整流水线（L1→L2→L3→L4→计划→报告）
      - 返回：操作计划列表
      - 异常与错误处理：空输入直接返回空列表；各阶段无通过标的时提前终止并记录日志
    - run_phase1(raw_data_by_source: Dict[str, Dict[str, dict]], priority_sources: Optional[List[str]] = None) -> str
      - 功能：仅数据获取与转换，写入raw_data.json
      - 返回：raw_data.json文件路径
    - run_phase2(raw_data_path: str, market_status: str = "neutral", klines_dict: Optional[Dict[str, list]] = None, date_str: str = "") -> List[OperationPlan]
      - 功能：从raw_data.json重建Stock并执行流水线
      - 返回：操作计划列表
  - main(...) 命令行入口函数（用于独立运行）

- 调用模式
  - 模式A：直接传入Stock列表执行完整流程
  - 模式B：先Phase1生成raw_data.json，再Phase2加载并执行

- 关键约束
  - stocks为空则跳过流水线
  - 任一阶段结果为空将提前终止并返回空结果
  - 报告输出至output_dir/pools/{date}与output_dir/daily/{date}

章节来源
- [pipeline.py:25-114](file://pipeline.py#L25-L114)
- [pipeline.py:116-198](file://pipeline.py#L116-L198)
- [pipeline.py:201-245](file://pipeline.py#L201-L245)

### DataTransformer（数据转换器）
- 类与方法
  - class DataTransformer
    - __init__(field_mapper: Optional[FieldMapper] = None, validator: Optional[DataValidator] = None)
    - transform(raw_data_by_source: Dict[str, Dict[str, dict]], priority_sources: Optional[List[str]] = None) -> List[Stock]
      - 输入：按数据源分组的原始数据字典；可选优先级列表
      - 行为：收集所有code，按优先级逐个构建Stock，高优先源优先填充
      - 返回：Stock对象列表
    - transform_and_validate(raw_data_by_source, priority_sources=None) -> List[Stock]
      - 行为：转换后对每个Stock执行校验，记录errors/warnings但不阻断
  - K线派生计算函数（供无法直接映射的字段使用）
    - calculate_kdj_from_klines(klines: List[dict], period: int = 9) -> dict
    - calculate_rsi_from_klines(klines: List[dict], period: int = 6) -> dict
    - calculate_ma_from_klines(klines: List[dict], period: int = 5) -> float
    - calculate_atr_from_klines(klines: List[dict], period: int = 14) -> float

- 注意事项
  - 未提供的字段保持None，后续逻辑需做空值判断
  - 派生指标需要足够长度的K线序列

章节来源
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [data_transformer.py:167-324](file://data_transformer.py#L167-L324)

### FieldMapper（字段映射器）
- 类与方法
  - class FieldMapper
    - __init__(mappings: Optional[dict] = None, converters: Optional[dict] = None)
    - map_field(source_name: str, stock_attr: str, raw_data: dict) -> Optional[Any]
      - 行为：查找候选键名，应用单位转换器，返回第一个非空值
    - map_fields(source_name: str, raw_data: dict, stock_attrs: Optional[list] = None) -> dict
      - 批量映射，返回{stock_attr: value}
    - available_attrs(source_name: str) -> list
      - 获取某数据源可映射的所有Stock属性名
  - 内部转换器_apply_converter(converter_name, value)
    - 支持multiply/divide两种运算

- 配置驱动
  - FIELD_MAPPINGS与CONVERTERS从field_mapping.yaml加载

章节来源
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [field_mapping.py:12-34](file://field_mapping.py#L12-L34)

### DataValidator（数据校验器）
- 类与方法
  - class DataValidator
    - validate(stock: Stock) -> ValidationResult
      - 阻断性错误：code缺失、price缺失或<=0
      - 非阻断警告：ATR/均线/MACD/资金流缺失、异常值范围检测
    - validate_batch(stocks: list) -> list
      - 批量校验，顺序一致返回ValidationResult列表

- 返回模型
  - ValidationResult.errors：阻断性错误列表
  - ValidationResult.warnings：非阻断警告列表
  - ValidationResult.is_valid：是否通过校验

章节来源
- [data_validator.py:15-92](file://data_validator.py#L15-L92)
- [models.py:220-234](file://models.py#L220-L234)

### 筛选函数（L1/L2）
- L1宽筛
  - filter_pool_L1(stocks: List[Stock], market_status: str = "neutral") -> List[Stock]
    - 三级兜底：Stage1严格 → Stage2放宽主力流 → Stage3移除主力流条件
    - 新增前置排除：M4/M30/M32/M34
    - 截断至POOL_A_MAX
- L2快筛
  - filter_pool_L2(pool_A: List[Stock]) -> Tuple[List[Stock], List[Stock]]
    - 6级优先级排除：涨停、龙虎榜过热、M14超买、5日主力流出、集中度、PE<=0（仅记录）
    - 排序取前POOL_B_MAX只

章节来源
- [filters.py:26-242](file://filters.py#L26-L242)
- [filters.py:248-338](file://filters.py#L248-L338)

### 评分算法（L3）
- 主入口
  - score_pool_L3(pool_B: List[Stock], market_status: str = MARKET_NEUTRAL, klines_dict: Optional[Dict[str, list]] = None) -> List[Stock]
    - 九维评分：板块强度、MACD、KDJ、RSI、资金流M39、5日趋势、次日风险、集中度、缠论结构
    - M39资金分级与修正
    - 修正机制：M50（DIF区间降权）、M51（板块大跌归零板块分）、M22（假金叉扣MACD贡献）
    - 返回按总分降序的前POOL_C_MAX只
- 维度评分函数（内部）
  - _score_sector/_score_macd/_score_kdj/_score_rsi/_score_fund/_score_trend/_score_risk/_score_concentration/_score_chan
- 加权与修正
  - _calc_weighted_score(dim_scores, exclude_chan=False) -> float
  - _apply_m50/_apply_m51/_apply_m22

章节来源
- [scoring.py:24-93](file://scoring.py#L24-L93)
- [scoring.py:99-358](file://scoring.py#L99-L358)
- [scoring.py:404-525](file://scoring.py#L404-L525)

### 否决规则（L4）
- 主入口
  - apply_L4_vetoes(pool_C: List[Stock], klines_dict: Optional[dict] = None) -> Tuple[List[Stock], List[Stock]]
    - 逐条检查11条规则，首条触发即标记否决原因
    - 返回final_pool与vetoed_pool
- 规则要点
  - M32涨停出货、M34强制清仓、M30诱多陷阱
  - MACD死叉+M21保护放行
  - 均线空头排列
  - M47资金技术矛盾（评分减半，非否决）
  - M60顶背驰否决、M61下跌趋势否决
  - M22假金叉否决、M43 DIF穿透否决

章节来源
- [veto.py:21-52](file://veto.py#L21-L52)
- [veto.py:54-243](file://veto.py#L54-L243)

### 操作计划生成
- 主入口
  - generate_plans(final_pool: List[Stock], klines_dict: Optional[dict] = None) -> List[OperationPlan]
    - 为每只股票生成建仓价、止损位、三档止盈、仓位比例、持股天数
    - 考虑波动率折减、集中度折减、观察期折减与缠论修正
- 内部计算
  - _calc_anchor_price/_calc_stop_loss/_calc_take_profit/_calc_position/_apply_chan_correction

章节来源
- [planner.py:19-49](file://planner.py#L19-L49)
- [planner.py:52-319](file://planner.py#L52-L319)
- [planner.py:321-359](file://planner.py#L321-L359)

### 报告生成
- 主入口
  - generate_reports(snapshot: PoolSnapshot, output_dir: str = "outputs", date_str: str = "") -> dict
    - 输出：pools/{date}/pool_a/b/c/t3/vetoed.json 与 daily/{date}/candidate_pool.md、tomorrow_plan.md
    - 返回文件路径字典

章节来源
- [report.py:17-65](file://report.py#L17-L65)
- [report.py:68-187](file://report.py#L68-L187)

### 数据模型
- Stock：统一股票对象，包含基础行情、技术指标、资金流向、财务、板块、消息、波动率、缠论模式、评分与校验结果等字段
- OperationPlan：操作计划（建仓区间、止损、止盈、仓位、持股天数、缠论模式、评分）
- ValidationResult：校验结果（errors/warnings/is_valid）
- ChanResult：缠论分析结果（简化版）
- PoolSnapshot：中间池快照（pool_a/b/c/t3/vetoed/final/plans）

章节来源
- [models.py:17-301](file://models.py#L17-L301)

## 依赖关系分析
```mermaid
classDiagram
class Pipeline {
+__init__(output_dir)
+run(stocks, market_status, klines_dict, date_str) OperationPlan[]
+run_phase1(raw_data_by_source, priority_sources) str
+run_phase2(raw_data_path, market_status, klines_dict, date_str) OperationPlan[]
}
class DataTransformer {
+transform(raw_data_by_source, priority_sources) Stock[]
+transform_and_validate(raw_data_by_source, priority_sources) Stock[]
}
class FieldMapper {
+map_field(source_name, stock_attr, raw_data) Any
+map_fields(source_name, raw_data, stock_attrs) dict
+available_attrs(source_name) list
}
class DataValidator {
+validate(stock) ValidationResult
+validate_batch(stocks) list
}
class Filters {
+filter_pool_L1(stocks, market_status) Stock[]
+filter_pool_L2(pool_A) (Stock[], Stock[])
}
class Scoring {
+score_pool_L3(pool_B, market_status, klines_dict) Stock[]
}
class Veto {
+apply_L4_vetoes(pool_C, klines_dict) (Stock[], Stock[])
}
class Planner {
+generate_plans(final_pool, klines_dict) OperationPlan[]
}
class Report {
+generate_reports(snapshot, output_dir, date_str) dict
}
class Models {
<<dataclasses>>
Stock
OperationPlan
ValidationResult
ChanResult
PoolSnapshot
}
Pipeline --> Filters : "调用"
Pipeline --> Scoring : "调用"
Pipeline --> Veto : "调用"
Pipeline --> Planner : "调用"
Pipeline --> Report : "调用"
DataTransformer --> FieldMapper : "使用"
DataTransformer --> DataValidator : "使用"
Pipeline --> Models : "读写"
Filters --> Models : "读写"
Scoring --> Models : "读写"
Veto --> Models : "读写"
Planner --> Models : "读写"
Report --> Models : "读取"
```

图表来源
- [pipeline.py:25-114](file://pipeline.py#L25-L114)
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [data_validator.py:15-92](file://data_validator.py#L15-L92)
- [filters.py:26-338](file://filters.py#L26-L338)
- [scoring.py:24-93](file://scoring.py#L24-L93)
- [veto.py:21-52](file://veto.py#L21-L52)
- [planner.py:19-49](file://planner.py#L19-L49)
- [report.py:17-65](file://report.py#L17-L65)
- [models.py:17-301](file://models.py#L17-L301)

## 性能与并发
- 当前实现为同步串行流水线，未内置异步或并行处理。
- 性能瓶颈主要位于：
  - 数据转换与映射（逐股遍历与字段映射）
  - 评分与否决规则（逐股计算）
  - 报告生成（JSON与Markdown写入）
- 优化建议
  - 批量化：对大规模股票集合，可在transform/score/veto阶段引入进程池或线程池（注意共享状态与锁）
  - 缓存：对重复计算的派生指标（如KDJ/RSI/MA/ATR）可按周期缓存
  - I/O：批量写入JSON/Markdown时使用缓冲与异步I/O
- 并发限制
  - 若引入并发，需保证Stock对象不可变或加锁，避免竞态条件
  - 资源上限：根据CPU核数与内存限制设置最大并发度

## 故障排查指南
- 常见错误与定位
  - 空输入：Pipeline.run在stocks为空时直接返回空列表，检查上游数据获取
  - 阶段提前终止：任一阶段结果为空会终止流水线，查看对应阶段的日志与快照文件
  - 字段缺失：DataValidator会记录warnings/errors，检查FieldMapper映射配置与数据源字段
  - 否决过多：检查否决规则阈值与klines_dict是否提供（缠论否决需要K线）
- 日志与快照
  - 日志级别：INFO，关注“流水线启动”、“各阶段通过数量”、“报告生成完成”
  - 快照文件：pools/{date}/pool_a/b/c/t3/vetoed.json，便于回溯
- 错误码与语义
  - 本系统未定义全局错误码，主要通过日志与对象字段表达状态：
    - Stock.l4_vetoed/l4_reason：否决标记与原因
    - Stock.validation_errors/validation_warnings：校验问题
    - Pipeline返回空列表表示无操作计划

章节来源
- [pipeline.py:61-114](file://pipeline.py#L61-L114)
- [data_validator.py:33-79](file://data_validator.py#L33-L79)
- [report.py:44-65](file://report.py#L44-L65)

## 结论
AST_V3以清晰的分层与模块化设计实现了从数据接入到交易计划的完整链路。通过配置驱动的字段映射、严格的校验与多层筛选评分否决机制，系统在稳健性与可扩展性之间取得平衡。建议在集成时遵循接口契约、合理配置阈值与数据源优先级，并在生产环境引入必要的并发与缓存策略以提升吞吐。

## 附录：使用示例与最佳实践

### 典型调用模式
- 模式A：直接执行完整流水线
  - 步骤：准备Stock列表 → 调用Pipeline.run → 获取OperationPlan列表
  - 适用：已有统一数据对象，快速出结果
- 模式B：分阶段执行
  - Phase1：DataTransformer.transform → 保存raw_data.json
  - Phase2：Pipeline.run_phase2 → 从raw_data.json恢复Stock并执行流水线
  - 适用：离线数据获取与本地零token执行

章节来源
- [run.py:73-134](file://run.py#L73-L134)
- [pipeline.py:116-198](file://pipeline.py#L116-L198)

### 字段映射与单位转换
- 在field_mapping.yaml中定义FIELD_MAPPINGS与CONVERTERS
- 使用FieldMapper.available_attrs获取某数据源可映射的属性
- 使用map_fields批量映射，减少多次调用开销

章节来源
- [field_mapping.py:12-34](file://field_mapping.py#L12-L34)
- [field_mapper.py:87-154](file://field_mapper.py#L87-L154)

### 评分与否决调优
- 调整config中的权重与阈值以适配不同市场环境
- 结合klines_dict启用缠论评分与否决，提升信号质量
- 关注M39资金分级与M50/M51/M22修正对总分的影响

章节来源
- [config.py:46-115](file://config.py#L46-L115)
- [scoring.py:404-525](file://scoring.py#L404-L525)
- [veto.py:54-243](file://veto.py#L54-L243)

### 操作计划与仓位控制
- 依据评分查表确定基础仓位，叠加波动率、集中度、观察期折减
- 缠论模式修正影响止盈/止损与持仓上限
- 遵守单只≤12%、同板块≤25%、现金≥10%的约束

章节来源
- [planner.py:235-319](file://planner.py#L235-L319)
- [config.py:120-176](file://config.py#L120-L176)

### 报告与可视化
- 生成候选池与次日计划Markdown报告，便于人工复核
- 中间池快照JSON可用于回测与复盘

章节来源
- [report.py:17-65](file://report.py#L17-L65)
- [report.py:103-187](file://report.py#L103-L187)