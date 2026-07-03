# Zzshare适配器

<cite>
**本文引用的文件**   
- [adapters/zzshare_adapter.py](file://adapters/zzshare_adapter.py)
- [tests/test_zzshare_adapter.py](file://tests/test_zzshare_adapter.py)
- [adapters/baostock_adapter.py](file://adapters/baostock_adapter.py)
- [field_mapping.yaml](file://field_mapping.yaml)
- [field_mapper.py](file://field_mapper.py)
- [data_source_manager.py](file://data_source_manager.py)
- [data_sources.yaml](file://data_sources.yaml)
- [docs/INTERFACE_MAP.md](file://docs/INTERFACE_MAP.md)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与优化建议](#性能与优化建议)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录：使用示例与最佳实践](#附录使用示例与最佳实践)

## 简介
本文件系统化文档化 Zzshare 数据源适配器的实现细节，重点解释 ZzshareAdapter 如何以“开箱即用”的方式提供 A 股量化数据访问。内容涵盖：
- 数据获取方式与 API 调用机制（基于 zzshare Python 库）
- 各数据接口覆盖差异及与 Baostock 的对比
- 字段映射逻辑与数据格式处理
- 配置项说明（连接参数、超时、重试等现状与建议）
- 性能优化建议与最佳实践
- 常见问题排查方法
- 实际使用示例与适用场景

## 项目结构
Zzshare 适配器位于 adapters 包中，通过 DataSourceManager 动态注册，并在 Layer 2 由 FieldMapper 完成字段统一映射。关键文件关系如下：

```mermaid
graph TB
subgraph "数据源层(Layer 1)"
ZZ["ZzshareAdapter<br/>adapters/zzshare_adapter.py"]
BS["BaostockAdapter<br/>adapters/baostock_adapter.py"]
end
subgraph "管理层"
DSM["DataSourceManager<br/>data_source_manager.py"]
DSYAML["data_sources.yaml"]
end
subgraph "映射层(Layer 2)"
FM["FieldMapper<br/>field_mapper.py"]
FMYAML["field_mapping.yaml"]
end
subgraph "测试与文档"
TEST["test_zzshare_adapter.py"]
DOC["docs/INTERFACE_MAP.md"]
end
DSYAML --> DSM
DSM --> ZZ
DSM --> BS
ZZ --> FM
BS --> FM
FM --> FMYAML
TEST --> ZZ
TEST --> FM
DOC --> ZZ
DOC --> BS
```

图表来源
- [adapters/zzshare_adapter.py:1-450](file://adapters/zzshare_adapter.py#L1-L450)
- [adapters/baostock_adapter.py:1-531](file://adapters/baostock_adapter.py#L1-L531)
- [data_source_manager.py:1-348](file://data_source_manager.py#L1-L348)
- [data_sources.yaml:1-71](file://data_sources.yaml#L1-L71)
- [field_mapper.py:1-154](file://field_mapper.py#L1-L154)
- [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)
- [tests/test_zzshare_adapter.py:1-96](file://tests/test_zzshare_adapter.py#L1-L96)
- [docs/INTERFACE_MAP.md:249-286](file://docs/INTERFACE_MAP.md#L249-L286)

章节来源
- [data_source_manager.py:256-319](file://data_source_manager.py#L256-L319)
- [data_sources.yaml:52-61](file://data_sources.yaml#L52-L61)
- [field_mapping.yaml:79-125](file://field_mapping.yaml#L79-L125)

## 核心组件
- ZzshareAdapter：封装 zzshare 库调用，暴露 fetch_kline/fetch_quote/fetch_sector_ranking/fetch_fund_flow 等标准接口；提供 _to_ts_code 代码格式转换；对不支持的接口返回空字典或空列表。
- DataSourceManager：按优先级管理数据源，支持 python_lib 类型自动注册 ZzshareAdapter/BaostockAdapter。
- FieldMapper + field_mapping.yaml：将各数据源的原始键名映射为统一的 Stock 属性名，支持多候选键名与单位转换器。

章节来源
- [adapters/zzshare_adapter.py:39-450](file://adapters/zzshare_adapter.py#L39-L450)
- [data_source_manager.py:288-319](file://data_source_manager.py#L288-L319)
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [field_mapping.yaml:79-125](file://field_mapping.yaml#L79-L125)

## 架构总览
Zzshare 适配器作为“python_lib”类型的数据源，在系统启动时由 DataSourceManager 动态导入并注册。上层策略通过 DataSourceManager 获取适配器实例后，调用其标准化接口；Layer 2 的 FieldMapper 再根据 YAML 配置将原始键名映射到统一字段。

```mermaid
sequenceDiagram
participant Caller as "上层调用方"
participant Manager as "DataSourceManager"
participant Adapter as "ZzshareAdapter"
participant Lib as "zzshare库"
participant Mapper as "FieldMapper"
Caller->>Manager : 请求数据(如K线/行情/板块)
Manager-->>Caller : 返回ZzshareAdapter实例
Caller->>Adapter : fetch_kline/codes, limit
Adapter->>Lib : daily(ts_code, limit)
Lib-->>Adapter : DataFrame/行数据
Adapter-->>Caller : {code : [{date,open,high,low,close,volume,amount}]}
Caller->>Mapper : map_field("zzshare","price",raw)
Mapper-->>Caller : 统一字段值
```

图表来源
- [data_source_manager.py:288-319](file://data_source_manager.py#L288-L319)
- [adapters/zzshare_adapter.py:59-110](file://adapters/zzshare_adapter.py#L59-L110)
- [field_mapper.py:40-85](file://field_mapper.py#L40-L85)

## 详细组件分析

### ZzshareAdapter 类设计
- 初始化与可用性检查：模块级尝试导入 zzshare，未安装则记录警告并标记不可用。
- 代码格式转换：_to_ts_code 支持内部格式 sz/sh/bj 前缀、Tushare 风格 000977.SZ 以及纯数字推断，统一转为 zzshare 兼容格式。
- K线接口 fetch_kline：
  - 逐码调用 zzshare.daily(limit=limit)，将 DataFrame 行转换为统一结构并按日期正序排序。
  - 异常捕获与日志记录，缺失数据跳过。
- 行情接口 fetch_quote：
  - 取最新一条日线填充 price/change_percent/amount/volume/pct_chg/close/open/high/low。
  - 批量 stock_basic(list_status="L") 补充 name/sector。
- 板块排名 fetch_sector_ranking：
  - 调用 plates_rank(plate_type=14, date1=today, limit=50) 获取行业板块排名，构造 rank/zaf/daily_chg/plate_code/score。
- 资金流向 fetch_fund_flow：
  - 仅支持 lhb_stock_history 级别，解析 net_buy/net_amount/buy_amount/净买入 等常见键，输出 lhb_net_buy。
- 技术指标 fetch_technical：
  - 直接返回空，指标由 Layer 2 从 K 线派生计算。
- 其他接口：fetch_margin/fetch_finance_lrb/fetch_finance_xjll/fetch_notice 均返回空。
- 独有扩展：
  - fetch_uplimit_stocks：涨停股票列表
  - fetch_stock_uplimit_reason：个股涨停原因
  - fetch_market_sentiment：市场情绪时间序列

```mermaid
classDiagram
class ZzshareAdapter {
+string source_name
+__init__()
+fetch_kline(codes, limit) Dict[str,list]
+fetch_quote(codes) Dict[str,dict]
+fetch_sector_ranking() Dict[str,dict]
+fetch_fund_flow(codes) Dict[str,dict]
+fetch_technical(codes) Dict[str,dict]
+fetch_margin(codes) Dict[str,dict]
+fetch_finance_lrb(codes) Dict[str,list]
+fetch_finance_xjll(codes) Dict[str,list]
+fetch_notice(codes) Dict[str,list]
+fetch_uplimit_stocks(date_str) List[dict]
+fetch_stock_uplimit_reason(code, date_str) List[dict]
+fetch_market_sentiment(date1, date2) List[dict]
-_to_ts_code(code) Optional[str]
}
```

图表来源
- [adapters/zzshare_adapter.py:39-450](file://adapters/zzshare_adapter.py#L39-L450)

章节来源
- [adapters/zzshare_adapter.py:59-110](file://adapters/zzshare_adapter.py#L59-L110)
- [adapters/zzshare_adapter.py:116-186](file://adapters/zzshare_adapter.py#L116-L186)
- [adapters/zzshare_adapter.py:192-238](file://adapters/zzshare_adapter.py#L192-L238)
- [adapters/zzshare_adapter.py:244-293](file://adapters/zzshare_adapter.py#L244-L293)
- [adapters/zzshare_adapter.py:299-326](file://adapters/zzshare_adapter.py#L299-L326)
- [adapters/zzshare_adapter.py:332-403](file://adapters/zzshare_adapter.py#L332-L403)
- [adapters/zzshare_adapter.py:409-449](file://adapters/zzshare_adapter.py#L409-L449)

### 字段映射与数据格式处理
- 映射入口：FieldMapper.map_field/map_fields 依据 field_mapping.yaml 中的 raw_keys 顺序查找第一个非空值，并可应用单位转换器（如 yi_to_yuan）。
- zzshare 映射要点：
  - price → ["close","price","last"]
  - change_pct → ["pct_chg","change_percent","change_pct"]
  - avg_amount → ["amount","AMOUNT"] 且启用 yi_to_yuan 转换器
  - circ_market_cap → ["circ_market_cap","circulating_market_cap","流通市值"] 且启用 yi_to_yuan 转换器
  - pe_lyr → ["pe_lyr","PE","pe"]
  - 技术指标 dif/dea/macd_hist/kdj_k/kdj_d/kdj_j/rsi_6/mfi/adx/di_plus/di_minus/ma5/ma10/ma20 均有多个候选键名，增强兼容性。

```mermaid
flowchart TD
Start(["开始"]) --> LoadCfg["加载FIELD_MAPPINGS/CONVERTERS"]
LoadCfg --> GetSource["获取source_name映射表"]
GetSource --> HasAttr{"是否定义stock_attr?"}
HasAttr --> |否| ReturnNone["返回None"]
HasAttr --> |是| Keys["读取raw_keys列表"]
Keys --> Iterate["遍历候选键名"]
Iterate --> Found{"找到非空值?"}
Found --> |否| NextKey["下一个候选键"]
NextKey --> Iterate
Found --> |是| ApplyConv{"是否指定converter?"}
ApplyConv --> |否| ReturnVal["返回原始值"]
ApplyConv --> |是| Transform["执行multiply/divide"]
Transform --> ReturnVal
```

图表来源
- [field_mapper.py:40-140](file://field_mapper.py#L40-L140)
- [field_mapping.yaml:79-125](file://field_mapping.yaml#L79-L125)

章节来源
- [field_mapper.py:22-154](file://field_mapper.py#L22-L154)
- [field_mapping.yaml:79-125](file://field_mapping.yaml#L79-L125)

### 与 Baostock 的差异对比
- 登录与会话：
  - BaostockAdapter 维护 session，首次查询懒登录，支持 logout；ZzshareAdapter 无会话概念，直接调用库函数。
- 代码格式转换：
  - BaostockAdapter._to_bs_code 使用小写点号分隔（sz.000977）；ZzshareAdapter._to_ts_code 使用大写后缀（000977.SZ）。
- 财务数据：
  - BaostockAdapter 提供利润表、成长能力、现金流量表；ZzshareAdapter 对应接口返回空。
- 估值指标：
  - BaostockAdapter 可从 K 线中获取 peTTM 并映射至 pe_lyr；ZzshareAdapter 不直接提供，需依赖其他源或后续扩展。
- 板块与资金流：
  - ZzshareAdapter 提供行业板块排名与龙虎榜资金流；BaostockAdapter 不提供板块排名与资金流接口。

```mermaid
classDiagram
class BaostockAdapter {
+string source_name
+_ensure_login() bool
+_query_to_list(rs) List[dict]
+fetch_kline(codes, limit) Dict[str,list]
+fetch_quote(codes) Dict[str,dict]
+fetch_finance_lrb(codes) Dict[str,list]
+fetch_finance_xjll(codes) Dict[str,list]
+fetch_technical(codes) Dict[str,dict]
+fetch_fund_flow(codes) Dict[str,dict]
+fetch_sector_ranking() Dict[str,dict]
+fetch_margin(codes) Dict[str,dict]
+fetch_notice(codes) Dict[str,list]
-_to_bs_code(code) Optional[str]
}
class ZzshareAdapter
BaostockAdapter <.. ZzshareAdapter : "互补数据源"
```

图表来源
- [adapters/baostock_adapter.py:41-531](file://adapters/baostock_adapter.py#L41-L531)
- [adapters/zzshare_adapter.py:39-450](file://adapters/zzshare_adapter.py#L39-L450)

章节来源
- [adapters/baostock_adapter.py:64-91](file://adapters/baostock_adapter.py#L64-L91)
- [adapters/baostock_adapter.py:146-213](file://adapters/baostock_adapter.py#L146-L213)
- [adapters/baostock_adapter.py:219-307](file://adapters/baostock_adapter.py#L219-L307)
- [adapters/baostock_adapter.py:313-446](file://adapters/baostock_adapter.py#L313-L446)
- [adapters/baostock_adapter.py:480-530](file://adapters/baostock_adapter.py#L480-L530)

## 依赖关系分析
- 运行时依赖：
  - zzshare 库：可选导入，未安装时记录警告并降级。
  - yaml：用于加载字段映射配置。
- 系统集成：
  - data_sources.yaml 声明 zzshare 为 python_lib 类型，priority=2。
  - DataSourceManager 自动注册 python_lib 类型适配器，动态导入 adapters.zzshare_adapter.ZzshareAdapter。
  - FieldMapper 通过 field_mapping.yaml 驱动映射。

```mermaid
graph LR
Yaml["data_sources.yaml"] --> DSM["DataSourceManager"]
DSM --> ZZA["ZzshareAdapter"]
ZZA --> ZZLib["zzshare库"]
FM["FieldMapper"] --> FMYaml["field_mapping.yaml"]
ZZA --> FM
```

图表来源
- [data_sources.yaml:52-61](file://data_sources.yaml#L52-L61)
- [data_source_manager.py:288-319](file://data_source_manager.py#L288-L319)
- [field_mapping.yaml:79-125](file://field_mapping.yaml#L79-L125)

章节来源
- [data_source_manager.py:256-319](file://data_source_manager.py#L256-L319)
- [data_sources.yaml:52-61](file://data_sources.yaml#L52-L61)
- [field_mapping.yaml:79-125](file://field_mapping.yaml#L79-L125)

## 性能与优化建议
- 批处理与限频：
  - 当前实现逐码调用 zzshare.daily/stock_basic/plates_rank/lhb_stock_history，建议在调用层增加批处理与限频控制，避免瞬时高并发导致服务端拒绝或本地资源紧张。
- 缓存策略：
  - 对 stock_basic 结果进行内存缓存（按 ts_code 索引），减少重复查询。
  - 对板块排名结果按日期缓存，避免频繁刷新。
- 错误重试与退避：
  - 对网络异常或空结果实施指数退避重试（例如最多3次，间隔递增），提升鲁棒性。
- 数据裁剪：
  - fetch_kline 的 limit 参数应结合下游需求合理设置，避免过大导致传输与解析开销。
- 字段映射优化：
  - 优先选择命中概率高的 raw_keys 顺序，减少无效查找。
  - 对需要单位转换的字段（如金额）集中处理，避免重复转换。
- 日志与监控：
  - 保留现有 warning/debug 日志，增加关键指标统计（成功/失败次数、耗时分布），便于定位瓶颈。

[本节为通用指导，无需具体文件引用]

## 故障排查指南
- 未安装 zzshare：
  - 现象：初始化时记录“zzshare 未安装, 适配器不可用”，所有接口返回空。
  - 处理：安装指定版本（见源码注释提示），确保 import 成功。
- 代码格式转换失败：
  - 现象：_to_ts_code 返回 None，日志告警无法转换。
  - 处理：检查输入是否为合法 sz/sh/bj 前缀或 Tushare 风格代码，必要时修正。
- 数据为空：
  - 现象：daily/stock_basic/plates_rank/lhb_stock_history 返回空或空 DataFrame。
  - 处理：确认日期范围有效、标的上市状态正常、网络连通性良好。
- 字段映射缺失：
  - 现象：map_field 返回 None。
  - 处理：核对 field_mapping.yaml 中对应 stock_attr 的 raw_keys 是否与 zzshare 返回键一致。
- 与其他数据源冲突：
  - 现象：优先级与回退策略导致某些字段未被 zzshare 覆盖。
  - 处理：参考 docs/INTERFACE_MAP.md 的缺口与建议，调整主/回退源组合。

章节来源
- [adapters/zzshare_adapter.py:47-53](file://adapters/zzshare_adapter.py#L47-L53)
- [adapters/zzshare_adapter.py:409-449](file://adapters/zzshare_adapter.py#L409-L449)
- [field_mapping.yaml:79-125](file://field_mapping.yaml#L79-L125)
- [docs/INTERFACE_MAP.md:249-286](file://docs/INTERFACE_MAP.md#L249-L286)

## 结论
ZzshareAdapter 以轻量、免费、开箱即用的方式补齐了 A 股量化系统中的涨停原因、市场情绪、行业板块排名等独特维度，并与 Baostock 形成良好互补。通过 DataSourceManager 的动态注册与 FieldMapper 的配置驱动映射，系统实现了灵活可扩展的多源融合。尽管在财务、估值与完整资金流方面存在缺口，但通过合理的优先级与回退策略，整体数据质量与稳定性仍可满足多数策略需求。

[本节为总结性内容，无需具体文件引用]

## 附录：使用示例与最佳实践

### 典型使用流程
- 注册与获取适配器：
  - 通过 DataSourceManager.get_priority_sources 获取可用数据源列表，包含 zzshare。
  - 调用 get_adapter("zzshare") 获取适配器实例。
- 拉取 K 线与行情：
  - 调用 fetch_kline(codes, limit) 获取日 K 线。
  - 调用 fetch_quote(codes) 获取最新报价与基础信息。
- 板块与资金流：
  - 调用 fetch_sector_ranking() 获取行业板块排名。
  - 调用 fetch_fund_flow(codes) 获取龙虎榜级别资金流。
- 字段映射：
  - 使用 FieldMapper.map_field("zzshare", "price", raw) 将原始键映射为统一字段。

章节来源
- [data_source_manager.py:288-319](file://data_source_manager.py#L288-L319)
- [adapters/zzshare_adapter.py:59-110](file://adapters/zzshare_adapter.py#L59-L110)
- [adapters/zzshare_adapter.py:116-186](file://adapters/zzshare_adapter.py#L116-L186)
- [field_mapper.py:40-85](file://field_mapper.py#L40-L85)

### 配置选项说明
- 数据源配置（data_sources.yaml）：
  - type: "python_lib"
  - priority: 2（与 tdx 同优先级，作为补数/替代源）
  - description: 描述信息
- 字段映射（field_mapping.yaml）：
  - 针对 zzshare 定义了 price/change_pct/avg_amount/circ_market_cap/pe_lyr 及多项技术指标的 raw_keys 与 converter。
- 连接参数/超时/重试：
  - 当前 ZzshareAdapter 未内置连接参数、超时与重试配置；建议在调用层或 DataSourceManager 扩展中增加这些能力。

章节来源
- [data_sources.yaml:52-61](file://data_sources.yaml#L52-L61)
- [field_mapping.yaml:79-125](file://field_mapping.yaml#L79-L125)

### 与 Baostock 的差异化使用建议
- 当需要财务数据（利润表/成长/现金流）与 peTTM 估值时，优先使用 baostock 作为主源或回退源。
- 当需要涨停原因、市场情绪、行业板块排名时，优先使用 zzshare 作为主源或回退源。
- 对于 circ_market_cap 与完整资金流字段，保持 westock/tdx2db 为主源，zzshare 仅作补充验证。

章节来源
- [docs/INTERFACE_MAP.md:249-286](file://docs/INTERFACE_MAP.md#L249-L286)

### 单元测试要点
- 代码格式转换正确性（sz/sh/gem/tushare/空值）
- 不支持接口返回空集合
- 字段映射覆盖性与 raw_keys 有效性
- 默认数据源中包含 zzshare
- 字段映射器对 zzshare 的 price/change_pct 映射正确

章节来源
- [tests/test_zzshare_adapter.py:9-95](file://tests/test_zzshare_adapter.py#L9-L95)