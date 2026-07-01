本仓库未建立统一的错误类型或异常体系。核心错误处理策略是“日志 + 空结果短路”：在流水线各阶段（L1/L2/L3/L4）遇到空池时，通过 `logger.warning` 记录原因并直接返回空列表，让上层继续执行后续阶段；仅在数据源优先级回退路径中捕获了唯一的 `ValueError`（当失败源不在已注册列表中时），其余分支均不抛异常。

具体表现：
- 自定义异常类：未发现任何 `class *Error` 定义，也未使用 `raise` 抛出业务异常。
- try/except：仅 `data_source_manager.py:get_fallback_source` 一处 `try/except ValueError`，用于安全查找失败源的下一个可用回退源。
- 日志：`pipeline.py`、`run.py` 使用 `logging.getLogger(__name__)` 配合 `logging.basicConfig(level=logging.INFO)` 输出 INFO/WARNING 级别日志，未见 `error/critical/exception` 调用。
- 断言：测试文件中使用大量 `assert` 校验配置常量，但业务代码未使用断言做运行时保护。
- panic/recover：Python 无此概念，且未见 `try/finally` 资源清理模式。
- 中间件式错误处理：不存在，流水线为顺序函数调用，无装饰器或中间件拦截异常。

设计后果：上游数据源异常会向上冒泡至 `run.py` 主流程，由 Python 解释器默认终止程序；业务层无法区分“空池”和“真实异常”，两者都以空列表或日志形式体现。若需增强健壮性，建议引入分层异常类型（如 `DataSourceError`、`FilterError`、`ScoringError`）并在 Pipeline 顶层集中捕获、分类记录与降级。