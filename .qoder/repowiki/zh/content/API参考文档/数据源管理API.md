# 数据源管理API

<cite>
**本文引用的文件**   
- [data_source_manager.py](file://data_source_manager.py)
- [adapters/tdx2db_adapter.py](file://adapters/tdx2db_adapter.py)
- [adapters/zzshare_adapter.py](file://adapters/zzshare_adapter.py)
- [adapters/baostock_adapter.py](file://adapters/baostock_adapter.py)
- [field_mapping.py](file://field_mapping.py)
- [field_mapping.yaml](file://field_mapping.yaml)
- [data_sources.yaml](file://data_sources.yaml)
- [models.py](file://models.py)
- [tests/test_baostock_adapter.py](file://tests/test_baostock_adapter.py)
- [tests/test_zzshare_adapter.py](file://tests/test_zzshare_adapter.py)
- [docs/INTERFACE_MAP.md](file://docs/INTERFACE_MAP.md)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与连接池](#性能与连接池)
8. [故障转移与优先级](#故障转移与优先级)
9. [自定义适配器开发指南](#自定义适配器开发指南)
10. [配置格式规范](#配置格式规范)
11. [错误处理策略](#错误处理策略)
12. [测试要求与用例](#测试要求与用例)
13. [结论](#结论)

## 简介
本文件为数据源管理系统的API参考文档，聚焦 DataSourceManager 类的注册、查询与管理接口；定义数据源适配器的标准接口规范（含 fetch_kline、fetch_quote、fetch_technical、fetch_fund_flow、fetch_margin、fetch_finance_lrb、fetch_finance_xjll、fetch_sector_ranking、fetch_notice 等）；说明数据源优先级配置、故障转移机制与连接池管理；提供自定义数据源适配器的开发指南（基类继承、方法实现、字段映射与测试要求）；并给出配置格式、错误处理策略与性能优化建议。

## 项目结构
系统采用“管理器 + 适配器 + 字段映射”的分层设计：
- 数据源管理器负责加载配置、按优先级排序、注册与获取适配器、回退策略。
- 适配器封装具体数据源的访问细节，统一返回原始键名结构，交由上层 FieldMapper 做标准化。
- 字段映射将各数据源的原始键名映射到统一的 Stock 模型属性。

```mermaid
graph TB
DSM["DataSourceManager<br/>优先级/注册/回退"] --> |get_adapter()/register_adapter()| ADAPTERS["适配器集合"]
ADAPTERS --> TDX2DB["Tdx2dbAdapter<br/>DuckDB"]
ADAPTERS --> ZZSHARE["ZzshareAdapter<br/>Python库"]
ADAPTERS --> BAOSTOCK["BaostockAdapter<br/>Python库"]
DSM --> CFG["data_sources.yaml<br/>默认配置/优先级"]
FIELDMAP["field_mapping.yaml<br/>字段映射"] --> LAYER2["FieldMapper(上层)"]
LAYER2 --> MODELS["Stock 模型"]
```

图表来源
- [data_source_manager.py:159-348](file://data_source_manager.py#L159-L348)
- [adapters/tdx2db_adapter.py:42-362](file://adapters/tdx2db_adapter.py#L42-L362)
- [adapters/zzshare_adapter.py:39-450](file://adapters/zzshare_adapter.py#L39-L450)
- [adapters/baostock_adapter.py:41-531](file://adapters/baostock_adapter.py#L41-L531)
- [field_mapping.py:12-34](file://field_mapping.py#L12-L34)
- [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)
- [data_sources.yaml:8-71](file://data_sources.yaml#L8-L71)
- [models.py:17-195](file://models.py#L17-L195)

章节来源
- [data_source_manager.py:1-348](file://data_source_manager.py#L1-L348)
- [data_sources.yaml:8-71](file://data_sources.yaml#L8-L71)
- [field_mapping.py:12-34](file://field_mapping.py#L12-L34)
- [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)
- [models.py:17-195](file://models.py#L17-L195)

## 核心组件
- DataSourceAdapter（抽象基类）
  - 定义所有数据源必须实现的 fetch_* 系列方法，保证上层调用一致性。
  - 返回的数据保持数据源原始键名结构，由 Layer 2 的 FieldMapper 进行标准化。
- DataSourceManager（单例管理器）
  - 维护已注册适配器实例字典。
  - 按 priority 从高到低排序，提供 get_priority_sources()、get_fallback_source() 等能力。
  - 支持 register_adapter()、get_adapter()、register_all_adapters() 等自动注册逻辑。
  - 暴露全局 get_data_source_manager() / set_data_source_manager() 用于注入测试 Mock。

章节来源
- [data_source_manager.py:62-157](file://data_source_manager.py#L62-L157)
- [data_source_manager.py:159-348](file://data_source_manager.py#L159-L348)

## 架构总览
数据获取链路遵循三层架构：
- Layer 1 数据获取：通过 DataSourceManager 选择数据源，调用对应适配器的 fetch_* 方法获取原始数据。
- Layer 2 数据转换：FieldMapper 依据 field_mapping.yaml 将原始键名映射到 Stock 统一对象，并计算派生指标。
- Layer 3 业务流水线：筛选、评分、否决、生成操作计划与报告。

```mermaid
sequenceDiagram
participant Caller as "调用方"
participant Manager as "DataSourceManager"
participant Adapter as "具体适配器"
participant Store as "外部存储/API"
Caller->>Manager : get_priority_sources()
Manager-->>Caller : ["westock","tdx",...按优先级]
Caller->>Manager : get_adapter("tdx2db")
Manager-->>Caller : Tdx2dbAdapter
Caller->>Adapter : fetch_kline(codes, limit)
Adapter->>Store : DuckDB SQL 查询
Store-->>Adapter : 原始记录列表
Adapter-->>Caller : {code : [{date,open,...}]}
```

图表来源
- [data_source_manager.py:178-254](file://data_source_manager.py#L178-L254)
- [adapters/tdx2db_adapter.py:246-282](file://adapters/tdx2db_adapter.py#L246-L282)
- [docs/INTERFACE_MAP.md:209-248](file://docs/INTERFACE_MAP.md#L209-L248)

## 详细组件分析

### DataSourceAdapter 接口规范
- 必需方法（示例）
  - fetch_technical(codes): 技术指标（MACD/KDJ/RSI/MA），返回 {code:{指标键名:值}}
  - fetch_fund_flow(codes): 资金流向
  - fetch_quote(codes): 行情报价
  - fetch_margin(codes): 融资融券
  - fetch_finance_lrb(codes): 利润表（近4期）
  - fetch_finance_xjll(codes): 现金流量表（近4期）
  - fetch_sector_ranking(): 行业板块排名
  - fetch_notice(codes): 公告列表
  - fetch_kline(codes, limit=120): K线数据，返回 {code:[{date, open, high, low, close, volume, amount}, ...]}
- 约定
  - 返回值保持数据源原始键名结构，便于 FieldMapper 映射。
  - 未支持的接口可返回空字典或空列表，不影响整体流程。

章节来源
- [data_source_manager.py:62-157](file://data_source_manager.py#L62-L157)

### DataSourceManager API
- 构造与初始化
  - __init__(data_sources_config=None): 使用默认配置或传入配置，内部按 priority 排序。
- 注册与查询
  - register_adapter(source_name, adapter): 注册指定名称的适配器实例。
  - get_adapter(source_name): 获取指定名称的适配器，不存在返回 None。
  - register_all_adapters(): 根据配置 type 自动创建并注册适配器（如 duckdb、python_lib）。
- 优先级与回退
  - get_priority_sources(): 返回按优先级排序的数据源名称列表。
  - get_fallback_source(failed_source): 返回失败源之后的下一个可用源。
- 配置访问
  - get_source_config(source_name): 获取某数据源的配置字典。
  - available_sources: 已注册的可用数据源名称列表。
- 全局单例
  - get_data_source_manager(): 获取全局管理器实例。
  - set_data_source_manager(manager): 设置全局管理器（用于测试注入）。

章节来源
- [data_source_manager.py:159-348](file://data_source_manager.py#L159-L348)

### Tdx2dbAdapter（DuckDB）
- 关键能力
  - 懒连接 DuckDB，执行 SQL 查询，返回字典列表。
  - 提供 run_init/run_cron 工具方法，用于导入与增量更新本地通达信数据。
  - 实现 fetch_kline/fetch_quote/fetch_margin/fetch_finance_lrb/fetch_finance_xjll 等方法。
  - 对暂不支持的方法返回空结果，避免中断流程。
- 注意事项
  - 需要安装 duckdb 包；若缺失则发出警告并不可用。
  - 路径参数 db_path、tdx2db_path、dayfiledir 需正确配置。

章节来源
- [adapters/tdx2db_adapter.py:42-362](file://adapters/tdx2db_adapter.py#L42-L362)

### ZzshareAdapter（Python库）
- 关键能力
  - 通过 zzshare 库获取日K线、最新行情、板块排名、龙虎榜级资金流等。
  - 提供 _to_ts_code 工具方法，将内部代码格式转换为 zzshare 兼容格式。
  - 对不支持的接口返回空结果。
- 注意事项
  - 需要安装 zzshare 库；若缺失则发出警告并不可用。

章节来源
- [adapters/zzshare_adapter.py:39-450](file://adapters/zzshare_adapter.py#L39-L450)

### BaostockAdapter（Python库）
- 关键能力
  - 通过 baostock 库获取历史K线、最新行情（含peTTM）、利润表、现金流量表等。
  - 提供 _ensure_login/_ensure_logout 会话管理与 _to_bs_code 代码格式转换。
  - 对不支持的接口返回空结果。
- 注意事项
  - 需要安装 baostock 库；若缺失则发出警告并不可用。

章节来源
- [adapters/baostock_adapter.py:41-531](file://adapters/baostock_adapter.py#L41-L531)

### 字段映射与统一模型
- 字段映射
  - field_mapping.yaml 定义每个数据源的 raw_keys 与可选 converter（如 yi_to_yuan）。
  - field_mapping.py 在模块加载时读取映射配置，供 FieldMapper 使用。
- 统一模型
  - models.py 中的 Stock dataclass 定义了统一字段，Layer 2 将各源数据映射至此。

章节来源
- [field_mapping.py:12-34](file://field_mapping.py#L12-L34)
- [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)
- [models.py:17-195](file://models.py#L17-L195)

## 依赖关系分析
- 管理器与适配器
  - DataSourceManager 通过类型分支动态导入并注册适配器（duckdb、python_lib）。
- 适配器与外部依赖
  - Tdx2dbAdapter 依赖 duckdb；ZzshareAdapter 依赖 zzshare；BaostockAdapter 依赖 baostock。
- 字段映射与模型
  - FieldMapper 依赖 field_mapping.yaml 的映射规则，输出 Stock 对象。

```mermaid
classDiagram
class DataSourceAdapter {
+source_name : str
+config : dict
+fetch_technical(codes) Dict
+fetch_fund_flow(codes) Dict
+fetch_quote(codes) Dict
+fetch_margin(codes) Dict
+fetch_finance_lrb(codes) List
+fetch_finance_xjll(codes) List
+fetch_sector_ranking() Dict
+fetch_notice(codes) List
+fetch_kline(codes, limit) Dict
}
class DataSourceManager {
-_config : dict
-_adapters : Dict
-_priority_sources : List
+register_adapter(name, adapter)
+get_adapter(name) Optional
+get_priority_sources() List
+get_fallback_source(failed) Optional
+get_source_config(name) dict
+available_sources : List
+register_all_adapters()
}
class Tdx2dbAdapter
class ZzshareAdapter
class BaostockAdapter
DataSourceAdapter <|-- Tdx2dbAdapter
DataSourceAdapter <|-- ZzshareAdapter
DataSourceAdapter <|-- BaostockAdapter
DataSourceManager --> DataSourceAdapter : "管理/回退"
```

图表来源
- [data_source_manager.py:62-348](file://data_source_manager.py#L62-L348)
- [adapters/tdx2db_adapter.py:42-362](file://adapters/tdx2db_adapter.py#L42-L362)
- [adapters/zzshare_adapter.py:39-450](file://adapters/zzshare_adapter.py#L39-L450)
- [adapters/baostock_adapter.py:41-531](file://adapters/baostock_adapter.py#L41-L531)

## 性能与连接池
- DuckDB 连接复用
  - Tdx2dbAdapter 使用懒加载连接，避免重复建立连接开销。
- 批量与限制
  - fetch_kline 支持 limit 参数控制返回条数，减少网络与IO压力。
- 超时与异常
  - 外部命令执行（如 tdx2db init/cron）设置超时保护，避免阻塞。
- 建议
  - 在高并发场景下，可在应用层引入连接池或进程池，结合批处理与分页查询提升吞吐。
  - 对第三方库（zzshare、baostock）增加重试与退避策略，降低瞬时失败影响。

章节来源
- [adapters/tdx2db_adapter.py:73-110](file://adapters/tdx2db_adapter.py#L73-L110)
- [adapters/tdx2db_adapter.py:133-209](file://adapters/tdx2db_adapter.py#L133-L209)
- [adapters/zzshare_adapter.py:59-110](file://adapters/zzshare_adapter.py#L59-L110)
- [adapters/baostock_adapter.py:146-213](file://adapters/baostock_adapter.py#L146-L213)

## 故障转移与优先级
- 优先级配置
  - data_sources.yaml 中每个数据源声明 priority，数值越小优先级越高。
  - DEFAULT_DATA_SOURCES 提供默认配置，生产环境建议从配置文件加载。
- 回退机制
  - get_fallback_source(failed_source) 返回失败源之后的下一个可用源。
  - 上层可按优先级顺序尝试多个数据源，任一成功即返回结果。
- 自动注册
  - register_all_adapters() 根据 type 自动创建并注册适配器，新增数据源只需在配置中添加条目并在管理器中扩展类型分支。

```mermaid
flowchart TD
Start(["开始"]) --> LoadCfg["加载数据源配置<br/>按 priority 排序"]
LoadCfg --> TryFirst{"尝试最高优先级源"}
TryFirst --> |成功| ReturnOK["返回结果"]
TryFirst --> |失败| NextSrc["获取下一个回退源"]
NextSrc --> HasNext{"是否存在可用源?"}
HasNext --> |是| TryFirst
HasNext --> |否| FailAll["全部失败，返回空或错误"]
ReturnOK --> End(["结束"])
FailAll --> End
```

图表来源
- [data_source_manager.py:178-237](file://data_source_manager.py#L178-L237)
- [data_sources.yaml:8-71](file://data_sources.yaml#L8-L71)

章节来源
- [data_source_manager.py:178-237](file://data_source_manager.py#L178-L237)
- [data_sources.yaml:8-71](file://data_sources.yaml#L8-L71)

## 自定义适配器开发指南
- 步骤
  1. 新建适配器类，继承 DataSourceAdapter 抽象基类。
  2. 实现所有必需的 fetch_* 方法；若某功能暂不支持，返回空字典或空列表。
  3. 在 DataSourceManager.register_all_adapters() 中增加类型分支以支持自动注册。
  4. 在 field_mapping.yaml 中为该数据源添加字段映射（raw_keys、converter）。
  5. 在 tests 目录下编写单元测试，覆盖代码转换、空结果与映射完整性。
- 命名与标识
  - 适配器实例需设置 source_name 属性，与配置 key 一致。
  - 代码格式转换方法（如 _to_ts_code/_to_bs_code）应健壮处理多种输入格式。
- 测试要求
  - 验证 source_name 正确。
  - 验证不支持接口返回空结果。
  - 验证字段映射包含必要字段且 raw_keys 存在。
  - 验证 FieldMapper 能正确映射典型字段（price、change_pct、pe_lyr 等）。

章节来源
- [data_source_manager.py:256-319](file://data_source_manager.py#L256-L319)
- [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)
- [tests/test_baostock_adapter.py:1-123](file://tests/test_baostock_adapter.py#L1-L123)
- [tests/test_zzshare_adapter.py:1-96](file://tests/test_zzshare_adapter.py#L1-L96)

## 配置格式规范
- data_sources.yaml
  - 每个数据源条目包含 type、priority 及特定参数（如 db_path、tdx2db_path、dayfiledir）。
  - 支持 cli/mcp/python_lib/duckdb 等多种类型，type 决定自动注册逻辑。
- field_mapping.yaml
  - field_mappings 下按数据源名组织，每个目标字段定义 raw_keys 与可选 converter。
  - converters 定义通用转换（如 yi_to_yuan 乘以亿）。
- DEFAULT_DATA_SOURCES
  - 提供默认数据源配置，便于开发与快速启动。

章节来源
- [data_sources.yaml:8-71](file://data_sources.yaml#L8-L71)
- [field_mapping.yaml:1-223](file://field_mapping.yaml#L1-L223)
- [data_source_manager.py:22-59](file://data_source_manager.py#L22-L59)

## 错误处理策略
- 适配器层
  - 捕获外部库导入失败、登录失败、查询异常，记录日志并返回空结果，确保流程不中断。
- 管理器层
  - 注册失败时记录警告，跳过该数据源继续其他源注册。
  - 回退逻辑基于优先级列表查找下一个可用源。
- 外部命令
  - 对 tdx2db init/cron 设置超时保护，失败时记录错误信息。

章节来源
- [adapters/tdx2db_adapter.py:67-110](file://adapters/tdx2db_adapter.py#L67-L110)
- [adapters/tdx2db_adapter.py:133-209](file://adapters/tdx2db_adapter.py#L133-L209)
- [adapters/zzshare_adapter.py:49-54](file://adapters/zzshare_adapter.py#L49-L54)
- [adapters/baostock_adapter.py:54-78](file://adapters/baostock_adapter.py#L54-L78)
- [data_source_manager.py:273-319](file://data_source_manager.py#L273-L319)

## 测试要求与用例
- 适配器单元测试
  - 验证代码格式转换（如 sz/sh/bj 前缀与点号分隔格式互转）。
  - 验证不支持接口返回空结果。
  - 验证字段映射覆盖度与 raw_keys 存在性。
  - 验证 FieldMapper 映射典型字段（price、change_pct、pe_lyr 等）。
  - 验证 source_name 属性正确。
- 配置常量测试
  - 验证 config 模块常量加载与合并行为（权重总和、排除前缀等）。

章节来源
- [tests/test_baostock_adapter.py:1-123](file://tests/test_baostock_adapter.py#L1-L123)
- [tests/test_zzshare_adapter.py:1-96](file://tests/test_zzshare_adapter.py#L1-L96)

## 结论
本系统通过 DataSourceManager 统一管理多数据源适配器，结合优先级与回退机制保障高可用；适配器层屏蔽外部差异，FieldMapper 将原始数据标准化至 Stock 模型；配置驱动化使得新增数据源与维护成本显著降低。建议在工程实践中完善连接池与重试策略，持续补充字段映射与测试用例，以提升稳定性与可扩展性。