# 工具类API

<cite>
**本文引用的文件**
- [config.py](file://config.py)
- [report.py](file://report.py)
- [technical_indicators.py](file://technical_indicators.py)
- [data_transformer.py](file://data_transformer.py)
- [scoring.py](file://scoring.py)
- [veto.py](file://veto.py)
- [planner.py](file://planner.py)
- [models.py](file://models.py)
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
10. [附录：调用示例与参数说明](#附录调用示例与参数说明)

## 简介
本文件为 AST_V3 系统工具类的 API 参考文档，聚焦以下三类工具能力：
- 配置管理类：常量定义、YAML 动态覆盖与便捷查询方法
- 报告生成类：候选池与次日计划 Markdown 输出、中间池 JSON 快照导出
- 技术指标计算类：ADX/DI+/DI-、MFI、ATR%、板块回吐/涨停高换手等衍生指标的计算方法与参数

同时提供评分与否决流程中涉及的技术指标使用方式（MACD/KDJ/RSI/ATR）的公式与参数说明，并给出错误处理、日志记录与性能优化的最佳实践建议。

## 项目结构
AST_V3 采用“数据模型 + 配置驱动 + 指标计算 + 评分否决 + 计划生成 + 报告输出”的分层组织方式。关键文件职责如下：
- config.py：全局常量与 YAML 配置加载、辅助查询函数
- models.py：Stock、OperationPlan、PoolSnapshot 等核心数据结构
- technical_indicators.py：新增 v3.0 指标计算（ADX/MFI/M12b/M45/M46/ATR%）
- data_transformer.py：KDJ/RSI/MA/ATR 从 K 线计算的实现
- scoring.py：L3 九维评分（含 MACD/KDJ/RSI 评分逻辑与修正）
- veto.py：L4 否决规则（含 M45/M46 等新增否决）
- planner.py：操作计划生成（建仓/止损/止盈/仓位/持股天数）
- report.py：报告与快照导出（Markdown/JSON）

```mermaid
graph TB
subgraph "数据与配置"
CFG["config.py<br/>常量/YAML加载"]
MODELS["models.py<br/>Stock/Plan/Snapshot"]
end
subgraph "指标计算"
TI["technical_indicators.py<br/>ADX/MFI/M12b/M45/M46/ATR%"]
DT["data_transformer.py<br/>KDJ/RSI/MA/ATR"]
end
subgraph "策略与风控"
SC["scoring.py<br/>L3评分(含MACD/KDJ/RSI)"]
VT["veto.py<br/>L4否决(M45/M46等)"]
PL["planner.py<br/>操作计划(止损/止盈/仓位)"]
end
subgraph "输出"
RP["report.py<br/>候选池/次日计划/池快照"]
end
CFG --> SC
CFG --> VT
CFG --> PL
MODELS --> SC
MODELS --> VT
MODELS --> PL
MODELS --> RP
DT --> SC
DT --> VT
TI --> SC
TI --> VT
SC --> VT
VT --> PL
PL --> RP
```

图表来源
- [config.py:1-549](file://config.py#L1-L549)
- [models.py:1-329](file://models.py#L1-L329)
- [technical_indicators.py:1-289](file://technical_indicators.py#L1-L289)
- [data_transformer.py:180-324](file://data_transformer.py#L180-L324)
- [scoring.py:1-579](file://scoring.py#L1-L579)
- [veto.py:1-302](file://veto.py#L1-L302)
- [planner.py:1-359](file://planner.py#L1-L359)
- [report.py:1-187](file://report.py#L1-L187)

章节来源
- [config.py:1-549](file://config.py#L1-L549)
- [models.py:1-329](file://models.py#L1-L329)

## 核心组件
本节概述三大工具类的能力边界与对外接口要点。

- 配置管理（config.py）
  - 模块级常量：池容量、过滤阈值、评分权重与满分、否决参数、操作计划参数、缠论参数等
  - YAML 动态覆盖：load_yaml() 在模块导入时尝试加载 config.yaml，仅覆盖存在的键
  - 便捷查询：get_kdj_trigger/get_position_by_score/get_hold_days_by_score/get_tp_ratio_by_score/get_chan_bearish_position

- 报告生成（report.py）
  - generate_reports(snapshot, output_dir, date_str) → dict：生成候选池与次日计划 Markdown，以及各池快照 JSON
  - 内部保存 JSON 与 Markdown 文本，返回文件路径映射

- 技术指标（technical_indicators.py）
  - calc_adx(df, period=14) → (adx, di_plus, di_minus)
  - calc_mfi(df, period=14) → float|None
  - calc_m12b_chg60(chg_60d, high_profit_threshold, extreme_profit_threshold, score_base) → (penalty, label)
  - calc_m45_sector_retrace(sector_zaf, sector_daily_chg, retrace_ratio) → (is_risky, reason)
  - calc_m46_limit_high_turnover(change_pct, turnover, limit_up_pct, turnover_high) → (is_risky, reason)
  - calc_atr_pct(atr_14, price) → float|None
  - calc_m47_high_volatility(atr_pct_val, volatility_threshold) → (is_high_vol, reason)

- 数据转换（data_transformer.py）
  - calculate_kdj_from_klines(klines, period=9) → {kdj_k, kdj_d, kdj_j}
  - calculate_rsi_from_klines(klines, period=6) → {rsi_6}
  - calculate_ma_from_klines(klines, period) → float|None
  - calculate_atr_from_klines(klines, period=14) → float|None

章节来源
- [config.py:245-326](file://config.py#L245-L326)
- [config.py:337-544](file://config.py#L337-L544)
- [report.py:17-65](file://report.py#L17-L65)
- [technical_indicators.py:25-103](file://technical_indicators.py#L25-L103)
- [technical_indicators.py:106-148](file://technical_indicators.py#L106-L148)
- [technical_indicators.py:151-187](file://technical_indicators.py#L151-L187)
- [technical_indicators.py:190-217](file://technical_indicators.py#L190-L217)
- [technical_indicators.py:220-246](file://technical_indicators.py#L220-L246)
- [technical_indicators.py:249-264](file://technical_indicators.py#L249-L264)
- [technical_indicators.py:267-288](file://technical_indicators.py#L267-L288)
- [data_transformer.py:180-222](file://data_transformer.py#L180-L222)
- [data_transformer.py:225-267](file://data_transformer.py#L225-L267)
- [data_transformer.py:270-285](file://data_transformer.py#L270-L285)
- [data_transformer.py:288-323](file://data_transformer.py#L288-L323)

## 架构总览
下图展示工具类之间的交互关系与数据流向：配置驱动评分与否决；数据转换器与指标引擎为评分/否决提供输入；计划生成基于 L4 通过结果；报告将最终结果持久化。

```mermaid
sequenceDiagram
participant C as "调用方"
participant R as "report.generate_reports"
participant S as "scoring.score_pool_L3"
participant V as "veto.apply_L4_vetoes"
participant P as "planner.generate_plans"
participant D as "data_transformer"
participant T as "technical_indicators"
participant F as "文件系统"
C->>R : 传入 PoolSnapshot
R->>F : 写入 pools/*.json
R->>R : 生成 candidate_pool.md
R->>R : 生成 tomorrow_plan.md
Note over R,F : 返回文件路径映射
```

图表来源
- [report.py:17-65](file://report.py#L17-L65)
- [scoring.py:25-96](file://scoring.py#L25-L96)
- [veto.py:22-52](file://veto.py#L22-L52)
- [planner.py:19-49](file://planner.py#L19-L49)
- [data_transformer.py:180-324](file://data_transformer.py#L180-L324)
- [technical_indicators.py:25-103](file://technical_indicators.py#L25-L103)

## 详细组件分析

### 配置管理类（config.py）
- 常量分组
  - 池容量：POOL_A_MAX/POOL_A_MIN/POOL_B_MAX/POOL_C_MAX/L1_TARGET_MIN
  - 过滤阈值：VOLUME_MIN/MKT_CAP_MIN/MAIN_FLOW_MIN/MAIN_FLOW_FALLBACK/BREAKOUT_LOW/BREAKOUT_HIGH/LIMIT_UP_PCT 等
  - 评分参数：WEIGHT_*、MAX_SCORE_*、KDJ_TRIGGER_*、M50/M51/M22/ADX/CHG60/TURNOVER/SECTOR_RETRACE/MAINFLOW_OVERSIZE_LIMIT
  - 否决参数：M32_MAIN_FLOW/M34_FLOW_5D/M34_RSI/M21_BASE_THRESHOLD/M43_BAR_SHRINK
  - 操作计划：ATR_STOP_MULT/HARD_FLOOR/MA20_FLOOR_MULT/SUPPORT_BUFFER/RESISTANCE_BUFFER/STOP_LOSS_MIN_PCT/STOP_LOSS_MAX_PCT/TARGET_PRICE_MIN_PCT/TARGET_PRICE_MAX_PCT/M26_CASH_RESERVE/SECTOR_MAX_POSITION_PCT/SINGLE_STOCK_MAX_POSITION/OBSERVATION_POSITION_MULT/VOLATILITY_*
  - 缠论参数：CHAN_* 系列
- YAML 覆盖机制
  - load_yaml() 自动执行，按分组映射到同名或重命名后的模块变量
  - 支持 list→tuple、dict 合并更新等类型适配
- 便捷查询
  - get_kdj_trigger(market_status)
  - get_position_by_score(score)
  - get_hold_days_by_score(score)
  - get_tp_ratio_by_score(score)
  - get_chan_bearish_position(score)

```mermaid
flowchart TD
Start(["模块导入"]) --> CheckFile["检查 config.yaml 是否存在"]
CheckFile --> |不存在| UseDefault["使用硬编码默认值"]
CheckFile --> |存在| LoadYaml["读取并解析 YAML"]
LoadYaml --> MapGroups["按分组映射到模块变量"]
MapGroups --> TypeAdapt["类型适配(list/tuple/dict)"]
TypeAdapt --> Done(["完成覆盖"])
UseDefault --> Done
```

图表来源
- [config.py:337-544](file://config.py#L337-L544)

章节来源
- [config.py:12-241](file://config.py#L12-L241)
- [config.py:245-326](file://config.py#L245-L326)
- [config.py:337-544](file://config.py#L337-L544)

### 报告生成类（report.py）
- 主要入口
  - generate_reports(snapshot, output_dir="outputs", date_str="") → dict
    - 创建 daily/{date}/candidate_pool.md 与 tomorrow_plan.md
    - 创建 pools/{date}/pool_a/b/c/t3/vetoed.json
    - 返回 {"pool_a": path, ..., "candidate_pool": path, "tomorrow_plan": path}
- 输出格式
  - candidate_pool.md：T1 通过、T2 否决、T3 L2排除 表格
  - tomorrow_plan.md：逐只股票的操作计划摘要
  - pool_*.json：Stock 对象字段序列化（code/name/price/change_pct/is_st/sector/score_total/m39_level/chan_dynamic_mode 等）

```mermaid
sequenceDiagram
participant Caller as "调用方"
participant Gen as "generate_reports"
participant FS as "文件系统"
Caller->>Gen : snapshot, output_dir, date_str
Gen->>FS : 创建 directories
Gen->>FS : 写入 pool_a/b/c/t3/vetoed.json
Gen->>FS : 写入 candidate_pool.md
Gen->>FS : 写入 tomorrow_plan.md
Gen-->>Caller : {report_type : file_path}
```

图表来源
- [report.py:17-65](file://report.py#L17-L65)
- [report.py:68-100](file://report.py#L68-L100)
- [report.py:103-153](file://report.py#L103-L153)
- [report.py:156-186](file://report.py#L156-L186)

章节来源
- [report.py:17-65](file://report.py#L17-L65)
- [report.py:68-100](file://report.py#L68-L100)
- [report.py:103-153](file://report.py#L103-L153)
- [report.py:156-186](file://report.py#L156-L186)

### 技术指标计算类（technical_indicators.py）
- ADX/DI+/DI-（calc_adx）
  - 输入：DataFrame(high/low/close)，至少 period*2 行
  - 输出：(adx, di_plus, di_minus) 或 (None,None,None)
  - 复杂度：O(n)，n 为行数
- MFI（calc_mfi）
  - 输入：DataFrame(high/low/close/volume)，长度≥period+1
  - 输出：float 或 None
- M12b 获利盘惩罚（calc_m12b_chg60）
  - 输入：chg_60d（小数）、阈值、score_base
  - 输出：(penalty, label)
- M45 板块回吐（calc_m45_sector_retrace）
  - 输入：sector_zaf、sector_daily_chg、retrace_ratio
  - 输出：(is_risky, reason)
- M46 涨停高换手（calc_m46_limit_high_turnover）
  - 输入：change_pct、turnover、limit_up_pct、turnover_high
  - 输出：(is_risky, reason)
- ATR%（calc_atr_pct）
  - 输入：atr_14、price
  - 输出：float 或 None
- M47 高波动标签（calc_m47_high_volatility）
  - 输入：atr_pct_val、volatility_threshold
  - 输出：(is_high_vol, reason)

```mermaid
classDiagram
class TechnicalIndicators {
+calc_adx(df, period) Tuple[float,float,float]
+calc_mfi(df, period) Optional[float]
+calc_m12b_chg60(chg_60d, high_thr, extreme_thr, base) Tuple[float,str]
+calc_m45_sector_retrace(zaf, daily, ratio) Tuple[bool,str]
+calc_m46_limit_high_turnover(pct, turn, up, thr) Tuple[bool,str]
+calc_atr_pct(atr, price) Optional[float]
+calc_m47_high_volatility(atr_pct, thresh) Tuple[bool,str]
}
```

图表来源
- [technical_indicators.py:25-103](file://technical_indicators.py#L25-L103)
- [technical_indicators.py:106-148](file://technical_indicators.py#L106-L148)
- [technical_indicators.py:151-187](file://technical_indicators.py#L151-L187)
- [technical_indicators.py:190-217](file://technical_indicators.py#L190-L217)
- [technical_indicators.py:220-246](file://technical_indicators.py#L220-L246)
- [technical_indicators.py:249-264](file://technical_indicators.py#L249-L264)
- [technical_indicators.py:267-288](file://technical_indicators.py#L267-L288)

章节来源
- [technical_indicators.py:25-103](file://technical_indicators.py#L25-L103)
- [technical_indicators.py:106-148](file://technical_indicators.py#L106-L148)
- [technical_indicators.py:151-187](file://technical_indicators.py#L151-L187)
- [technical_indicators.py:190-217](file://technical_indicators.py#L190-L217)
- [technical_indicators.py:220-246](file://technical_indicators.py#L220-L246)
- [technical_indicators.py:249-264](file://technical_indicators.py#L249-L264)
- [technical_indicators.py:267-288](file://technical_indicators.py#L267-L288)

### 数据转换器（data_transformer.py）
- KDJ（calculate_kdj_from_klines）
  - 输入：klines[{high,low,close,...}]，周期默认9
  - 输出：{kdj_k, kdj_d, kdj_j}
- RSI（calculate_rsi_from_klines）
  - 输入：klines，周期默认6
  - 输出：{rsi_6}
- MA（calculate_ma_from_klines）
  - 输入：klines，周期
  - 输出：float|None
- ATR（calculate_atr_from_klines）
  - 输入：klines，周期默认14
  - 输出：float|None

```mermaid
flowchart TD
In["K线列表 klines"] --> KDJ["计算KDJ(K/D/J)"]
In --> RSI["计算RSI(6)"]
In --> MA["计算MA(n)"]
In --> ATR["计算ATR(14)"]
KDJ --> Out1["{kdj_k,kdj_d,kdj_j}"]
RSI --> Out2["{rsi_6}"]
MA --> Out3["float|None"]
ATR --> Out4["float|None"]
```

图表来源
- [data_transformer.py:180-222](file://data_transformer.py#L180-L222)
- [data_transformer.py:225-267](file://data_transformer.py#L225-L267)
- [data_transformer.py:270-285](file://data_transformer.py#L270-L285)
- [data_transformer.py:288-323](file://data_transformer.py#L288-L323)

章节来源
- [data_transformer.py:180-222](file://data_transformer.py#L180-L222)
- [data_transformer.py:225-267](file://data_transformer.py#L225-L267)
- [data_transformer.py:270-285](file://data_transformer.py#L270-L285)
- [data_transformer.py:288-323](file://data_transformer.py#L288-L323)

### 评分与否决中的技术指标使用（scoring.py / veto.py）
- MACD 评分（_score_macd）
  - 依据 DIF/DEA/macd_hist 位置与方向打分，并结合 ADX 增强
- KDJ 评分（_score_kdj）
  - 自适应触发线（强/中性/弱），结合资金流与涨停特例
- RSI 评分（_score_rsi）
  - 区间打分（50-65/65-75/其他）
- 否决规则（veto.py）
  - M45 板块回吐、M46 涨停高换手直接调用 technical_indicators 对应函数

```mermaid
sequenceDiagram
participant S as "scoring._score_macd/_score_kdj/_score_rsi"
participant C as "config.get_kdj_trigger"
participant V as "veto._check_m45/_check_m46"
participant T as "technical_indicators"
S->>C : 获取KDJ触发线
V->>T : calc_m45_sector_retrace(...)
V->>T : calc_m46_limit_high_turnover(...)
```

图表来源
- [scoring.py:125-171](file://scoring.py#L125-L171)
- [scoring.py:174-218](file://scoring.py#L174-L218)
- [scoring.py:221-237](file://scoring.py#L221-L237)
- [veto.py:251-274](file://veto.py#L251-L274)
- [veto.py:277-301](file://veto.py#L277-L301)
- [config.py:245-261](file://config.py#L245-L261)

章节来源
- [scoring.py:125-171](file://scoring.py#L125-L171)
- [scoring.py:174-218](file://scoring.py#L174-L218)
- [scoring.py:221-237](file://scoring.py#L221-L237)
- [veto.py:251-274](file://veto.py#L251-L274)
- [veto.py:277-301](file://veto.py#L277-L301)

## 依赖关系分析
- 模块耦合
  - config.py 被 scoring/veto/planner/report 广泛引用
  - models.py 作为统一数据载体贯穿评分、否决、计划与报告
  - technical_indicators.py 被 veto/scoring 间接使用（如 M45/M46/M12b）
  - data_transformer.py 为评分/否决提供 KDJ/RSI/ATR 等基础指标
- 外部依赖
  - pandas/numpy 用于 DataFrame/数组运算
  - yaml 可选依赖（仅在存在时加载）

```mermaid
graph LR
CFG["config.py"] --> SC["scoring.py"]
CFG --> VT["veto.py"]
CFG --> PL["planner.py"]
MODELS["models.py"] --> SC
MODELS --> VT
MODELS --> PL
MODELS --> RP["report.py"]
DT["data_transformer.py"] --> SC
DT --> VT
TI["technical_indicators.py"] --> VT
TI --> SC
```

图表来源
- [config.py:1-549](file://config.py#L1-L549)
- [models.py:1-329](file://models.py#L1-L329)
- [scoring.py:1-579](file://scoring.py#L1-L579)
- [veto.py:1-302](file://veto.py#L1-L302)
- [planner.py:1-359](file://planner.py#L1-L359)
- [report.py:1-187](file://report.py#L1-L187)
- [data_transformer.py:180-324](file://data_transformer.py#L180-L324)
- [technical_indicators.py:1-289](file://technical_indicators.py#L1-L289)

章节来源
- [config.py:1-549](file://config.py#L1-L549)
- [models.py:1-329](file://models.py#L1-L329)
- [scoring.py:1-579](file://scoring.py#L1-L579)
- [veto.py:1-302](file://veto.py#L1-L302)
- [planner.py:1-359](file://planner.py#L1-L359)
- [report.py:1-187](file://report.py#L1-L187)
- [data_transformer.py:180-324](file://data_transformer.py#L180-L324)
- [technical_indicators.py:1-289](file://technical_indicators.py#L1-L289)

## 性能考虑
- 向量化优先：technical_indicators.py 中 ADX 已使用 numpy 数组循环，建议在大数据集上进一步向量化（避免 Python 层 for 循环）
- 缓存复用：对频繁计算的指标（如 ADX/MFI）可引入 LRU 缓存，避免重复计算
- I/O 批处理：report.py 批量写入 JSON/MD，注意分块写入与异步落盘以提升吞吐
- 内存控制：大 DataFrame 计算后及时释放中间变量，减少峰值内存占用

## 故障排查指南
- 配置加载失败
  - 现象：YAML 缺失或解析异常，系统回退默认值
  - 定位：查看 config.py 的 load_yaml 异常捕获分支
- 指标计算空值
  - 现象：ADX/MFI/ATR% 返回 None
  - 定位：检查输入数据长度与列名是否满足要求
- 报告输出为空
  - 现象：candidate_pool.md 无内容
  - 定位：确认 PoolSnapshot.final/vetoed/pool_t3 是否为空

章节来源
- [config.py:528-529](file://config.py#L528-L529)
- [technical_indicators.py:36-37](file://technical_indicators.py#L36-L37)
- [technical_indicators.py:117-123](file://technical_indicators.py#L117-L123)
- [report.py:103-153](file://report.py#L103-L153)

## 结论
AST_V3 工具类以配置驱动为核心，配合模块化指标计算与评分否决流程，形成从数据到决策再到输出的完整链路。技术族（MACD/KDJ/RSI/ATR）在评分与风控中被系统化应用，并通过报告模块进行可视化与归档。建议在生产环境强化指标计算的向量化与缓存策略，完善日志与异常上报，提升稳定性与性能。

## 附录：调用示例与参数说明

- 配置管理
  - get_kdj_trigger("strong"/"neutral"/"weak") → int
    - 用途：根据大盘状态获取 KDJ 触发线
    - 返回值：整数阈值
  - get_position_by_score(score) → float
    - 用途：查表得到基础仓位比例
  - get_hold_days_by_score(score) → int
    - 用途：查表得到建议持股天数
  - get_tp_ratio_by_score(score) → tuple
    - 用途：查表得到三档止盈系数
  - get_chan_bearish_position(score) → float
    - 用途：bearish 模式仓位上限

- 报告生成
  - generate_reports(snapshot, output_dir="outputs", date_str="") → dict
    - 参数：snapshot(PoolSnapshot)、output_dir(str)、date_str(str)
    - 返回：{"pool_a": path, "pool_b": path, "pool_c": path, "pool_t3": path, "vetoed": path, "candidate_pool": path, "tomorrow_plan": path}
    - 输出文件：
      - candidate_pool.md：候选池报告
      - tomorrow_plan.md：次日操作计划
      - pool_{a,b,c,t3}.json：中间池快照
      - vetoed.json：否决记录

- 技术指标
  - calc_adx(df, period=14) → (adx, di_plus, di_minus)
    - 输入：df 需含 high/low/close，长度≥period*2
    - 返回：最新 ADX/+DI/-DI 或 (None,None,None)
  - calc_mfi(df, period=14) → float|None
    - 输入：df 需含 high/low/close/volume，长度≥period+1
  - calc_m12b_chg60(chg_60d, high_profit_threshold=0.80, extreme_profit_threshold=1.00, score_base=15.0) → (penalty, label)
    - chg_60d 为小数（如 0.50=50%）
  - calc_m45_sector_retrace(sector_zaf, sector_daily_chg, retrace_ratio=2.0) → (is_risky, reason)
  - calc_m46_limit_high_turnover(change_pct, turnover, limit_up_pct=9.5, turnover_high=0.10) → (is_risky, reason)
  - calc_atr_pct(atr_14, price) → float|None
  - calc_m47_high_volatility(atr_pct_val, volatility_threshold=5.0) → (is_high_vol, reason)

- 数据转换
  - calculate_kdj_from_klines(klines, period=9) → {kdj_k, kdj_d, kdj_j}
  - calculate_rsi_from_klines(klines, period=6) → {rsi_6}
  - calculate_ma_from_klines(klines, period) → float|None
  - calculate_atr_from_klines(klines, period=14) → float|None

章节来源
- [config.py:245-326](file://config.py#L245-L326)
- [report.py:17-65](file://report.py#L17-L65)
- [technical_indicators.py:25-103](file://technical_indicators.py#L25-L103)
- [technical_indicators.py:106-148](file://technical_indicators.py#L106-L148)
- [technical_indicators.py:151-187](file://technical_indicators.py#L151-L187)
- [technical_indicators.py:190-217](file://technical_indicators.py#L190-L217)
- [technical_indicators.py:220-246](file://technical_indicators.py#L220-L246)
- [technical_indicators.py:249-264](file://technical_indicators.py#L249-L264)
- [technical_indicators.py:267-288](file://technical_indicators.py#L267-L288)
- [data_transformer.py:180-222](file://data_transformer.py#L180-L222)
- [data_transformer.py:225-267](file://data_transformer.py#L225-L267)
- [data_transformer.py:270-285](file://data_transformer.py#L270-L285)
- [data_transformer.py:288-323](file://data_transformer.py#L288-L323)