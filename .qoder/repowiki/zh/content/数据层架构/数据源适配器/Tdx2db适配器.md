# Tdx2db适配器

<cite>
**本文引用的文件**   
- [adapters/tdx2db_adapter.py](file://adapters/tdx2db_adapter.py)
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
7. [性能考虑](#性能考虑)
8. [故障排除指南](#故障排除指南)
9. [结论](#结论)
10. [附录](#附录)

## 简介
本文件系统化文档化 Tdx2db 数据源适配器的实现细节，重点解释 Tdx2dbAdapter 类如何处理通达信本地数据库查询、DuckDB 连接管理、SQL 查询构建与结果解析；说明 K 线数据、技术指标和历史行情的本地存储结构与查询策略；阐述 tdx2db.exe 工具的集成方式与命令行调用机制；提供数据库路径配置、表结构说明和数据同步策略；并给出性能调优建议（索引优化、查询缓存、批量处理）、部署指南与故障排除方法（含数据库损坏修复与迁移方案）。

## 项目结构
Tdx2db 适配器位于 adapters 包中，通过 data_source_manager 动态注册为“duckdb”类型的数据源。配置文件 data_sources.yaml 声明了 tdx2db 的优先级、数据库路径、工具路径等关键参数。

```mermaid
graph TB
subgraph "数据源层"
DSM["DataSourceManager<br/>按优先级管理适配器"]
CFG["data_sources.yaml<br/>声明 tdx2db 配置"]
end
subgraph "适配器层"
TDX2DB["Tdx2dbAdapter<br/>DuckDB 读写封装"]
end
subgraph "外部依赖"
DUCK["DuckDB Python 驱动"]
EXE["tdx2db.exe<br/>init/cron 命令"]
VIPDOC["通达信 vipdoc 日线目录"]
end
CFG --> DSM
DSM --> TDX2DB
TDX2DB --> DUCK
TDX2DB --> EXE
EXE --> VIPDOC
```

图表来源
- [data_source_manager.py:159-319](file://data_source_manager.py#L159-L319)
- [data_sources.yaml:62-69](file://data_sources.yaml#L62-L69)
- [adapters/tdx2db_adapter.py:42-84](file://adapters/tdx2db_adapter.py#L42-L84)

章节来源
- [data_source_manager.py:159-319](file://data_source_manager.py#L159-L319)
- [data_sources.yaml:62-69](file://data_sources.yaml#L62-L69)
- [adapters/tdx2db_adapter.py:42-84](file://adapters/tdx2db_adapter.py#L42-L84)

## 核心组件
- Tdx2dbAdapter：封装 DuckDB 连接、SQL 执行、表/列元信息探测、行情/K 线/财务等数据获取接口，以及 tdx2db.exe 的 init/cron 子命令调用。
- DataSourceManager：根据 data_sources.yaml 自动注册 duckdb 类型适配器，构造 Tdx2dbAdapter 实例并注入 db_path、tdx2db_path、dayfiledir 等配置。
- data_sources.yaml：声明 tdx2db 数据源的 type、priority、db_path、tdx2db_path、dayfiledir 等。

章节来源
- [adapters/tdx2db_adapter.py:42-127](file://adapters/tdx2db_adapter.py#L42-L127)
- [data_source_manager.py:256-319](file://data_source_manager.py#L256-L319)
- [data_sources.yaml:62-69](file://data_sources.yaml#L62-L69)

## 架构总览
Tdx2db 适配器作为 Layer 1 数据源之一，负责从本地 DuckDB 读取由 tdx2db.exe 导入的通达信历史数据。整体流程如下：
- 初始化阶段：运行 tdx2db.exe init，将通达信 vipdoc 日线数据导入 DuckDB。
- 增量更新：定时或按需运行 tdx2db.exe cron，增量更新日线和可选分钟线。
- 运行时查询：通过 DuckDB 只读连接执行 SQL，返回统一格式的结果供上层使用。

```mermaid
sequenceDiagram
participant App as "应用/上层模块"
participant Manager as "DataSourceManager"
participant Adapter as "Tdx2dbAdapter"
participant Duck as "DuckDB 驱动"
participant Exe as "tdx2db.exe"
participant FS as "文件系统(数据库/通达信数据)"
App->>Manager : 请求数据源(tdx2db)
Manager->>Adapter : 构造并注册(duckdb类型)
App->>Adapter : run_init(dayfiledir)
Adapter->>Exe : 执行 init --dburi duckdb : //... --dayfiledir ...
Exe->>FS : 读取通达信vipdoc并写入DuckDB
Exe-->>Adapter : 返回成功/失败
App->>Adapter : fetch_kline/fetch_quote/...
Adapter->>Duck : connect(db_path, read_only=True)
Adapter->>Duck : execute(sql, params)
Duck-->>Adapter : 结果集
Adapter-->>App : {code : {...}} 或 {code : [...]}
```

图表来源
- [data_source_manager.py:273-286](file://data_source_manager.py#L273-L286)
- [adapters/tdx2db_adapter.py:133-209](file://adapters/tdx2db_adapter.py#L133-L209)
- [adapters/tdx2db_adapter.py:73-110](file://adapters/tdx2db_adapter.py#L73-L110)

## 详细组件分析

### Tdx2dbAdapter 类设计
- 连接管理
  - 懒加载单例连接：首次访问时建立 DuckDB 只读连接，后续复用。
  - 异常保护：连接失败记录错误日志并返回 None，避免阻塞上层。
- SQL 执行与结果解析
  - 统一的 _query 方法：支持带参执行，自动提取列名并转换为字典列表。
  - 元信息探测：_list_tables/_list_columns 基于 information_schema 动态发现表与列。
- 数据维护
  - run_init：调用 tdx2db.exe init，传入 dburi 和 dayfiledir，完成全量导入。
  - run_cron：调用 tdx2db.exe cron，可选包含分钟线，完成增量更新。
- 数据获取接口
  - fetch_quote：从最新报价相关表取每只股票最近一条记录。
  - fetch_kline：从 K 线/日线表取最近 N 条并按日期正序返回。
  - fetch_margin/fetch_finance_lrb/fetch_finance_xjll：分别取融资融券、利润表、现金流量表。
  - fetch_technical/fetch_fund_flow/fetch_sector_ranking/fetch_notice：当前返回空字典，表示暂不支持或由上层派生。

```mermaid
classDiagram
class Tdx2dbAdapter {
+string source_name
+string db_path
+string tdx2db_path
+string dayfiledir
-object _conn
+__init__(db_path, tdx2db_path, dayfiledir)
-_get_conn() object
-_query(sql, params) dict[]
-_list_tables() str[]
-_list_columns(table) str[]
+run_init(dayfiledir) bool
+run_cron(include_min) bool
+fetch_quote(codes) Dict~str, dict~
+fetch_kline(codes, limit) Dict~str, list~
+fetch_margin(codes) Dict~str, dict~
+fetch_finance_lrb(codes) Dict~str, list~
+fetch_finance_xjll(codes) Dict~str, list~
+fetch_technical(codes) Dict~str, dict~
+fetch_fund_flow(codes) Dict~str, dict~
+fetch_sector_ranking() Dict~str, dict~
+fetch_notice(codes) Dict~str, list~
}
```

图表来源
- [adapters/tdx2db_adapter.py:42-127](file://adapters/tdx2db_adapter.py#L42-L127)
- [adapters/tdx2db_adapter.py:133-209](file://adapters/tdx2db_adapter.py#L133-L209)
- [adapters/tdx2db_adapter.py:215-361](file://adapters/tdx2db_adapter.py#L215-L361)

章节来源
- [adapters/tdx2db_adapter.py:42-127](file://adapters/tdx2db_adapter.py#L42-L127)
- [adapters/tdx2db_adapter.py:133-209](file://adapters/tdx2db_adapter.py#L133-L209)
- [adapters/tdx2db_adapter.py:215-361](file://adapters/tdx2db_adapter.py#L215-L361)

### DuckDB 连接管理与 SQL 查询构建
- 连接生命周期
  - 首次调用 _get_conn 时创建只读连接，后续复用，降低重复打开开销。
  - 若 DuckDB 未安装则跳过连接并记录警告，保证系统可降级运行。
- SQL 执行
  - 统一入口 _query 支持参数化执行，避免拼接风险。
  - 自动从 result.description 提取列名，将行转为字典列表，便于上层消费。
- 元信息探测
  - 使用 information_schema.tables/columns 动态枚举表与列，提高对未知表结构的兼容性。

```mermaid
flowchart TD
Start(["进入 _query"]) --> GetConn["_get_conn()"]
GetConn --> ConnOK{"连接可用?"}
ConnOK --> |否| ReturnEmpty["返回 []"]
ConnOK --> |是| Exec["conn.execute(sql, params?)"]
Exec --> Desc["读取 description 获取列名"]
Desc --> Fetch["fetchall() 获取所有行"]
Fetch --> Map["zip(columns, row) -> dict"]
Map --> ReturnList["返回字典列表"]
ReturnEmpty --> End(["结束"])
ReturnList --> End
```

图表来源
- [adapters/tdx2db_adapter.py:73-110](file://adapters/tdx2db_adapter.py#L73-L110)

章节来源
- [adapters/tdx2db_adapter.py:73-110](file://adapters/tdx2db_adapter.py#L73-L110)

### tdx2db.exe 集成与命令行调用机制
- 全量导入
  - 调用 tdx2db.exe init，参数包括 --dburi 指向 DuckDB 文件、--dayfiledir 指向通达信 vipdoc 目录。
  - 超时控制：默认最长等待 600 秒，失败记录 stderr 并返回 False。
- 增量更新
  - 调用 tdx2db.exe cron，可选 --min 以同时导入 1 分钟分时数据。
  - 超时控制：默认最长等待 300 秒。
- 错误处理
  - 捕获 subprocess.TimeoutExpired 与通用异常，记录错误日志并返回失败状态。

```mermaid
sequenceDiagram
participant Caller as "调用方"
participant Adapter as "Tdx2dbAdapter.run_init/run_cron"
participant Sub as "subprocess.run"
participant Exe as "tdx2db.exe"
Caller->>Adapter : run_init(dayfiledir)
Adapter->>Sub : 执行 [tdx2db.exe, init, --dburi, --dayfiledir]
Sub->>Exe : 启动进程
Exe-->>Sub : 返回码+输出
Sub-->>Adapter : 返回结果对象
Adapter-->>Caller : True/False
Caller->>Adapter : run_cron(include_min)
Adapter->>Sub : 执行 [tdx2db.exe, cron, --dburi, [--min]]
Sub->>Exe : 启动进程
Exe-->>Sub : 返回码+输出
Sub-->>Adapter : 返回结果对象
Adapter-->>Caller : True/False
```

图表来源
- [adapters/tdx2db_adapter.py:133-209](file://adapters/tdx2db_adapter.py#L133-L209)

章节来源
- [adapters/tdx2db_adapter.py:133-209](file://adapters/tdx2db_adapter.py#L133-L209)

### 数据模型与表结构说明
- 表发现策略
  - 适配器不硬编码表名，而是通过 information_schema 动态发现表与列，再根据名称关键字匹配目标表（如包含 kline/daily/quote/margin/finance/xjll 等）。
- 典型表族（依据代码推断）
  - 行情/日线表：名称包含 daily/kline，用于 fetch_kline 与 fetch_quote。
  - 融资融券表：名称包含 margin，用于 fetch_margin。
  - 财务报表表：名称包含 finance/lrb/xjll/cash，用于利润表与现金流量表。
- 字段约定
  - 查询结果以列名为键的字典形式返回，具体字段名取决于 tdx2db 导出时的 schema。
  - 对于 fetch_kline，结果会按日期倒序取出后再反转，确保返回正序时间序列。

章节来源
- [adapters/tdx2db_adapter.py:112-127](file://adapters/tdx2db_adapter.py#L112-L127)
- [adapters/tdx2db_adapter.py:215-336](file://adapters/tdx2db_adapter.py#L215-L336)

### 数据获取接口与返回格式
- fetch_quote
  - 从最新报价相关表逐码取最近一条记录，返回 {code: {字段: 值}}。
- fetch_kline
  - 从 K 线/日线表逐码取最近 N 条，返回 {code: [{date, open, high, low, close, volume, amount}, ...]}。
- fetch_margin
  - 从融资融券表逐码取最近一条，返回 {code: {字段: 值}}。
- fetch_finance_lrb / fetch_finance_xjll
  - 从财务报表表逐码取最近 4 期，返回 {code: [行列表]}。
- fetch_technical / fetch_fund_flow / fetch_sector_ranking / fetch_notice
  - 当前返回空字典，表示暂不支持或需上层派生计算。

章节来源
- [adapters/tdx2db_adapter.py:215-361](file://adapters/tdx2db_adapter.py#L215-L361)

### 数据同步策略
- 全量导入
  - 首次使用前必须执行 run_init，指定通达信 vipdoc 目录，将历史数据完整导入 DuckDB。
- 增量更新
  - 日常运行 run_cron，可选择是否包含分钟线数据，保持数据库与通达信数据一致。
- 回退与容错
  - 若 DuckDB 不可用或连接失败，查询返回空结果，上层可回退到其他数据源。

章节来源
- [adapters/tdx2db_adapter.py:133-209](file://adapters/tdx2db_adapter.py#L133-L209)
- [adapters/tdx2db_adapter.py:73-84](file://adapters/tdx2db_adapter.py#L73-L84)

## 依赖关系分析
- 内部依赖
  - DataSourceManager 在注册 duckdb 类型数据源时，动态导入 Tdx2dbAdapter 并注入配置项。
- 外部依赖
  - DuckDB Python 驱动：可选导入，缺失时记录警告并禁用该适配器。
  - tdx2db.exe：通过 subprocess 调用，负责数据导入与增量更新。
  - 通达信 vipdoc：全量导入的数据源目录。

```mermaid
graph LR
DSM["DataSourceManager"] --> |import| TDX2DB["Tdx2dbAdapter"]
TDX2DB --> |connect| DUCK["duckdb 驱动"]
TDX2DB --> |subprocess| EXE["tdx2db.exe"]
EXE --> |读取| VIP["通达信 vipdoc"]
```

图表来源
- [data_source_manager.py:273-286](file://data_source_manager.py#L273-L286)
- [adapters/tdx2db_adapter.py:34-39](file://adapters/tdx2db_adapter.py#L34-L39)
- [adapters/tdx2db_adapter.py:133-209](file://adapters/tdx2db_adapter.py#L133-L209)

章节来源
- [data_source_manager.py:273-286](file://data_source_manager.py#L273-L286)
- [adapters/tdx2db_adapter.py:34-39](file://adapters/tdx2db_adapter.py#L34-L39)
- [adapters/tdx2db_adapter.py:133-209](file://adapters/tdx2db_adapter.py#L133-L209)

## 性能考虑
- 连接复用
  - 采用懒加载与单连接复用，减少频繁打开/关闭 DuckDB 文件的开销。
- 只读模式
  - 连接以只读模式打开，避免并发写冲突，提升多进程/多线程读取稳定性。
- 查询优化
  - 使用 LIMIT 限制返回行数，避免拉取过多历史数据。
  - 按 code 过滤并 ORDER BY date DESC，结合 DuckDB 的向量化引擎，通常可获得良好性能。
- 批处理建议
  - 对大批量 codes 的查询，可在上层进行分批循环，避免单次 SQL 参数过多导致内存压力。
- 索引与统计
  - 表结构与索引由 tdx2db 创建与维护；如需进一步优化，建议在 tdx2db 侧增加针对 code/date 的索引或物化视图。
- 缓存策略
  - 可在上层对热点标的的最近 N 日 K 线做短时缓存，减少重复查询。

[本节为通用性能指导，无需特定文件引用]

## 故障排除指南
- DuckDB 未安装
  - 现象：适配器初始化时记录警告，连接返回 None。
  - 处理：安装 DuckDB Python 包后重试。
- 数据库路径无效或权限不足
  - 现象：连接失败，记录错误日志。
  - 处理：检查 db_path 是否存在且可读，确保进程有读取权限。
- tdx2db.exe 不存在或路径错误
  - 现象：run_init/run_cron 报错并返回 False。
  - 处理：确认 tdx2db_path 正确并可执行。
- 通达信 vipdoc 目录为空或路径错误
  - 现象：run_init 失败，提示未指定 dayfiledir 或导入失败。
  - 处理：设置正确的 dayfiledir，并确保通达信客户端已下载日线数据。
- 超时
  - 现象：init 超过 600 秒、cron 超过 300 秒抛出超时异常。
  - 处理：检查磁盘 I/O 与数据规模，必要时调整超时或分批次导入。
- 数据库损坏修复
  - 建议：重新执行 run_init 覆盖重建；或备份现有数据库后删除重建。
- 数据迁移
  - 建议：复制 DuckDB 文件至新位置，并在配置中更新 db_path；确保新旧环境 DuckDB 版本兼容。

章节来源
- [adapters/tdx2db_adapter.py:67-84](file://adapters/tdx2db_adapter.py#L67-L84)
- [adapters/tdx2db_adapter.py:133-209](file://adapters/tdx2db_adapter.py#L133-L209)

## 结论
Tdx2db 适配器通过 DuckDB 提供高性能的本地历史数据访问能力，并以 tdx2db.exe 作为数据导入与增量更新的桥梁。其设计强调可插拔与容错：动态表发现、只读连接复用、参数化查询与完善的错误日志，使其易于集成到更高层的数据管线中。配合合理的索引与缓存策略，可在大规模历史数据场景下获得稳定高效的查询体验。

[本节为总结性内容，无需特定文件引用]

## 附录

### 配置项说明
- data_sources.yaml 中的 tdx2db 条目
  - type: duckdb
  - priority: 2
  - db_path: DuckDB 数据库文件路径
  - tdx2db_path: tdx2db.exe 可执行文件路径
  - dayfiledir: 通达信 vipdoc 日线数据目录（用于全量导入）

章节来源
- [data_sources.yaml:62-69](file://data_sources.yaml#L62-L69)

### 数据覆盖与互补
- tdx2db 优势：本地库大量历史数据，适合离线分析与回测。
- 短板：财务不完整、缺资金流/板块排名等，需与其他数据源互补。

章节来源
- [docs/INTERFACE_MAP.md:274-283](file://docs/INTERFACE_MAP.md#L274-L283)