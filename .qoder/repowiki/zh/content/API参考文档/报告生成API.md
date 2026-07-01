# 报告生成API

<cite>
**本文引用的文件**   
- [report.py](file://report.py)
- [models.py](file://models.py)
- [pipeline.py](file://pipeline.py)
- [run.py](file://run.py)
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
10. [附录：输出格式与模板规范](#附录输出格式与模板规范)

## 简介
本文件为“报告生成模块”的权威API文档，聚焦于 generate_reports() 函数的调用方式、数据模型、输出结构与模板规范。内容覆盖：
- 候选池报告、次日操作计划、中间池快照的输出格式
- Markdown 与 JSON 的生成方法与模板结构
- PoolSnapshot 对象在报告中的作用与字段提取方法
- 日期字符串 date_str 的格式规范与文件命名规则
- 输出目录 output_dir 的组织结构与权限说明
- 自定义扩展方法（新增报告类型、修改现有模板）
- 自动化与定时任务集成建议
- 报告内容的分析与解读指南

## 项目结构
与报告生成直接相关的代码位于以下文件：
- report.py：报告生成器，包含 generate_reports() 及内部渲染/保存函数
- models.py：定义 Stock、OperationPlan、PoolSnapshot 等核心数据结构
- pipeline.py：流水线编排，最终调用 generate_reports() 完成报告输出
- run.py：命令行入口，提供 --output-dir 与 --date 参数，驱动 Pipeline 并触发报告生成

```mermaid
graph TB
A["run.py<br/>命令行入口"] --> B["pipeline.Pipeline.run()<br/>执行L1-L4+计划"]
B --> C["report.generate_reports()<br/>生成报告与快照"]
C --> D["outputs/daily/{date}/candidate_pool.md"]
C --> E["outputs/daily/{date}/tomorrow_plan.md"]
C --> F["outputs/pools/{date}/pool_*.json"]
```

图表来源
- [run.py:73-134](file://run.py#L73-L134)
- [pipeline.py:42-114](file://pipeline.py#L42-L114)
- [report.py:17-65](file://report.py#L17-L65)

章节来源
- [report.py:1-65](file://report.py#L1-L65)
- [models.py:276-294](file://models.py#L276-L294)
- [pipeline.py:1-114](file://pipeline.py#L1-L114)
- [run.py:35-70](file://run.py#L35-L70)

## 核心组件
- generate_reports(snapshot, output_dir="outputs", date_str="")
  - 作用：根据完整流程快照 snapshot 生成所有报告与中间快照文件
  - 输入：
    - snapshot：类型为 PoolSnapshot，包含各阶段股票集合与操作计划
    - output_dir：输出根目录，默认 "outputs"
    - date_str：日期字符串，如 "20260701"；为空时自动取当前日期
  - 输出：返回 {report_type: file_path} 字典，键包括 candidate_pool、tomorrow_plan、pool_a、pool_b、pool_c、pool_t3、vetoed

- _save_pool_json(stocks, directory, filename)
  - 作用：将 Stock 列表序列化为 JSON 数组并写入文件
  - 行为：对每个 Stock dataclass 提取指定字段，构建 dict 后统一写入

- _generate_candidate_md(snapshot, date_str)
  - 作用：生成候选池报告 Markdown，包含 T1/T2/T3 三个分区表格

- _generate_tomorrow_plan_md(plans, date_str)
  - 作用：生成次日操作计划 Markdown，逐条列出建仓/止损/止盈/仓位等信息

章节来源
- [report.py:17-65](file://report.py#L17-L65)
- [report.py:68-100](file://report.py#L68-L100)
- [report.py:103-153](file://report.py#L103-L153)
- [report.py:156-186](file://report.py#L156-L186)
- [models.py:276-294](file://models.py#L276-L294)

## 架构总览
报告生成的端到端流程如下：
- run.py 解析参数（--output-dir、--date），构造 Pipeline 实例并执行
- pipeline.Pipeline.run() 依次执行 L1/L2/L3/L4 筛选与评分、生成操作计划，并将结果填充到 self.snapshot
- 最后调用 report.generate_reports(self.snapshot, self.output_dir, date_str) 完成报告与快照输出

```mermaid
sequenceDiagram
participant CLI as "命令行(run.py)"
participant Pipe as "Pipeline.run()"
participant Rep as "report.generate_reports()"
participant FS as "文件系统"
CLI->>Pipe : 传入 stocks/market_status/klines/date_str/output_dir
Pipe->>Pipe : L1宽筛 → L2快筛 → L3评分 → L4否决 → 生成计划
Pipe->>Rep : 传递 snapshot + output_dir + date_str
Rep->>FS : 创建 outputs/pools/{date} 与 outputs/daily/{date}
Rep->>FS : 写入 pool_a/b/c/t3/vetoed.json
Rep->>FS : 写入 candidate_pool.md
Rep->>FS : 写入 tomorrow_plan.md
Rep-->>Pipe : 返回 {report_type : file_path}
Pipe-->>CLI : 返回 plans 列表
```

图表来源
- [run.py:73-134](file://run.py#L73-L134)
- [pipeline.py:42-114](file://pipeline.py#L42-L114)
- [report.py:17-65](file://report.py#L17-L65)

## 详细组件分析

### 接口：generate_reports()
- 功能要点
  - 若未提供 date_str，则使用当前日期格式化后的字符串
  - 创建两个子目录：pools/{date} 与 daily/{date}
  - 保存中间池快照：pool_a.json、pool_b.json、pool_c.json、pool_t3.json、vetoed.json
  - 生成候选池报告 candidate_pool.md
  - 生成次日操作计划 tomorrow_plan.md
  - 返回文件路径映射字典

- 关键参数与返回值
  - snapshot：PoolSnapshot 对象，包含 pool_a/pool_b/pool_c/pool_t3/vetoed/final/plans
  - output_dir：输出根目录
  - date_str：YYYYMMDD 格式的日期字符串
  - 返回：{ "pool_a": "...", "pool_b": "...", "pool_c": "...", "pool_t3": "...", "vetoed": "...", "candidate_pool": "...", "tomorrow_plan": "..." }

- 错误处理与边界条件
  - 当某阶段结果为空时，Markdown 会显示“无通过标的/无否决标的/无排除记录”等提示
  - 文件写入采用 UTF-8 编码，避免中文乱码

章节来源
- [report.py:17-65](file://report.py#L17-L65)
- [report.py:103-153](file://report.py#L103-L153)
- [report.py:156-186](file://report.py#L156-L186)

### 数据模型：PoolSnapshot 与相关对象
- PoolSnapshot
  - 字段：pool_a、pool_b、pool_t3、pool_c、vetoed、final、plans
  - 用途：承载流水线各阶段结果，供报告生成读取

- Stock（节选用于报告的关键字段）
  - code、name、price、change_pct、is_st、sector
  - score_total、m39_level、chan_dynamic_mode
  - l4_vetoed、l4_reason
  - 其他技术指标与财务字段由上游计算写入，报告中仅使用必要字段

- OperationPlan（次日计划关键字段）
  - code、name、score_total、chan_mode
  - entry_low、entry_high、stop_loss、stop_loss_pct
  - tp1、tp2、tp3、max_position、hold_days、position_detail

```mermaid
classDiagram
class PoolSnapshot {
+list pool_a
+list pool_b
+list pool_t3
+list pool_c
+list vetoed
+list final
+list plans
}
class Stock {
+string code
+string name
+float price
+float change_pct
+bool is_st
+string sector
+float score_total
+string m39_level
+string chan_dynamic_mode
+bool l4_vetoed
+string l4_reason
}
class OperationPlan {
+string code
+string name
+float score_total
+string chan_mode
+float entry_low
+float entry_high
+float stop_loss
+float stop_loss_pct
+float tp1
+float tp2
+float tp3
+float max_position
+int hold_days
+string position_detail
}
PoolSnapshot --> Stock : "包含多个"
PoolSnapshot --> OperationPlan : "plans"
```

图表来源
- [models.py:276-294](file://models.py#L276-L294)
- [models.py:17-157](file://models.py#L17-L157)
- [models.py:169-218](file://models.py#L169-L218)

章节来源
- [models.py:276-294](file://models.py#L276-L294)
- [models.py:17-157](file://models.py#L17-L157)
- [models.py:169-218](file://models.py#L169-L218)

### 输出目录与文件命名
- 目录组织
  - outputs/pools/{date_str}/：存放中间池快照 JSON
    - pool_a.json、pool_b.json、pool_c.json、pool_t3.json、vetoed.json
  - outputs/daily/{date_str}/：存放每日报告 Markdown
    - candidate_pool.md、tomorrow_plan.md

- 文件命名规则
  - 日期子目录名：YYYYMMDD（例如 20260701）
  - JSON 文件名固定为 pool_a.json、pool_b.json、pool_c.json、pool_t3.json、vetoed.json
  - Markdown 文件名固定为 candidate_pool.md、tomorrow_plan.md

- 权限设置
  - 目录创建：使用系统默认权限（os.makedirs 默认模式）
  - 文件写入：UTF-8 编码，无显式 chmod 调用
  - 如需限制权限，可在调用方或部署环境配置 umask 或使用平台级策略

章节来源
- [report.py:33-41](file://report.py#L33-L41)
- [report.py:44-65](file://report.py#L44-L65)

### 日期字符串 date_str 规范
- 格式：YYYYMMDD（纯数字，不含分隔符）
- 默认值：若为空字符串，则使用当前日期格式化得到
- 用途：作为输出目录的子目录名，以及 Markdown 标题中的日期标注

章节来源
- [report.py:33-34](file://report.py#L33-L34)
- [run.py:76](file://run.py#L76)

### Markdown 报告模板结构
- 候选池报告 candidate_pool.md
  - 标题：候选池报告 {date_str}
  - 分区：
    - ✅ T1: 最终通过（表格：序号、代码、名称、评分、M39等级、缠论动态模式、板块）
    - ❌ T2: 否决（表格：序号、代码、名称、评分、否决原因）
    - 📋 T3: L2排除记录（表格：序号、代码、名称、排除原因）
  - 尾部：生成时间戳

- 次日操作计划 tomorrow_plan.md
  - 标题：次日操作计划 {date_str}
  - 条目：按顺序编号，每条包含评分、缠论模式、建仓区间、止损、止盈（TP1/TP2/TP3）、仓位、持股天数、仓位明细
  - 尾部：生成时间戳

章节来源
- [report.py:103-153](file://report.py#L103-L153)
- [report.py:156-186](file://report.py#L156-L186)

### JSON 快照模板结构
- 通用结构：JSON 数组，每项为一个对象的键值对
- 对象字段（Stock）：code、name、price、change_pct、is_st、sector、score_8d、score_total、m39_level、m50_triggered、m51_triggered、l4_vetoed、l4_reason、chan_dynamic_mode
- 序列化细节：
  - 若元素为 Stock dataclass，则提取上述字段
  - 否则转为字符串
  - 使用 ensure_ascii=False 与缩进格式输出

章节来源
- [report.py:68-100](file://report.py#L68-L100)

### 报告生成流程图
```mermaid
flowchart TD
Start(["进入 generate_reports"]) --> CheckDate["校验 date_str<br/>为空则取今日 YYYYMMDD"]
CheckDate --> CreateDirs["创建 outputs/pools/{date} 与 outputs/daily/{date}"]
CreateDirs --> SavePools["保存 pool_a/b/c/t3/vetoed.json"]
SavePools --> GenCandidate["生成 candidate_pool.md"]
GenCandidate --> GenPlan["生成 tomorrow_plan.md"]
GenPlan --> ReturnMap["返回 {report_type: file_path}"]
```

图表来源
- [report.py:17-65](file://report.py#L17-L65)

## 依赖关系分析
- 模块耦合
  - report.py 依赖 models.py 的数据类（Stock、OperationPlan、PoolSnapshot）
  - pipeline.py 编排业务逻辑并在末尾调用 report.generate_reports()
  - run.py 提供命令行参数，驱动 pipeline.Pipeline.run()

```mermaid
graph LR
Models["models.py"] --> Report["report.py"]
Pipeline["pipeline.py"] --> Report
Run["run.py"] --> Pipeline
```

图表来源
- [report.py:10-14](file://report.py#L10-L14)
- [pipeline.py:15-20](file://pipeline.py#L15-L20)
- [run.py:25-26](file://run.py#L25-L26)

章节来源
- [report.py:10-14](file://report.py#L10-L14)
- [pipeline.py:15-20](file://pipeline.py#L15-L20)
- [run.py:25-26](file://run.py#L25-L26)

## 性能与扩展性
- I/O 特征
  - 每次运行写入若干 JSON 与两个 Markdown 文件，I/O 量较小
  - 使用 UTF-8 编码与缩进格式，可读性好但体积略增
- 可扩展点
  - 新增报告类型：在 generate_reports() 中增加新的 Markdown/JSON 生成步骤，并更新返回映射
  - 修改模板：调整 _generate_candidate_md() 与 _generate_tomorrow_plan_md() 的行拼接逻辑
  - 扩展 JSON 字段：在 _save_pool_json() 中追加需要导出的 Stock 字段
- 并发与批处理
  - 当前实现为串行写入，适合单进程调度
  - 若需并行化，可考虑多进程/多线程分别写不同文件，注意目录与文件锁

[本节为通用指导，不直接分析具体文件]

## 故障排查指南
- 常见问题
  - 输出目录不存在：确保调用方传入的 output_dir 存在或具备创建权限
  - 日期格式错误：date_str 必须为 YYYYMMDD，否则目录名可能不符合预期
  - 编码问题：已强制 UTF-8，若仍出现乱码，检查终端/编辑器编码设置
  - 空结果：当某阶段无通过标的时，对应 Markdown 段落会显示“无...”，属正常行为
- 定位方法
  - 查看 generate_reports() 返回的文件路径映射，确认文件是否成功写入
  - 检查日志输出（Pipeline 与 run.py 均打印关键节点信息）

章节来源
- [report.py:33-41](file://report.py#L33-L41)
- [report.py:103-153](file://report.py#L103-L153)
- [pipeline.py:110-113](file://pipeline.py#L110-L113)
- [run.py:296-307](file://run.py#L296-L307)

## 结论
generate_reports() 提供了标准化的报告与快照输出能力，结合 Pipeline 的完整选股流程，形成从数据到决策再到可视化的闭环。其设计简洁清晰，易于扩展与集成至自动化任务中。

[本节为总结性内容，不直接分析具体文件]

## 附录：输出格式与模板规范

### 候选池报告（candidate_pool.md）
- 结构
  - 标题行：候选池报告 {date_str}
  - T1 最终通过：表格列包含序号、代码、名称、评分、M39等级、缠论动态模式、板块
  - T2 否决：表格列包含序号、代码、名称、评分、否决原因
  - T3 L2排除记录：表格列包含序号、代码、名称、排除原因
  - 尾部：生成时间戳

章节来源
- [report.py:103-153](file://report.py#L103-L153)

### 次日操作计划（tomorrow_plan.md）
- 结构
  - 标题行：次日操作计划 {date_str}
  - 每条计划包含：评分、缠论模式、建仓区间、止损、止盈（TP1/TP2/TP3）、仓位、持股天数、仓位明细
  - 尾部：生成时间戳

章节来源
- [report.py:156-186](file://report.py#L156-L186)

### 中间池快照（JSON）
- 文件列表
  - pool_a.json、pool_b.json、pool_c.json、pool_t3.json、vetoed.json
- 结构
  - JSON 数组，每项为 Stock 对象的键值对
  - 字段范围：code、name、price、change_pct、is_st、sector、score_8d、score_total、m39_level、m50_triggered、m51_triggered、l4_vetoed、l4_reason、chan_dynamic_mode

章节来源
- [report.py:68-100](file://report.py#L68-L100)

### 日期与命名规范
- 日期格式：YYYYMMDD
- 目录：outputs/pools/{date}、outputs/daily/{date}
- 文件名：固定命名，见上文

章节来源
- [report.py:33-41](file://report.py#L33-L41)
- [report.py:44-65](file://report.py#L44-L65)

### 自定义扩展方法
- 新增报告类型
  - 在 generate_reports() 中增加新的生成步骤（Markdown/JSON/CSV 等）
  - 更新返回映射以包含新文件路径
- 修改现有模板
  - 调整 _generate_candidate_md() 与 _generate_tomorrow_plan_md() 的行拼接逻辑
- 扩展 JSON 字段
  - 在 _save_pool_json() 中追加需要导出的 Stock 字段
- 示例参考路径
  - 新增报告：参考 [report.py:44-65](file://report.py#L44-L65)
  - 修改候选池模板：参考 [report.py:103-153](file://report.py#L103-L153)
  - 修改次日计划模板：参考 [report.py:156-186](file://report.py#L156-L186)
  - 扩展 JSON 字段：参考 [report.py:68-100](file://report.py#L68-L100)

章节来源
- [report.py:44-65](file://report.py#L44-L65)
- [report.py:68-100](file://report.py#L68-L100)
- [report.py:103-153](file://report.py#L103-L153)
- [report.py:156-186](file://report.py#L156-L186)

### 自动化与定时任务集成
- 集成方式
  - 通过命令行入口 run.py 传入 --output-dir 与 --date，配合操作系统任务计划程序（Windows Task Scheduler）或 cron（Linux/macOS）定时执行
  - 也可在外部服务中直接导入 pipeline.Pipeline 与 report.generate_reports() 进行调用
- 参考路径
  - 命令行参数与默认值：参考 [run.py:35-70](file://run.py#L35-L70)、[run.py:73-134](file://run.py#L73-L134)
  - 流水线调用报告生成：参考 [pipeline.py:110-113](file://pipeline.py#L110-L113)

章节来源
- [run.py:35-70](file://run.py#L35-L70)
- [run.py:73-134](file://run.py#L73-L134)
- [pipeline.py:110-113](file://pipeline.py#L110-L113)

### 报告内容分析与解读指南
- 候选池报告
  - T1 通过：关注评分与 M39 等级，结合缠论动态模式与板块强度判断质量
  - T2 否决：重点阅读否决原因，识别风险因子（资金流出、技术形态恶化等）
  - T3 排除：了解 L2 快筛阶段的剔除逻辑，辅助优化筛选阈值
- 次日操作计划
  - 建仓区间与止损：评估风险收益比与波动率适配度
  - 止盈阶梯：理解分批退出策略与目标价设定依据
  - 仓位与持股天数：结合评分与缠论模式，把握风险暴露与持有周期
- 中间池快照
  - 对比 pool_a→pool_b→pool_c 的变化，观察筛选漏斗效果
  - 通过 vetoed.json 复盘否决案例，校准否决规则

[本节为概念性指导，不直接分析具体文件]