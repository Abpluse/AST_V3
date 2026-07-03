# Baostock适配器

<cite>
**本文引用的文件**
- [adapters/baostock_adapter.py](file://adapters/baostock_adapter.py)
- [data_source_manager.py](file://data_source_manager.py)
- [field_mapping.yaml](file://field_mapping.yaml)
- [field_mapping.py](file://field_mapping.py)
- [tests/test_baostock_adapter.py](file://tests/test_baostock_adapter.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与可用性考虑](#性能与可用性考虑)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录：配置与使用示例](#附录配置与使用示例)

## 简介
本文件系统化文档化 Baostock 数据源适配器的实现细节，重点说明 BaostockAdapter 如何集成免费证券数据接口，覆盖 K线、行情报价、利润表、现金流量表等数据获取方法。同时解释与 baostock 库的交互方式、连接管理、错误处理机制，以及字段映射与上层 FieldMapper 的协作关系。文末提供完整的配置与使用指引，包括认证设置、请求频率控制与缓存策略建议，并给出在项目中集成与使用的参考路径。

## 项目结构
围绕 Baostock 适配器的关键文件与职责如下：
- adapters/baostock_adapter.py：Baostock 数据源适配器实现，封装登录/登出、查询转换、K线/财务/行业数据拉取、代码格式转换等。
- data_source_manager.py：数据源管理器，负责按优先级注册和回退 Python 库类型适配器（包含 baostock）。
- field_mapping.yaml：各数据源的字段映射配置，定义从原始键名到统一字段名的映射规则。
- field_mapping.py：加载字段映射配置，供 FieldMapper 使用。
- tests/test_baostock_adapter.py：针对适配器行为与字段映射的单元测试。

```mermaid
graph TB
A["应用层<br/>Pipeline/Planner"] --> B["DataSourceManager<br/>注册与回退"]
B --> C["BaostockAdapter<br/>Python库适配器"]
C --> D["baostock 库<br/>BS接口"]
C --> E["字段映射配置<br/>field_mapping.yaml"]
E --> F["FieldMapper<br/>统一字段输出"]
```

图表来源
- [data_source_manager.py:256-319](file://data_source_manager.py#L256-L319)
- [adapters/baostock_adapter.py:41-92](file://adapters/baostock_adapter.py#L41-L92)
- [field_mapping.py:12-33](file://field_mapping.py#L12-L33)

章节来源
- [adapters/baostock_adapter.py:1-531](file://adapters/baostock_adapter.py#L1-L531)
- [data_source_manager.py:1-348](file://data_source_manager.py#L1-L348)
- [field_mapping.py:1-34](file://field_mapping.py#L1-L34)
- [field_mapping.yaml:173-215](file://field_mapping.yaml#L173-L215)
- [tests/test_baostock_adapter.py:1-123](file://tests/test_baostock_adapter.py#L1-L123)

## 核心组件
- BaostockAdapter：实现 DataSourceAdapter 抽象接口的 Python 库类型适配器，负责与 baostock 库交互，返回与其他适配器一致的字典结构，便于 Layer 2 进行字段映射与计算。
- DataSourceManager：根据配置动态注册 Python 库适配器（如 baostock），并提供优先级与回退能力。
- 字段映射：通过 field_mapping.yaml 将 baostock 原始字段（如 close、pctChg、peTTM）映射为系统统一字段（price、change_pct、pe_lyr 等）。

章节来源
- [adapters/baostock_adapter.py:41-92](file://adapters/baostock_adapter.py#L41-L92)
- [data_source_manager.py:288-319](file://data_source_manager.py#L288-L319)
- [field_mapping.yaml:173-215](file://field_mapping.yaml#L173-L215)

## 架构总览
Baostock 适配器作为 Layer 1 的数据源之一，遵循以下流程：
- 初始化时声明 source_name 为 "baostock"，懒登录 baostock 服务。
- 调用 fetch_* 方法前确保已登录；失败则记录警告并返回空结果。
- 查询 baostock 接口后，将 ResultData 转换为字符串字典列表，并进行安全类型转换。
- 对不支持的接口（资金流向、板块排名、融资融券、公告）返回空字典，由上层决定回退或忽略。
- 技术指标由 Layer 2 基于 K线派生，因此 fetch_technical 直接返回空。

```mermaid
sequenceDiagram
participant App as "应用层"
participant DSM as "DataSourceManager"
participant BA as "BaostockAdapter"
participant BS as "baostock库"
participant FM as "FieldMapper(上层)"
App->>DSM : 获取适配器("baostock")
DSM-->>App : 返回 BaostockAdapter 实例
App->>BA : fetch_kline(codes, limit)
BA->>BA : _ensure_login()
BA->>BS : login()
BS-->>BA : 登录状态
BA->>BS : query_history_k_data_plus(...)
BS-->>BA : ResultData
BA->>BA : _query_to_list() + _safe_float()
BA-->>App : {code : [{date, open, high, low, close, volume, amount}]}
App->>FM : 字段映射(统一字段)
FM-->>App : 标准化数据
```

图表来源
- [data_source_manager.py:288-319](file://data_source_manager.py#L288-L319)
- [adapters/baostock_adapter.py:64-92](file://adapters/baostock_adapter.py#L64-L92)
- [adapters/baostock_adapter.py:146-213](file://adapters/baostock_adapter.py#L146-L213)
- [field_mapping.py:12-33](file://field_mapping.py#L12-L33)

## 详细组件分析

### 类结构与关系
BaostockAdapter 继承自 ABC，实现 DataSourceAdapter 约定的 fetch_* 方法。其内部维护登录状态，提供工具方法用于查询结果转换与安全数值转换。

```mermaid
classDiagram
class DataSourceAdapter {
<<abstract>>
+fetch_technical(codes) Dict[str, dict]
+fetch_fund_flow(codes) Dict[str, dict]
+fetch_quote(codes) Dict[str, dict]
+fetch_margin(codes) Dict[str, dict]
+fetch_finance_lrb(codes) Dict[str, list]
+fetch_finance_xjll(codes) Dict[str, list]
+fetch_sector_ranking() Dict[str, dict]
+fetch_notice(codes) Dict[str, list]
+fetch_kline(codes, limit) Dict[str, list]
}
class BaostockAdapter {
-source_name : string
-_logged_in : bool
+__init__()
-_ensure_login() bool
-_ensure_logout() void
-_query_to_list(rs) List[dict]
-_safe_float(value) Optional[float]
-_get_current_quarter() tuple
+fetch_kline(codes, limit) Dict[str, list]
+fetch_quote(codes) Dict[str, dict]
+fetch_finance_lrb(codes) Dict[str, list]
+fetch_finance_xjll(codes) Dict[str, list]
+fetch_technical(codes) Dict[str, dict]
+fetch_fund_flow(codes) Dict[str, dict]
+fetch_sector_ranking() Dict[str, dict]
+fetch_margin(codes) Dict[str, dict]
+fetch_notice(codes) Dict[str, list]
-_to_bs_code(code) Optional[str]
}
DataSourceAdapter <|-- BaostockAdapter
```

图表来源
- [data_source_manager.py:62-157](file://data_source_manager.py#L62-L157)
- [adapters/baostock_adapter.py:41-531](file://adapters/baostock_adapter.py#L41-L531)

章节来源
- [data_source_manager.py:62-157](file://data_source_manager.py#L62-L157)
- [adapters/baostock_adapter.py:41-531](file://adapters/baostock_adapter.py#L41-L531)

### 连接管理与会话控制
- 懒登录：首次查询前调用 _ensure_login，尝试 bs.login()，成功则标记 _logged_in=True。
- 自动登出：析构时调用 _ensure_logout，释放连接。
- 异常保护：登录失败或异常时记录警告并返回 False，上层方法据此返回空结果。

```mermaid
flowchart TD
Start(["进入 fetch_*"]) --> CheckLogin["_ensure_login()"]
CheckLogin --> Logged{"已登录?"}
Logged --> |是| Proceed["执行查询"]
Logged --> |否| TryLogin["bs.login()"]
TryLogin --> LoginOK{"登录成功?"}
LoginOK --> |是| Proceed
LoginOK --> |否| ReturnEmpty["返回空结果"]
Proceed --> End(["结束"])
ReturnEmpty --> End
```

图表来源
- [adapters/baostock_adapter.py:64-92](file://adapters/baostock_adapter.py#L64-L92)
- [adapters/baostock_adapter.py:146-213](file://adapters/baostock_adapter.py#L146-L213)

章节来源
- [adapters/baostock_adapter.py:64-92](file://adapters/baostock_adapter.py#L64-L92)

### 查询辅助与类型转换
- _query_to_list：遍历 ResultData，将每行转为字典，所有值均为字符串；若 error_code != '0'，记录警告并返回空列表。
- _safe_float：安全地将字符串或 None 转为 float，失败返回 None。
- _get_current_quarter：根据当前日期计算年/季度，用于财务数据查询。

章节来源
- [adapters/baostock_adapter.py:97-141](file://adapters/baostock_adapter.py#L97-L141)

### K线数据 fetch_kline
- 参数：codes（股票代码列表）、limit（天数）。
- 逻辑：
  - 确保登录。
  - 对每个 code 转换为 baostock 兼容格式（sz.000977/sh.600519/bj.xxxxxx）。
  - 估算起始日期：以 limit 交易日为基础，乘以约 1.5 倍自然日缓冲，再增加固定缓冲天数，避免跨节假日导致数据不足。
  - 调用 bs.query_history_k_data_plus，指定字段集（含 peTTM/pbMRQ/turn/pctChg/isST 等），frequency="d"，adjustflag="2"（前复权）。
  - 取最近 limit 条并按日期正序排序，构造 {date, open, high, low, close, volume, amount} 列表。
- 返回值：{code: kline_list}。

```mermaid
sequenceDiagram
participant BA as "BaostockAdapter"
participant BS as "baostock库"
BA->>BA : _ensure_login()
loop 遍历 codes
BA->>BA : _to_bs_code(code)
BA->>BS : query_history_k_data_plus(bs_code, fields, start_date, end_date, frequency, adjustflag)
BS-->>BA : ResultData
BA->>BA : _query_to_list(rs)
BA->>BA : 取最后limit条并排序
end
BA-->>BA : 返回 {code : kline_list}
```

图表来源
- [adapters/baostock_adapter.py:146-213](file://adapters/baostock_adapter.py#L146-L213)
- [adapters/baostock_adapter.py:480-531](file://adapters/baostock_adapter.py#L480-L531)

章节来源
- [adapters/baostock_adapter.py:146-213](file://adapters/baostock_adapter.py#L146-L213)

### 行情报价 fetch_quote
- 参数：codes（股票代码列表）。
- 逻辑：
  - 确保登录。
  - 对每个 code 获取最近日线（近20天窗口），取最新一行，提取 price、change_percent、amount、volume、pctChg、turn、peTTM、isST 等。
  - 批量补充 stock_industry（行业分类）与 stock_basic（名称），填充 sector 与 name/code_name。
- 返回值：{code: quote_dict}。

```mermaid
sequenceDiagram
participant BA as "BaostockAdapter"
participant BS as "baostock库"
BA->>BA : _ensure_login()
loop 遍历 codes
BA->>BS : query_history_k_data_plus(bs_code, fields, window=20d)
BS-->>BA : ResultData
BA->>BA : 取最新行构建 raw
end
loop 批量补充
BA->>BS : query_stock_industry(bs_code)
BS-->>BA : ResultData
BA->>BS : query_stock_basic(bs_code)
BS-->>BA : ResultData
BA->>BA : 填充 sector/name/code_name
end
BA-->>BA : 返回 {code : quote_dict}
```

图表来源
- [adapters/baostock_adapter.py:219-307](file://adapters/baostock_adapter.py#L219-L307)

章节来源
- [adapters/baostock_adapter.py:219-307](file://adapters/baostock_adapter.py#L219-L307)

### 利润表 fetch_finance_lrb
- 参数：codes（股票代码列表）。
- 逻辑：
  - 确保登录。
  - 计算当前年/季度，循环近4期（当前季度及前三季），调用 bs.query_profit_data 获取净利润、epsTTM、roeAvg、npMargin、MBRevenue、totalShare 等。
  - 调用 bs.query_growth_data 获取 YOY 增长（YOYNI/YOYEPSBasic），写入 records[0] 的 revenue_growth/net_profit_growth。
- 返回值：{code: [records]}。

```mermaid
flowchart TD
Start(["开始"]) --> Login["_ensure_login()"]
Login --> CalcQ["计算当前年/季度"]
CalcQ --> Loop4["循环近4期"]
Loop4 --> Profit["query_profit_data(year, quarter)"]
Profit --> BuildRec["构建 record (净利润/epsTTM/roeAvg/npMargin/MBRevenue/totalShare)"]
BuildRec --> Growth["query_growth_data(year, quarter)"]
Growth --> Merge["合并 YOY 增长到第一条记录"]
Merge --> NextQ{"还有下一期?"}
NextQ --> |是| Loop4
NextQ --> |否| Return["返回 {code: records}"]
```

图表来源
- [adapters/baostock_adapter.py:313-382](file://adapters/baostock_adapter.py#L313-L382)

章节来源
- [adapters/baostock_adapter.py:313-382](file://adapters/baostock_adapter.py#L313-L382)

### 现金流量表 fetch_finance_xjll
- 参数：codes（股票代码列表）。
- 逻辑：
  - 确保登录。
  - 计算当前年/季度，循环近2期，调用 bs.query_cash_flow_data 获取 CFOToOR/CFOToNP/CFOToGr 等比率指标。
  - 可选：若有 MBRevenue，可估算经营现金流 ≈ CFOToGr * MBRevenue（当前实现仅保留比率）。
- 返回值：{code: [records]}。

章节来源
- [adapters/baostock_adapter.py:388-446](file://adapters/baostock_adapter.py#L388-L446)

### 技术指标 fetch_technical
- 说明：Baostock 无直接技术指标接口，此方法返回空字典，技术指标由 Layer 2 从 K线派生计算。

章节来源
- [adapters/baostock_adapter.py:452-454](file://adapters/baostock_adapter.py#L452-L454)

### 不支持的接口
- fetch_fund_flow：资金流向，暂不支持，返回空字典。
- fetch_sector_ranking：板块排名，暂不支持，返回空字典。
- fetch_margin：融资融券，暂不支持，返回空字典。
- fetch_notice：公告，暂不支持，返回空字典。

章节来源
- [adapters/baostock_adapter.py:460-474](file://adapters/baostock_adapter.py#L460-L474)

### 工具方法：代码格式转换 _to_bs_code
- 支持输入格式：
  - 内部格式：sz000977/sh600519/bj833269
  - Tushare 风格：000977.SZ
  - 纯数字：根据首码推断交易所（6/5→sh，0/3→sz，8/4/2/9→bj）
- 输出格式：sz.000977/sh.600519/bj.xxxxxx（小写点号分隔）
- 无法识别时返回 None 并记录警告。

章节来源
- [adapters/baostock_adapter.py:480-531](file://adapters/baostock_adapter.py#L480-L531)

### 字段映射与统一输出
- field_mapping.yaml 中 baostock 映射：
  - price → ["close", "price", "last"]
  - change_pct → ["pctChg", "change_percent", "change_pct"]
  - turnover → ["turn", "turnover", "turnover_rate"]
  - avg_amount → ["amount", "AMOUNT"]
  - pe_lyr → ["peTTM", "pe_lyr", "PE"]
  - 技术指标字段（dif/dea/macd_hist/kdj_k/kdj_d/kdj_j/rsi_6/ma5/ma10/ma20/mfi/adx）均定义 raw_keys，供上层 FieldMapper 解析。
- field_mapping.py 加载映射配置，供 FieldMapper 使用。

章节来源
- [field_mapping.yaml:173-215](file://field_mapping.yaml#L173-L215)
- [field_mapping.py:12-33](file://field_mapping.py#L12-L33)

## 依赖关系分析
- 运行时依赖：baostock 库（可选导入，未安装时记录警告并禁用功能）。
- 模块内依赖：logging、typing、datetime、abc。
- 系统集成：
  - DataSourceManager 通过 type="python_lib" 动态导入 adapters.baostock_adapter 并注册 BaostockAdapter。
  - 字段映射由 field_mapping.yaml 驱动，FieldMapper 读取 FIELD_MAPPINGS 完成统一字段输出。

```mermaid
graph TB
DSM["DataSourceManager"] --> |动态导入| BA["BaostockAdapter"]
BA --> |可选导入| BS["baostock库"]
BA --> |使用| FMCFG["field_mapping.yaml"]
FMCFG --> FMPY["field_mapping.py"]
```

图表来源
- [data_source_manager.py:288-319](file://data_source_manager.py#L288-L319)
- [adapters/baostock_adapter.py:32-38](file://adapters/baostock_adapter.py#L32-L38)
- [field_mapping.py:12-33](file://field_mapping.py#L12-L33)

章节来源
- [data_source_manager.py:288-319](file://data_source_manager.py#L288-L319)
- [adapters/baostock_adapter.py:32-38](file://adapters/baostock_adapter.py#L32-L38)
- [field_mapping.py:12-33](file://field_mapping.py#L12-L33)

## 性能与可用性考虑
- 网络与限流：
  - baostock 为免费接口，建议合理控制批次大小与请求间隔，避免触发服务端限制。
  - 建议在应用层实现简单的请求节流（如时间窗内最大请求数）与重试退避。
- 数据量与窗口：
  - fetch_kline 使用“自然日×倍数+缓冲”的方式估算起始日期，减少因节假日导致的缺失。
  - 对于高频场景，可结合本地缓存（内存/磁盘）以减少重复请求。
- 类型转换开销：
  - _safe_float 对大量字符串进行转换，建议在批处理中尽量复用中间结果，避免重复转换。
- 资源释放：
  - 析构时自动登出，确保连接及时释放；长生命周期进程建议显式调用 _ensure_logout。

[本节为通用指导，不直接分析具体文件]

## 故障排查指南
- 登录失败：
  - 现象：日志出现“登录失败/登录异常”，fetch_* 返回空结果。
  - 排查：检查网络连接、baostock 服务状态；确认 HAS_BAOSTOCK 是否为 True。
- 查询失败：
  - 现象：日志出现“查询失败”，对应 code 的结果为空。
  - 排查：检查 code 是否可被 _to_bs_code 正确转换；确认日期范围是否合理。
- 字段缺失：
  - 现象：统一字段映射后某些字段为 None。
  - 排查：核对 field_mapping.yaml 中 baostock 的 raw_keys 是否与 fetch_* 返回的键一致。
- 单元测试验证：
  - 运行 tests/test_baostock_adapter.py 中的测试用例，验证代码转换、空接口返回、字段映射覆盖等。

章节来源
- [adapters/baostock_adapter.py:64-92](file://adapters/baostock_adapter.py#L64-L92)
- [adapters/baostock_adapter.py:97-141](file://adapters/baostock_adapter.py#L97-L141)
- [tests/test_baostock_adapter.py:1-123](file://tests/test_baostock_adapter.py#L1-L123)

## 结论
BaostockAdapter 提供了对 baostock 免费数据的稳定接入，涵盖 K线、行情、利润表与现金流量表等核心数据。通过懒登录、安全类型转换与灵活的字段映射，适配器能够与其他数据源保持一致的输出格式，便于上层 Pipeline 进行统一处理。对于技术指标、资金流向、板块排名、融资融券与公告等接口，当前实现返回空结果，上层可通过 DataSourceManager 的回退机制选择其他数据源或采用替代方案。

[本节为总结性内容，不直接分析具体文件]

## 附录：配置与使用示例

### 配置要点
- 在 data_sources.yaml 中声明 baostock 数据源（type="python_lib"，priority 可根据需要调整）。
- 在 field_mapping.yaml 中确认 baostock 的字段映射完整（price/change_pct/turnover/avg_amount/pe_lyr 等）。
- 如需自定义阈值或权重，可在 config.yaml 中覆盖默认常量（config.py 支持 YAML 覆盖）。

章节来源
- [data_sources.yaml:57-61](file://data_sources.yaml#L57-L61)
- [field_mapping.yaml:173-215](file://field_mapping.yaml#L173-L215)
- [config.py:337-544](file://config.py#L337-L544)

### 使用步骤（集成与调用）
- 初始化数据源管理器并注册 Python 库适配器：
  - 调用 get_data_source_manager().register_all_adapters()，会自动注册 baostock。
- 获取 baostock 适配器：
  - manager.get_adapter("baostock") 返回 BaostockAdapter 实例。
- 调用 fetch_* 方法：
  - fetch_kline(codes, limit)：获取 K线。
  - fetch_quote(codes)：获取行情报价。
  - fetch_finance_lrb(codes)：获取利润表。
  - fetch_finance_xjll(codes)：获取现金流量表。
- 字段映射：
  - 上层 FieldMapper 依据 field_mapping.yaml 将原始键映射为统一字段（如 price、change_pct、pe_lyr）。

章节来源
- [data_source_manager.py:256-319](file://data_source_manager.py#L256-L319)
- [adapters/baostock_adapter.py:146-213](file://adapters/baostock_adapter.py#L146-L213)
- [field_mapping.py:12-33](file://field_mapping.py#L12-L33)

### 认证与连接管理
- 无需 token：baostock 免费接口无需认证。
- 连接管理：
  - 懒登录：首次查询时自动登录。
  - 自动登出：对象销毁时自动登出。
  - 异常保护：登录失败或查询异常时记录警告并返回空结果。

章节来源
- [adapters/baostock_adapter.py:64-92](file://adapters/baostock_adapter.py#L64-L92)

### 请求频率控制与缓存策略（建议）
- 频率控制：
  - 在应用层实现请求节流（例如每秒最多 N 次请求）。
  - 对失败请求实施指数退避重试。
- 缓存策略：
  - 短期缓存：内存缓存最近一次查询结果，TTL 设置为分钟级。
  - 长期缓存：将 K线/财务数据落盘（SQLite/CSV），下次启动优先读取本地数据。
  - 增量更新：按日期窗口增量拉取，避免全量重复请求。

[本节为通用指导，不直接分析具体文件]

### 实际代码示例（参考路径）
- 适配器注册与获取：
  - [data_source_manager.py:256-319](file://data_source_manager.py#L256-L319)
- 字段映射与统一输出：
  - [field_mapping.py:12-33](file://field_mapping.py#L12-L33)
  - [field_mapping.yaml:173-215](file://field_mapping.yaml#L173-L215)
- 单元测试验证：
  - [tests/test_baostock_adapter.py:1-123](file://tests/test_baostock_adapter.py#L1-L123)