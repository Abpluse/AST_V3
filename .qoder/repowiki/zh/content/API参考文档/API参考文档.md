# API参考文档

<cite>
**本文引用的文件**   
- [pipeline.py](file://pipeline.py)
- [models.py](file://models.py)
- [data_transformer.py](file://data_transformer.py)
- [field_mapper.py](file://field_mapper.py)
- [field_mapping.py](file://field_mapping.py)
- [field_mapping.yaml](file://field_mapping.yaml)
- [data_validator.py](file://data_validator.py)
- [data_source_manager.py](file://data_source_manager.py)
- [adapters/zzshare_adapter.py](file://adapters/zzshare_adapter.py)
- [adapters/baostock_adapter.py](file://adapters/baostock_adapter.py)
- [adapters/tdx2db_adapter.py](file://adapters/tdx2db_adapter.py)
- [config.py](file://config.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与扩展性](#性能与扩展性)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录：API版本兼容性与迁移指南](#附录api版本兼容性与迁移指南)

## 简介
本文件为 AST_V3 系统的完整API参考，面向使用者与维护者，覆盖以下关键内容：
- Pipeline 类的方法签名、参数说明与返回值格式
- Stock、OperationPlan、PoolSnapshot 等核心数据模型定义与字段含义
- DataTransformer 与 FieldMapper 的转换接口（输入输出格式、错误处理）
- DataSourceManager 的数据源管理接口（适配器注册、查询方法、配置管理）
- 每个方法的详细使用示例与代码片段路径
- 异常类型与错误码定义
- API版本兼容性与迁移指南

## 项目结构
AST_V3采用分层设计：
- Layer 1 数据源层：DataSourceAdapter 抽象与各具体适配器（如 zzshare、baostock、tdx2db），由 DataSourceManager 统一管理与回退
- Layer 2 组装层：FieldMapper 负责键名映射与单位转换；DataTransformer 协调多源数据到统一 Stock 对象，并执行校验与派生计算
- Layer 3 业务编排层：Pipeline 串联 L1→L2→K线→L3评分→L4否决→操作计划→报告生成
- 配置与常量：config.py 提供全局阈值与权重；field_mapping.yaml 驱动字段映射；data_sources.yaml 声明数据源优先级与类型

```mermaid
graph TB
subgraph "Layer 1 数据源"
DSM["DataSourceManager"]
A_ZZ["ZzshareAdapter"]
A_BS["BaostockAdapter"]
A_TDX["Tdx2dbAdapter"]
end
subgraph "Layer 2 组装"
FM["FieldMapper"]
DT["DataTransformer"]
DV["DataValidator"]
end
subgraph "Layer 3 编排"
P["Pipeline"]
M["models: Stock/OperationPlan/PoolSnapshot"]
end
CFG["config.py"]
FMAP["field_mapping.yaml"]
DSM --> A_ZZ
DSM --> A_BS
DSM --> A_TDX
DT --> FM
DT --> DV
P --> DT
P --> M
FM --> FMAP
P --> CFG
```

图表来源
- [data_source_manager.py:159-348](file://data_source_manager.py#L159-L348)
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)
- [pipeline.py:25-199](file://pipeline.py#L25-L199)
- [models.py:17-329](file://models.py#L17-L329)
- [config.py:1-549](file://config.py#L1-L549)

章节来源
- [pipeline.py:1-245](file://pipeline.py#L1-L245)
- [models.py:1-329](file://models.py#L1-L329)
- [data_transformer.py:1-324](file://data_transformer.py#L1-L324)
- [field_mapper.py:1-154](file://field_mapper.py#L1-L154)
- [field_mapping.py:1-34](file://field_mapping.py#L1-L34)
- [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)
- [data_validator.py:1-92](file://data_validator.py#L1-L92)
- [data_source_manager.py:1-348](file://data_source_manager.py#L1-L348)
- [adapters/zzshare_adapter.py:1-450](file://adapters/zzshare_adapter.py#L1-L450)
- [adapters/baostock_adapter.py:1-531](file://adapters/baostock_adapter.py#L1-L531)
- [adapters/tdx2db_adapter.py:1-362](file://adapters/tdx2db_adapter.py#L1-L362)
- [config.py:1-549](file://config.py#L1-L549)

## 核心组件
本节概述各核心类的职责与对外接口。

- Pipeline：选股流水线引擎，提供 run、run_phase1、run_phase2 等方法，串联筛选、评分、否决、计划与报告。
- DataTransformer：将多源原始数据转换为统一 Stock 列表，支持 transform 与 transform_and_validate。
- FieldMapper：按 field_mapping.yaml 将各数据源的原始键名映射为 Stock 属性，支持批量映射与单位转换。
- DataSourceManager：管理数据源适配器注册、优先级排序、回退策略与配置读取。
- models：Stock、OperationPlan、PoolSnapshot、ValidationResult、ChanResult 等数据结构。

章节来源
- [pipeline.py:25-199](file://pipeline.py#L25-L199)
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [data_source_manager.py:159-348](file://data_source_manager.py#L159-L348)
- [models.py:17-329](file://models.py#L17-L329)

## 架构总览
下图展示从数据源到最终操作计划的端到端流程，以及关键模块间的调用关系。

```mermaid
sequenceDiagram
participant Client as "调用方"
participant DS as "DataSourceManager"
participant Adapter as "具体适配器(zzshare/baostock/tdx2db)"
participant DT as "DataTransformer"
participant FM as "FieldMapper"
participant DV as "DataValidator"
participant PL as "Pipeline"
participant Models as "models : Stock/OperationPlan/PoolSnapshot"
Client->>DS : 获取可用数据源与适配器
DS-->>Client : 返回已注册的适配器实例
Client->>Adapter : fetch_kline/fetch_quote/...
Adapter-->>Client : 原始数据 {code : {key : value}}
Client->>DT : transform(raw_data_by_source, priority_sources)
DT->>FM : map_field/map_fields
FM-->>DT : 映射后的值
DT->>DV : validate(stock)
DV-->>DT : ValidationResult(errors,warnings)
DT-->>Client : List[Stock]
Client->>PL : run(stocks, market_status, klines_dict, date_str)
PL->>Models : 写入 PoolSnapshot 中间结果
PL-->>Client : List[OperationPlan]
```

图表来源
- [data_source_manager.py:159-348](file://data_source_manager.py#L159-L348)
- [adapters/zzshare_adapter.py:59-110](file://adapters/zzshare_adapter.py#L59-L110)
- [adapters/baostock_adapter.py:146-213](file://adapters/baostock_adapter.py#L146-L213)
- [adapters/tdx2db_adapter.py:246-282](file://adapters/tdx2db_adapter.py#L246-L282)
- [data_transformer.py:45-161](file://data_transformer.py#L45-L161)
- [field_mapper.py:40-154](file://field_mapper.py#L40-L154)
- [data_validator.py:23-92](file://data_validator.py#L23-L92)
- [pipeline.py:42-114](file://pipeline.py#L42-L114)
- [models.py:17-329](file://models.py#L17-L329)

## 详细组件分析

### Pipeline 类
- 职责：编排 L1宽筛 → L2快筛 → L3评分 → L4否决 → 操作计划 → 报告生成；支持双入口模式（直接运行或分阶段运行）。
- 构造与状态：
  - __init__(output_dir): 初始化输出目录与内部快照 PoolSnapshot。
- 主要方法：
  - run(stocks, market_status="neutral", klines_dict=None, date_str="") -> List[OperationPlan]
    - 参数：
      - stocks: 统一 Stock 对象列表
      - market_status: 大盘行情状态，取值 strong/neutral/weak
      - klines_dict: K线字典 {code: [K线列表]}
      - date_str: 日期字符串
    - 返回：操作计划列表
    - 行为：依次执行 L1/L2/L3/L4 过滤与评分，生成 plans 并写入 snapshot，最后生成报告文件。
  - run_phase1(raw_data_by_source, priority_sources=None) -> str
    - 参数：
      - raw_data_by_source: 各数据源原始数据 {source: {code: {key: value}}}
      - priority_sources: 数据源优先级列表
    - 返回：raw_data.json 文件路径
    - 行为：调用 DataTransformer.transform 得到 stocks，序列化为 JSON 落盘。
  - run_phase2(raw_data_path, market_status="neutral", klines_dict=None, date_str="") -> List[OperationPlan]
    - 参数：
      - raw_data_path: raw_data.json 路径
      - market_status/klines_dict/date_str: 同 run
    - 返回：操作计划列表
    - 行为：加载 JSON 重建 Stock 列表，再调用 run。
- 使用示例与代码片段路径：
  - 直接运行流水线：见 [pipeline.py:42-114](file://pipeline.py#L42-L114)
  - Phase1 仅数据获取：见 [pipeline.py:116-158](file://pipeline.py#L116-L158)
  - Phase2 读取JSON后运行：见 [pipeline.py:160-198](file://pipeline.py#L160-L198)
  - 命令行入口 main：见 [pipeline.py:201-245](file://pipeline.py#L201-L245)

章节来源
- [pipeline.py:25-199](file://pipeline.py#L25-L199)

### 数据模型：Stock、OperationPlan、PoolSnapshot、ValidationResult、ChanResult
- Stock：统一股票数据对象，包含基础行情、技术指标、资金流向、财务、板块、消息、衍生指标、评分与否决标记等字段。
  - 关键字段举例：
    - code/name/price/change_pct/is_st/sector/market_type
    - ma5/ma10/ma20/dif/dea/macd_hist/kdj_k/kdj_d/kdj_j/rsi_6
    - adx/di_plus/di_minus/mfi/turnover
    - main_net_flow/jumbo_net_flow/main_flow_5d/lhb_net_buy/margin_day_chg
    - avg_amount/circ_market_cap
    - pe_lyr/revenue_growth/net_profit_growth/operate_cash_flow
    - sector_rank/sector_zaf/sector_daily_chg
    - news_sentiment/change_5d/chg_60d
    - atr_14/atr_pct/support_level/resistance_level
    - chan_dynamic_mode/score_* / dim_detail / m39_level / m50_triggered / m51_triggered
    - l4_vetoed/l4_reason/validation_errors/validation_warnings
- OperationPlan：个股操作计划，包含建仓区间、锚定价、止损/止盈、仓位与持股天数、缠论修正与综合评分。
- PoolSnapshot：中间池快照，记录 L1/L2/L3/L4 各阶段结果与最终计划。
- ValidationResult：校验结果，errors 阻断、warnings 非阻断。
- ChanResult：缠论分析简化结果，含趋势、买卖点、中枢、顶底背驰与评分。

使用示例与代码片段路径：
- 模型定义与字段注释：见 [models.py:17-329](file://models.py#L17-L329)

章节来源
- [models.py:17-329](file://models.py#L17-L329)

### DataTransformer 与 FieldMapper 转换接口
- DataTransformer：
  - transform(raw_data_by_source, priority_sources=None) -> List[Stock]
    - 输入：按数据源分组的原始数据字典，例如 {"westock": {"sz000977": {...}}, "tdx": {...}}
    - 行为：收集所有 code，按优先级逐个构建 Stock，高优先级优先填充，低优先级填空缺字段；可后续进行派生计算与校验。
    - 返回：Stock 列表
  - transform_and_validate(raw_data_by_source, priority_sources=None) -> List[Stock]
    - 在 transform 基础上对每个 Stock 执行 DataValidator.validate，并将 errors/warnings 写回 stock.validation_errors/validation_warnings。
- FieldMapper：
  - map_field(source_name, stock_attr, raw_data) -> Optional[Any]
    - 根据 field_mapping.yaml 中 source_name 下 stock_attr 的 raw_keys 列表顺序查找第一个非空值，并按需应用单位转换器。
  - map_fields(source_name, raw_data, stock_attrs=None) -> dict
    - 批量映射多个字段，返回 {stock_attr: value}。
  - available_attrs(source_name) -> list
    - 返回该数据源可映射的所有 Stock 属性名。
- 输入输出格式与错误处理：
  - 输入格式：{source_name: {code: {key: value}}}
  - 输出格式：List[Stock]，其中缺失字段保持默认值或 None；校验结果通过 validation_errors/validation_warnings 暴露。
  - 错误处理：未找到映射键返回 None；单位转换器不存在时原值返回；校验失败不阻断，仅记录。
- 使用示例与代码片段路径：
  - DataTransformer.transform：见 [data_transformer.py:45-92](file://data_transformer.py#L45-L92)
  - DataTransformer._build_stock：见 [data_transformer.py:94-135](file://data_transformer.py#L94-L135)
  - DataTransformer.transform_and_validate：见 [data_transformer.py:137-161](file://data_transformer.py#L137-L161)
  - FieldMapper.map_field：见 [field_mapper.py:40-85](file://field_mapper.py#L40-L85)
  - FieldMapper.map_fields：见 [field_mapper.py:87-115](file://field_mapper.py#L87-L115)
  - FieldMapper.available_attrs：见 [field_mapper.py:142-154](file://field_mapper.py#L142-L154)
  - 字段映射配置加载：见 [field_mapping.py:12-33](file://field_mapping.py#L12-L33)
  - 字段映射YAML：见 [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)

章节来源
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [field_mapping.py:1-34](file://field_mapping.py#L1-L34)
- [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)

### DataSourceManager 数据源管理接口
- 职责：加载 data_sources.yaml 配置，按 priority 排序，管理适配器注册与回退。
- 主要方法与属性：
  - register_adapter(source_name, adapter)
    - 注册指定名称的适配器实例。
  - get_adapter(source_name) -> Optional[DataSourceAdapter]
    - 获取已注册的适配器，未注册返回 None。
  - get_priority_sources() -> List[str]
    - 返回按优先级排序的数据源名称列表。
  - get_fallback_source(failed_source) -> Optional[str]
    - 返回失败数据源的下一个可用回退源。
  - get_source_config(source_name) -> dict
    - 获取数据源配置字典。
  - available_sources -> List[str]
    - 已注册的数据源名称列表。
  - register_all_adapters()
    - 根据配置自动注册 duckdb/python_lib 类型适配器（动态导入）。
- 适配器接口 DataSourceAdapter：
  - 必须实现的方法包括 fetch_technical、fetch_fund_flow、fetch_quote、fetch_margin、fetch_finance_lrb、fetch_finance_xjll、fetch_sector_ranking、fetch_notice、fetch_kline。
  - 返回格式约定：
    - 单条数据：{code: {field: value}}
    - K线数据：{code: [{date, open, high, low, close, volume, amount}, ...]}
- 使用示例与代码片段路径：
  - 管理器核心逻辑：见 [data_source_manager.py:159-348](file://data_source_manager.py#L159-L348)
  - 适配器抽象接口：见 [data_source_manager.py:62-157](file://data_source_manager.py#L62-L157)
  - DuckDB 适配器 fetch_kline：见 [adapters/tdx2db_adapter.py:246-282](file://adapters/tdx2db_adapter.py#L246-L282)
  - Python库适配器（zzshare）fetch_kline：见 [adapters/zzshare_adapter.py:59-110](file://adapters/zzshare_adapter.py#L59-L110)
  - Python库适配器（baostock）fetch_kline：见 [adapters/baostock_adapter.py:146-213](file://adapters/baostock_adapter.py#L146-L213)

章节来源
- [data_source_manager.py:62-348](file://data_source_manager.py#L62-L348)
- [adapters/tdx2db_adapter.py:246-282](file://adapters/tdx2db_adapter.py#L246-L282)
- [adapters/zzshare_adapter.py:59-110](file://adapters/zzshare_adapter.py#L59-L110)
- [adapters/baostock_adapter.py:146-213](file://adapters/baostock_adapter.py#L146-L213)

### 数据校验器 DataValidator
- 职责：对 Stock 对象进行完整性校验，区分阻断性错误与非阻断性警告。
- 主要方法：
  - validate(stock) -> ValidationResult
    - 检查必填字段（如 code、price）与可选字段范围（如 RSI/KDJ/PE 等），返回 errors 与 warnings。
  - validate_batch(stocks) -> list
    - 批量校验，返回 ValidationResult 列表。
- 使用示例与代码片段路径：
  - 校验规则实现：见 [data_validator.py:23-92](file://data_validator.py#L23-L92)

章节来源
- [data_validator.py:23-92](file://data_validator.py#L23-L92)

### 配置与常量 config.py
- 提供全局阈值、权重、查表与辅助函数，如：
  - POOL_A_MAX/POOL_B_MAX/POOL_C_MAX 等池容量
  - WEIGHT_* 评分权重与 MAX_SCORE_* 满分
  - POSITION_MAP/HOLD_DAYS_MAP/TP_SCORE_MAP 等查表
  - get_position_by_score/get_hold_days_by_score/get_tp_ratio_by_score 等工具函数
  - YAML 配置加载 load_yaml 支持运行时覆盖默认值
- 使用示例与代码片段路径：
  - 全局常量与工具函数：见 [config.py:1-549](file://config.py#L1-L549)

章节来源
- [config.py:1-549](file://config.py#L1-L549)

## 依赖关系分析
- 模块耦合与内聚：
  - Pipeline 强依赖 models、filters、scoring、veto、planner、report，但对外仅暴露 run/run_phase1/run_phase2。
  - DataTransformer 组合 FieldMapper 与 DataValidator，屏蔽底层差异。
  - DataSourceManager 通过抽象接口隔离具体适配器，便于扩展新数据源。
- 外部依赖与集成点：
  - DuckDB（tdx2db）、zzshare、baostock 均为可选依赖，未安装时适配器会记录警告并返回空数据。
  - YAML 配置文件驱动映射与数据源声明，避免硬编码。
- 潜在循环依赖：
  - 当前无显式循环导入；部分延迟导入用于避免循环（如 Stock.is_excluded_prefix 延迟导入 config）。

```mermaid
classDiagram
class DataSourceAdapter {
+fetch_technical(codes) Dict
+fetch_fund_flow(codes) Dict
+fetch_quote(codes) Dict
+fetch_margin(codes) Dict
+fetch_finance_lrb(codes) Dict
+fetch_finance_xjll(codes) Dict
+fetch_sector_ranking() Dict
+fetch_notice(codes) Dict
+fetch_kline(codes, limit) Dict
}
class ZzshareAdapter
class BaostockAdapter
class Tdx2dbAdapter
class DataSourceManager {
+register_adapter(name, adapter)
+get_adapter(name) DataSourceAdapter
+get_priority_sources() List
+get_fallback_source(failed) String
+get_source_config(name) Dict
+available_sources List
+register_all_adapters()
}
class FieldMapper {
+map_field(source, attr, raw) Any
+map_fields(source, raw, attrs) Dict
+available_attrs(source) List
}
class DataTransformer {
+transform(raw, priority) List
+transform_and_validate(raw, priority) List
}
class DataValidator {
+validate(stock) ValidationResult
+validate_batch(stocks) List
}
class Pipeline {
+run(stocks, status, klines, date) List
+run_phase1(raw, priority) String
+run_phase2(path, status, klines, date) List
}
class Stock
class OperationPlan
class PoolSnapshot
DataSourceAdapter <|-- ZzshareAdapter
DataSourceAdapter <|-- BaostockAdapter
DataSourceAdapter <|-- Tdx2dbAdapter
DataSourceManager --> DataSourceAdapter : "管理"
DataTransformer --> FieldMapper : "使用"
DataTransformer --> DataValidator : "使用"
Pipeline --> DataTransformer : "调用"
Pipeline --> Stock : "读写"
Pipeline --> OperationPlan : "生成"
Pipeline --> PoolSnapshot : "快照"
```

图表来源
- [data_source_manager.py:62-348](file://data_source_manager.py#L62-L348)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [data_validator.py:15-92](file://data_validator.py#L15-L92)
- [pipeline.py:25-199](file://pipeline.py#L25-L199)
- [models.py:17-329](file://models.py#L17-L329)

章节来源
- [data_source_manager.py:62-348](file://data_source_manager.py#L62-L348)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [data_validator.py:15-92](file://data_validator.py#L15-L92)
- [pipeline.py:25-199](file://pipeline.py#L25-L199)
- [models.py:17-329](file://models.py#L17-L329)

## 性能与扩展性
- 数据源批处理与超时：
  - 配置中包含 batch_size 与 timeout，建议合理设置以平衡吞吐与稳定性。
- 回退机制：
  - DataSourceManager.get_fallback_source 支持主源失败时自动降级至次高优先级源，提升鲁棒性。
- 配置驱动：
  - field_mapping.yaml 与 data_sources.yaml 允许在不修改代码的情况下新增数据源与字段映射。
- 可选依赖：
  - DuckDB、zzshare、baostock 为可选依赖，未安装时不会中断系统，仅记录警告并返回空数据。

[本节为通用指导，无需特定文件引用]

## 故障排查指南
- 常见异常与日志：
  - 数据源未安装或未登录：适配器会记录警告（如“zzshare 未安装”、“Baostock 登录失败”），并返回空数据。
  - DuckDB 连接失败：tdx2db 适配器会记录错误并返回空结果。
  - 字段映射缺失：FieldMapper.map_field 返回 None，DataTransformer 跳过该字段。
  - 校验失败：DataValidator 将错误写入 stock.validation_errors，警告写入 stock.validation_warnings。
- 定位步骤：
  - 检查 data_sources.yaml 中对应数据源的 type 与 priority 是否正确。
  - 确认 field_mapping.yaml 中 source_name 与 raw_keys 是否匹配实际数据源返回键名。
  - 查看日志中的 ImportError 与连接错误信息，确保依赖包已安装且路径正确。
- 使用示例与代码片段路径：
  - 适配器异常处理与日志：见 [adapters/zzshare_adapter.py:49-54](file://adapters/zzshare_adapter.py#L49-L54)、[adapters/baostock_adapter.py:64-91](file://adapters/baostock_adapter.py#L64-L91)、[adapters/tdx2db_adapter.py:73-84](file://adapters/tdx2db_adapter.py#L73-L84)
  - 字段映射与转换器：见 [field_mapper.py:117-140](file://field_mapper.py#L117-L140)
  - 校验规则与警告：见 [data_validator.py:33-79](file://data_validator.py#L33-L79)

章节来源
- [adapters/zzshare_adapter.py:49-54](file://adapters/zzshare_adapter.py#L49-L54)
- [adapters/baostock_adapter.py:64-91](file://adapters/baostock_adapter.py#L64-L91)
- [adapters/tdx2db_adapter.py:73-84](file://adapters/tdx2db_adapter.py#L73-L84)
- [field_mapper.py:117-140](file://field_mapper.py#L117-L140)
- [data_validator.py:33-79](file://data_validator.py#L33-L79)

## 结论
AST_V3 通过清晰的分层与配置驱动设计，实现了可扩展的数据源接入、统一的字段映射与校验、以及完整的选股流水线编排。使用者可通过配置新增数据源与字段映射，无需改动核心逻辑；维护者可基于适配器接口快速扩展新的数据提供方。

[本节为总结，无需特定文件引用]

## 附录：API版本兼容性与迁移指南
- 兼容性原则：
  - 数据模型（Stock/OperationPlan/PoolSnapshot）向后兼容：新增字段默认 None 或空值，不影响旧逻辑。
  - 字段映射与数据源配置完全外置，新增数据源只需更新 YAML，无需修改代码。
- 迁移建议：
  - 若升级数据源返回键名变化，仅需更新 field_mapping.yaml 中对应 source_name 的 raw_keys。
  - 若新增数据源，需在 data_sources.yaml 中添加条目并在 DataSourceManager.register_all_adapters 中增加对应 type 分支（目前支持 duckdb 与 python_lib）。
  - 若调整评分或否决阈值，可直接修改 config.py 或通过 config.yaml 覆盖默认值。
- 示例与代码片段路径：
  - 字段映射配置：见 [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)
  - 数据源配置：见 [data_sources.yaml:1-71](file://data_sources.yaml#L1-L71)
  - 配置加载与覆盖：见 [config.py:337-544](file://config.py#L337-L544)
  - 适配器自动注册：见 [data_source_manager.py:256-319](file://data_source_manager.py#L256-L319)

章节来源
- [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)
- [data_sources.yaml:1-71](file://data_sources.yaml#L1-L71)
- [config.py:337-544](file://config.py#L337-L544)
- [data_source_manager.py:256-319](file://data_source_manager.py#L256-L319)