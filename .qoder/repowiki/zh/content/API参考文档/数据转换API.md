# 数据转换API

<cite>
**本文引用的文件**
- [data_transformer.py](file://data_transformer.py)
- [field_mapper.py](file://field_mapper.py)
- [field_mapping.py](file://field_mapping.py)
- [field_mapping.yaml](file://field_mapping.yaml)
- [data_validator.py](file://data_validator.py)
- [models.py](file://models.py)
- [data_source_manager.py](file://data_source_manager.py)
- [data_sources.yaml](file://data_sources.yaml)
- [tests/test_field_mapper.py](file://tests/test_field_mapper.py)
- [tests/test_data_validator.py](file://tests/test_data_validator.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能考量](#性能考量)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录](#附录)

## 简介
本文件为“数据转换模块”的完整API文档，聚焦于以下目标：
- 详细说明 DataTransformer.transform() 方法的参数结构与处理流程，包括 raw_data_by_source 字典格式与 priority_sources 优先级列表。
- 说明 FieldMapper 的字段映射规则配置与动态映射机制（含单位转换、候选键回退）。
- 记录 DataValidator 的数据验证规则与错误/警告处理策略。
- 提供多数据源接入集成示例（Westock、通达信、NeoData）及适配方法。
- 说明 Stock 对象重建过程与 JSON 序列化/反序列化处理建议。
- 记录数据清洗、单位转换与格式标准化的具体实现位置与行为。
- 给出常见数据问题的排查与解决方案。

## 项目结构
数据转换相关代码位于仓库根目录，核心文件如下：
- data_transformer.py：Layer 2 组装器，协调 FieldMapper + DataValidator，完成多源数据到统一 Stock 对象的转换。
- field_mapper.py：字段映射器，将各数据源的原始键名映射为 Stock 统一属性名，支持单位转换与候选键回退。
- field_mapping.py / field_mapping.yaml：加载并维护字段映射配置与转换器定义。
- data_validator.py：对转换后的 Stock 进行完整性校验，区分阻断性错误与非阻断性警告。
- models.py：Stock、ValidationResult 等核心数据模型。
- data_source_manager.py / data_sources.yaml：Layer 1 数据源管理与配置，定义 Westock、通达信、NeoData 等数据源及其优先级。
- tests/*：单元测试覆盖映射、校验等关键路径。

```mermaid
graph TB
subgraph "Layer 1: 数据源"
DS["DataSourceManager<br/>管理适配器与优先级"]
CFG["data_sources.yaml<br/>数据源配置"]
end
subgraph "Layer 2: 数据转换"
DT["DataTransformer<br/>transform()/transform_and_validate()"]
FM["FieldMapper<br/>map_field()/map_fields()"]
VM["DataValidator<br/>validate()/validate_batch()"]
MAP["field_mapping.yaml<br/>字段映射与转换器"]
FMAP["field_mapping.py<br/>加载映射配置"]
end
subgraph "模型"
M["models.py<br/>Stock, ValidationResult"]
end
DS --> DT
DT --> FM
DT --> VM
FM --> MAP
FM --> FMAP
DT --> M
VM --> M
```

图表来源
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [field_mapping.py:12-34](file://field_mapping.py#L12-L34)
- [field_mapping.yaml:1-60](file://field_mapping.yaml#L1-L60)
- [data_validator.py:15-92](file://data_validator.py#L15-L92)
- [models.py:17-234](file://models.py#L17-L234)
- [data_source_manager.py:140-236](file://data_source_manager.py#L140-L236)
- [data_sources.yaml:8-52](file://data_sources.yaml#L8-L52)

章节来源
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [field_mapping.py:12-34](file://field_mapping.py#L12-L34)
- [field_mapping.yaml:1-60](file://field_mapping.yaml#L1-L60)
- [data_validator.py:15-92](file://data_validator.py#L15-L92)
- [models.py:17-234](file://models.py#L17-L234)
- [data_source_manager.py:140-236](file://data_source_manager.py#L140-L236)
- [data_sources.yaml:8-52](file://data_sources.yaml#L8-L52)

## 核心组件
- DataTransformer：接收多源原始数据，按优先级合并映射到 Stock，计算派生指标，执行校验，返回统一对象列表。
- FieldMapper：基于 YAML 配置的动态映射，支持候选键回退与单位转换。
- DataValidator：对 Stock 进行必填项与异常值检查，输出 errors/warnings。
- models.Stock：统一数据结构，所有业务层只操作该对象。
- DataSourceManager：管理数据源适配器与优先级，提供回退策略。

章节来源
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [data_validator.py:15-92](file://data_validator.py#L15-L92)
- [models.py:17-234](file://models.py#L17-L234)
- [data_source_manager.py:140-236](file://data_source_manager.py#L140-L236)

## 架构总览
数据从 Layer 1 的多数据源进入，经 Layer 2 转换为统一的 Stock 对象，随后由上层评分与决策逻辑消费。

```mermaid
sequenceDiagram
participant Client as "调用方"
participant Manager as "DataSourceManager"
participant Adapter as "数据源适配器(多源)"
participant Transformer as "DataTransformer"
participant Mapper as "FieldMapper"
participant Validator as "DataValidator"
participant Model as "Stock"
Client->>Manager : 获取可用数据源与优先级
Manager-->>Client : 返回优先级列表
Client->>Adapter : 拉取各源原始数据
Adapter-->>Client : {source : {code : {key : value}}}
Client->>Transformer : transform(raw_data_by_source, priority_sources)
Transformer->>Mapper : map_field(source, attr, raw_data)
Mapper-->>Transformer : 映射后的值或None
Transformer->>Model : 构建并填充Stock
Transformer->>Validator : validate(stock)
Validator-->>Transformer : ValidationResult(errors,warnings)
Transformer-->>Client : List[Stock]
```

图表来源
- [data_source_manager.py:140-236](file://data_source_manager.py#L140-L236)
- [data_transformer.py:45-161](file://data_transformer.py#L45-L161)
- [field_mapper.py:40-116](file://field_mapper.py#L40-L116)
- [data_validator.py:23-92](file://data_validator.py#L23-L92)
- [models.py:17-234](file://models.py#L17-L234)

## 详细组件分析

### DataTransformer API 与处理流程
- 入口方法
  - transform(raw_data_by_source, priority_sources=None) -> List[Stock]
    - raw_data_by_source：按数据源分组的原始数据，形如 {source_name: {code: {key: value, ...}}, ...}
    - priority_sources：可选的数据源优先级列表；若未提供，默认使用 raw_data_by_source 的所有键作为顺序
  - transform_and_validate(raw_data_by_source, priority_sources=None) -> List[Stock]
    - 在 transform 基础上对每个 Stock 执行校验，并将 errors/warnings 写入 stock.validation_errors / stock.validation_warnings

- 内部流程
  - 收集所有 code
  - 逐个 code 构建 Stock
  - 按 priority_sources 遍历数据源，高优先级优先填充 Stock 的空缺字段
  - 通过 FieldMapper.map_field 解析字段，仅当 Stock 对应属性为空时才回填
  - 可选：后续可计算派生指标（KDJ/RSI/MA/ATR），当前模块提供辅助函数供扩展

- 返回值
  - List[Stock]，包含基础行情、技术指标、资金流等统一字段

```mermaid
flowchart TD
Start(["开始"]) --> Collect["收集所有股票代码"]
Collect --> LoopCode{"遍历每只股票"}
LoopCode --> Build["创建Stock(code)"]
Build --> LoopPriority{"按优先级遍历数据源"}
LoopPriority --> GetAttrs["获取该源可映射的属性集合"]
GetAttrs --> ForAttr{"遍历属性"}
ForAttr --> CheckEmpty{"Stock属性是否为空?"}
CheckEmpty --> |否| NextAttr["跳过(已有更高优先级值)"]
CheckEmpty --> |是| MapVal["FieldMapper.map_field(...)"]
MapVal --> HasValue{"是否得到非空值?"}
HasValue --> |是| SetAttr["设置Stock属性"]
HasValue --> |否| NextAttr
NextAttr --> ForAttr
ForAttr --> DonePriority["完成该数据源映射"]
DonePriority --> LoopPriority
LoopPriority --> Validate{"是否需要校验?"}
Validate --> |是| DoValidate["DataValidator.validate(stock)"]
DoValidate --> WriteRes["写入validation_errors/warnings"]
Validate --> |否| SkipValidate["跳过校验"]
WriteRes --> End(["返回Stock列表"])
SkipValidate --> End
```

图表来源
- [data_transformer.py:45-161](file://data_transformer.py#L45-L161)
- [field_mapper.py:40-116](file://field_mapper.py#L40-L116)
- [data_validator.py:23-92](file://data_validator.py#L23-L92)

章节来源
- [data_transformer.py:45-161](file://data_transformer.py#L45-L161)

### FieldMapper 字段映射规则与动态映射机制
- 初始化
  - 可从外部传入 mappings 与 converters，否则从 field_mapping.py 加载 FIELD_MAPPINGS 与 CONVERTERS
- 核心方法
  - map_field(source_name, stock_attr, raw_data) -> Optional[Any]
    - 根据 source_name 查找 stock_attr 的配置，读取 raw_keys 列表
    - 按顺序在 raw_data 中查找第一个非空值
    - 若配置了 converter，则应用单位转换后返回
    - 未找到则返回 None
  - map_fields(source_name, raw_data, stock_attrs=None) -> dict
    - 批量映射多个字段，stock_attrs 为 None 时映射该源下全部已定义属性
  - available_attrs(source_name) -> list
    - 返回该数据源可映射的 Stock 属性列表
- 单位转换
  - 通过 converters 中的 operation/factor 实现 multiply/divide 两类转换
  - 例如：yi_to_yuan 将“亿”转为“元”，pct_to_decimal 将百分比转为小数

```mermaid
classDiagram
class FieldMapper {
-_mappings : dict
-_converters : dict
+__init__(mappings, converters)
+map_field(source_name, stock_attr, raw_data) Any?
+map_fields(source_name, raw_data, stock_attrs) dict
+available_attrs(source_name) list
-_apply_converter(converter_name, value) Any
}
class FieldMappingLoader {
+FIELD_MAPPINGS : dict
+CONVERTERS : dict
}
FieldMapper --> FieldMappingLoader : "加载配置"
```

图表来源
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [field_mapping.py:12-34](file://field_mapping.py#L12-L34)
- [field_mapping.yaml:1-60](file://field_mapping.yaml#L1-L60)

章节来源
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [field_mapping.py:12-34](file://field_mapping.py#L12-L34)
- [field_mapping.yaml:1-60](file://field_mapping.yaml#L1-L60)
- [tests/test_field_mapper.py:42-187](file://tests/test_field_mapper.py#L42-L187)

### DataValidator 数据验证规则与错误处理策略
- 校验结果
  - ValidationResult.errors：阻断性错误（如 code 缺失、price 缺失或<=0）
  - ValidationResult.warnings：非阻断性警告（如 atr_14/ma5/ma20/dif/main_net_flow 缺失，或 change_pct/rsi_6/kdj_j/pe_lyr 异常范围）
- 校验方法
  - validate(stock) -> ValidationResult
  - validate_batch(stocks) -> list[ValidationResult]
- 处理策略
  - 阻断性错误用于判定数据不可用
  - 警告不阻断流程，但会写入 stock.validation_warnings 供上层观察与降级策略参考

```mermaid
flowchart TD
VStart(["开始校验"]) --> CheckCode["检查code是否为空"]
CheckCode --> CodeOK{"code有效?"}
CodeOK --> |否| AddErrCode["加入errors: code缺失"]
CodeOK --> |是| CheckPrice["检查price是否存在且>0"]
CheckPrice --> PriceOK{"price有效?"}
PriceOK --> |否| AddErrPrice["加入errors: price缺失或异常"]
PriceOK --> |是| WarnOptional["检查可选字段缺失"]
WarnOptional --> RangeCheck["检查异常值范围"]
RangeCheck --> ReturnRes["返回ValidationResult"]
AddErrCode --> WarnOptional
AddErrPrice --> WarnOptional
```

图表来源
- [data_validator.py:23-92](file://data_validator.py#L23-L92)
- [models.py:220-234](file://models.py#L220-L234)

章节来源
- [data_validator.py:23-92](file://data_validator.py#L23-L92)
- [tests/test_data_validator.py:15-96](file://tests/test_data_validator.py#L15-L96)

### 多数据源接入集成示例（Westock、通达信、NeoData）
- 数据源配置
  - data_sources.yaml 定义了 westock、westock_tool、tdx、neodata 等数据源类型、优先级、命令模板或工具名称
  - DEFAULT_DATA_SOURCES 在内存中提供默认配置，便于开发与测试
- 适配器接口
  - DataSourceAdapter 抽象类定义了 fetch_technical、fetch_fund_flow、fetch_quote、fetch_kline 等方法，返回各数据源原始键名的字典结构
- 集成步骤
  - 在 data_sources.yaml 中添加新数据源条目（type/priority/command_template/tools 等）
  - 实现 DataSourceAdapter 子类，提供 fetch_* 方法，保持返回键名为该数据源原生结构
  - 通过 DataSourceManager.register_adapter 注册适配器实例
  - 调用 DataTransformer.transform(raw_data_by_source, priority_sources) 完成统一转换
  - 如需自动回退，可使用 get_fallback_source(failed_source) 获取下一个可用源

```mermaid
sequenceDiagram
participant App as "应用"
participant DSM as "DataSourceManager"
participant WS as "Westock适配器"
participant TDX as "通达信适配器"
participant NEO as "NeoData适配器"
participant DT as "DataTransformer"
App->>DSM : get_priority_sources()
DSM-->>App : ["westock","tdx","neodata"]
App->>WS : fetch_technical/fetch_quote/...
WS-->>App : {code : {raw_key : value}}
App->>TDX : fetch_technical/...
TDX-->>App : {code : {raw_key : value}}
App->>NEO : fetch_technical/...
NEO-->>App : {code : {raw_key : value}}
App->>DT : transform({source : {code : {...}}}, priority_sources)
DT-->>App : List[Stock]
```

图表来源
- [data_sources.yaml:8-52](file://data_sources.yaml#L8-L52)
- [data_source_manager.py:140-236](file://data_source_manager.py#L140-L236)
- [data_transformer.py:45-161](file://data_transformer.py#L45-L161)

章节来源
- [data_sources.yaml:8-52](file://data_sources.yaml#L8-L52)
- [data_source_manager.py:140-236](file://data_source_manager.py#L140-L236)

### Stock 对象重建与 JSON 序列化/反序列化
- 对象重建
  - DataTransformer._build_stock 以 code 构造 Stock，并按优先级逐源填充属性
  - 仅当 Stock 属性为空时才回填，确保高优先级源优先
- JSON 序列化/反序列化建议
  - Stock 为 dataclass，可直接使用标准库 json 模块进行序列化/反序列化
  - 注意：部分字段为 Optional[float]/list/dict，需确保上层在反序列化后校验必要字段（如 code、price）
  - 建议在持久化前调用 DataTransformer.transform_and_validate 或单独调用 DataValidator.validate 以补齐 validation_errors/warnings

章节来源
- [data_transformer.py:94-135](file://data_transformer.py#L94-L135)
- [models.py:17-234](file://models.py#L17-L234)

### 数据清洗、单位转换与格式标准化
- 数据清洗
  - 候选键回退：同一 Stock 属性可配置多个 raw_keys，按顺序查找首个非空值
  - 空值过滤：仅在 Stock 属性为空时回填，避免低优先级覆盖高优先级
- 单位转换
  - 通过 converters 配置，支持 multiply/divide 两种操作
  - 示例：circ_market_cap 使用 yi_to_yuan 将“亿”转为“元”
- 格式标准化
  - 所有数值型字段统一为 float，字符串字段统一为标准文本
  - 派生指标（KDJ/RSI/MA/ATR）可在需要时由上层计算并写入 Stock

章节来源
- [field_mapper.py:40-154](file://field_mapper.py#L40-L154)
- [field_mapping.yaml:1-60](file://field_mapping.yaml#L1-L60)
- [data_transformer.py:167-324](file://data_transformer.py#L167-L324)

## 依赖关系分析
- 组件耦合
  - DataTransformer 依赖 FieldMapper 与 DataValidator，二者职责清晰、解耦良好
  - FieldMapper 依赖 field_mapping.py 加载的 YAML 配置，便于热更新与扩展
  - DataValidator 依赖 models.Stock 与 ValidationResult，规则集中在本类内
- 外部依赖
  - data_source_manager.py 管理数据源适配器与优先级，支持回退策略
  - data_sources.yaml 声明数据源类型与参数，新增数据源无需修改代码

```mermaid
graph LR
DT["DataTransformer"] --> FM["FieldMapper"]
DT --> DV["DataValidator"]
FM --> FMap["field_mapping.yaml"]
FM --> FMapPy["field_mapping.py"]
DV --> M["models.Stock"]
DT --> M
DSM["DataSourceManager"] --> DT
DSCFG["data_sources.yaml"] --> DSM
```

图表来源
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [field_mapping.py:12-34](file://field_mapping.py#L12-L34)
- [field_mapping.yaml:1-60](file://field_mapping.yaml#L1-L60)
- [data_validator.py:15-92](file://data_validator.py#L15-L92)
- [models.py:17-234](file://models.py#L17-L234)
- [data_source_manager.py:140-236](file://data_source_manager.py#L140-L236)
- [data_sources.yaml:8-52](file://data_sources.yaml#L8-L52)

章节来源
- [data_transformer.py:27-161](file://data_transformer.py#L27-L161)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [field_mapping.py:12-34](file://field_mapping.py#L12-L34)
- [field_mapping.yaml:1-60](file://field_mapping.yaml#L1-L60)
- [data_validator.py:15-92](file://data_validator.py#L15-L92)
- [models.py:17-234](file://models.py#L17-L234)
- [data_source_manager.py:140-236](file://data_source_manager.py#L140-L236)
- [data_sources.yaml:8-52](file://data_sources.yaml#L8-L52)

## 性能考量
- 映射性能
  - FieldMapper.map_fields 批量映射，避免重复查找配置
  - 单元测试中对 30 只标的 × 2 数据源进行了性能约束（<5秒）
- 校验开销
  - DataValidator.validate 为轻量级规则检查，适合在 transform_and_validate 中逐条执行
- 建议
  - 大规模场景下，可缓存 FieldMapper.available_attrs 的结果
  - 对 K线派生指标的计算（KDJ/RSI/MA/ATR）按需触发，避免不必要的计算

章节来源
- [tests/test_field_mapper.py:139-187](file://tests/test_field_mapper.py#L139-L187)
- [field_mapper.py:87-116](file://field_mapper.py#L87-L116)
- [data_validator.py:23-92](file://data_validator.py#L23-L92)
- [data_transformer.py:167-324](file://data_transformer.py#L167-L324)

## 故障排查指南
- 字段映射失败
  - 现象：某 Stock 属性始终为 None
  - 排查：确认 field_mapping.yaml 中该属性的 raw_keys 是否与数据源实际键名一致；检查是否有单位转换器导致数值异常
  - 参考：tests/test_field_mapper.py 中的候选键回退与单位转换用例
- 优先级问题
  - 现象：低优先级覆盖了高优先级数据
  - 排查：确认 priority_sources 顺序是否正确；确认 DataTransformer 仅在 Stock 属性为空时回填
- 校验报错
  - 现象：errors 中包含 code 缺失或 price 异常
  - 排查：检查上游数据源是否返回必要字段；必要时调整数据源或增加回退源
- 单位转换异常
  - 现象：金额字段过大或过小
  - 排查：检查 converters 的 factor 与 operation 配置；确认输入单位为“亿”还是“元”
- 多源回退
  - 现象：主数据源失败
  - 排查：使用 DataSourceManager.get_fallback_source 获取下一可用源；确认已注册相应适配器

章节来源
- [tests/test_field_mapper.py:42-187](file://tests/test_field_mapper.py#L42-L187)
- [tests/test_data_validator.py:15-96](file://tests/test_data_validator.py#L15-L96)
- [data_source_manager.py:200-218](file://data_source_manager.py#L200-L218)
- [field_mapping.yaml:1-60](file://field_mapping.yaml#L1-L60)

## 结论
数据转换模块通过清晰的 Layer 1/Layer 2 分层设计，实现了多数据源到统一 Stock 对象的稳定转换。FieldMapper 的配置驱动与单位转换能力，DataValidator 的规则化校验，以及 DataSourceManager 的优先级与回退策略，共同保障了系统的可扩展性与健壮性。建议在新增数据源时遵循现有接口与配置约定，并在上线前完善单元测试与性能回归。

## 附录

### DataTransformer.transform() 参数结构速查
- raw_data_by_source
  - 类型：Dict[str, Dict[str, dict]]
  - 含义：{source_name: {code: {key: value, ...}}, ...}
  - 示例键名：westock、tdx、neodata
- priority_sources
  - 类型：Optional[List[str]]
  - 含义：数据源优先级列表；未提供时使用 raw_data_by_source 的键顺序

章节来源
- [data_transformer.py:45-92](file://data_transformer.py#L45-L92)

### FieldMapper 映射配置要点
- 每个 Stock 属性可配置多个 raw_keys，按顺序查找首个非空值
- 可指定 converter 名称，支持 multiply/divide 两类单位转换
- 可通过 available_attrs 获取某数据源可映射的全部 Stock 属性

章节来源
- [field_mapper.py:40-154](file://field_mapper.py#L40-L154)
- [field_mapping.yaml:1-60](file://field_mapping.yaml#L1-L60)

### DataValidator 校验规则清单
- 阻断性错误
  - code 缺失
  - price 缺失或<=0
- 非阻断性警告
  - atr_14 缺失
  - ma5/ma20 缺失
  - dif 缺失
  - main_net_flow 缺失
  - change_pct/rsi_6/kdj_j/pe_lyr 超出合理范围

章节来源
- [data_validator.py:23-92](file://data_validator.py#L23-L92)