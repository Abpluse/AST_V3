## 系统概述
本仓库采用 Python 标准库 `logging` 模块实现全仓统一日志，未引入第三方日志框架（如 loguru、structlog）。所有模块通过 `logging.getLogger(__name__)` 获取命名 logger，由入口脚本集中配置输出格式与级别。

## 核心架构
- **配置入口**：`run.py` 在进程启动时调用 `logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")`，为整个应用设置全局 Handler 与格式化器。
- **命名 Logger 树**：各模块按包层级声明 `logger = logging.getLogger(__name__)`，形成以模块路径为名称的 logger 层次结构（如 `adapters.tdx2db_adapter`、`pipeline`），便于后续按模块过滤。
- **无自定义 Handler/Formatter**：当前仅使用默认 StreamHandler 输出到 stdout/stderr，未配置 FileHandler、RotatingFileHandler 或结构化 JSON 输出。

## 关键文件与分布
| 文件 | 作用 |
|---|---|
| `run.py` | 入口，`basicConfig` 设定全局 INFO 级别与时间戳+级别+消息格式 |
| `pipeline.py` | 流水线主流程，记录每阶段池大小变化、空池告警 |
| `adapters/*.py` | baostock / tdx2db / zzshare 适配器，记录连接、查询、外部命令执行结果 |
| `data_source_manager.py` | 数据源管理器，记录优先级、加载状态 |

## 日志级别约定
- `INFO`：正常业务里程碑（流水线启动、各层通过数量、报告生成完成、DuckDB 连接成功等）
- `WARNING`：可恢复异常或降级路径（L1/L2/L3/L4 某层结果为空导致流水线提前终止、DuckDB 查询失败、依赖缺失提示）
- `ERROR`：不可恢复错误（tdx2db init/cron 子进程失败、数据库连接异常、配置文件缺失等）
- `DEBUG`：当前代码中未见显式 DEBUG 级别调用

## 开发者规范
1. **新增模块必须**：`import logging` + `logger = logging.getLogger(__name__)`，禁止直接使用 `print` 替代日志。
2. **级别选择**：业务进展用 `info`，可预期异常用 `warning`，硬错误用 `error`；避免滥用 `debug`。
3. **消息可读性**：日志应包含关键上下文（如股票数量、表名、SQL 片段、返回码），便于定位问题。
4. **未来扩展点**：如需持久化日志，可在 `run.py` 的 `basicConfig` 中添加 `filename=` 或使用 `logging.FileHandler`；如需结构化输出，可替换 Formatter 为 JSON 格式。