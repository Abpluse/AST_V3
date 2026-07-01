## 1. 使用的系统与框架
- 仅使用 Python 标准库 logging，未引入第三方日志框架（如 loguru、structlog、log4j 等）。
- 采用最基础的 basicConfig() 在入口模块中集中配置，所有业务模块通过 logging.getLogger(__name__) 获取 logger 实例。

## 2. 关键文件与位置
- run.py：程序主入口，顶层调用 logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")，并定义本模块 logger。
- pipeline.py：流水线核心编排器，同样在 main() 中再次调用 basicConfig（与 run.py 重复），并在 Pipeline 类方法中大量使用 logger.info / logger.warning 记录各阶段吞吐量和终止原因。
- 其他模块（filters.py、scoring.py、veto.py、planner.py、report.py、data_transformer.py 等）未发现 logger 使用，处于无日志状态。

## 3. 架构与约定
- 日志级别策略：统一使用 INFO 和 WARNING 两级；错误场景用 warning 表达（如某层筛选结果为空导致流水线提前终止），未见 ERROR/CRITICAL 的使用。
- 输出格式：%(asctime)s [%(levelname)s] %(message)s，时间戳 + 级别 + 消息，无结构化字段（无 module/function/lineno 等）。
- Sink 目标：默认输出到 stderr（控制台），未配置任何 FileHandler/StreamHandler，也未将日志写入文件或外部系统。
- 双入口重复配置：run.py 和 pipeline.py 各自调用一次 basicConfig，存在潜在覆盖风险，但两者参数一致，实际行为相同。
- 混合输出：除 logging 外，入口函数还大量使用 print() 打印人类可读的摘要表格，与结构化日志并存。

## 4. 开发者应遵循的规则
- 新增模块如需日志：在文件顶部 import logging; logger = logging.getLogger(__name__)，然后使用 logger.info/warning/error 记录关键路径信息。
- 不要重复 basicConfig：避免在子模块中再次调用 logging.basicConfig，统一由入口模块配置一次即可。
- 优先使用 INFO/WARNING：当前仓库只定义了这两个级别，新增日志建议沿用此约定；严重异常可考虑抛异常而非仅打日志。
- 结构化字段暂不要求：当前格式不支持 JSON 或结构化字段，若未来需要，应在入口处改用自定义 Formatter 或迁移至 structlog/loguru。