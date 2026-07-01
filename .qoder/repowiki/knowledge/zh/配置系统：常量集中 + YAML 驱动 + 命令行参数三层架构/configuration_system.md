## 1. 系统概览

本仓库采用**三层配置体系**，将"策略硬编码阈值""数据源/字段映射等外部化配置""运行时开关"解耦到三个独立来源，通过 `config.py`、YAML 文件与 `argparse` 组合使用。

- **Layer A — Python 常量（策略参数）**：`config.py` 集中定义所有评分权重、否决阈值、仓位查表、缠论参数等，被 `filters.py`、`scoring.py`、`veto.py`、`planner.py` 直接 `import config` 读取。
- **Layer B — YAML 外部化配置（数据源 & 字段映射）**：`data_sources.yaml` 声明可插拔数据源及其优先级/命令模板；`field_mapping.yaml` 声明各数据源原始键名 → Stock 统一属性名的映射及单位转换器，由 `field_mapping.py` 在模块加载时 `yaml.safe_load` 读入。
- **Layer C — 命令行参数（运行期开关）**：`run.py` 通过 `argparse` 暴露 `--market-status`、`--fetch-only`、`--output-dir`、`--date` 等参数，覆盖默认行为。

当前仓库**未实现环境变量 / `.env` / TOML / 配置文件热重载**，也没有统一的 `Config` 类或 `pydantic-settings` 之类的框架。

## 2. 关键文件与职责

| 文件 | 角色 |
|---|---|
| `config.py` | 全局策略常量与查表函数（KDJ 触发线、9维权重、止盈止损系数、缠论参数等） |
| `data_sources.yaml` | 数据源声明（westock/westock_tool/tdx/neodata），含 type/priority/command_template/subcommands |
| `field_mapping.yaml` | 字段映射规则（raw_keys + converter）与单位转换定义 |
| `field_mapping.py` | 模块级加载器，导出 `FIELD_MAPPINGS`、`CONVERTERS` 两个全局常量 |
| `data_source_manager.py` | 数据源管理器（单例），按 priority 排序并支持回退；内置 `DEFAULT_DATA_SOURCES` 作为开发态默认值 |
| `run.py` | CLI 入口，解析 `--market-status` 等参数并驱动 Pipeline |

## 3. 架构与设计约定

### 3.1 常量组织规范
- 所有数值型策略参数以**大写常量**形式集中在 `config.py`，并按业务域分节注释（池容量、过滤阈值、评分参数、否决参数、操作计划、缠论参数）。
- 对"按评分查表"的场景，提供配套辅助函数（如 `get_position_by_score`、`get_tp_ratio_by_score`、`get_kdj_trigger`），调用方只传 score/market_status，不关心查表细节。
- 新增参数必须遵循已有命名风格（如 `WEIGHT_*`、`MAX_SCORE_*`、`Mxx_*`），并在对应章节添加注释标注来源（A/B/A+B）。

### 3.2 YAML 外部化配置
- `data_sources.yaml` 是**唯一的数据源注册表**，新增数据源只需追加条目，无需改动 `data_source_manager.py`。
- `field_mapping.yaml` 以"每个数据源一个子字典"的方式描述 raw_key → Stock 属性的映射，并通过 `converters` 段声明可复用的单位转换（如 `yi_to_yuan`）。
- `field_mapping.py` 在模块导入时执行一次 `yaml.safe_load`，结果缓存为模块级常量，避免重复 IO。

### 3.3 数据源优先级与回退
- `DataSourceManager` 内部维护 `_priority_sources` 列表，按配置中 `priority` 升序排列（数字越小优先级越高）。
- 当主数据源失败时，`get_fallback_source()` 自动返回下一个可用源，形成简单的主从回退链。
- 开发态通过 `DEFAULT_DATA_SOURCES` 字典提供内联默认值，生产态建议从 `data_sources.yaml` 注入。

### 3.4 命令行参数
- `run.py` 仅暴露少量运行期开关（市场状态、输出目录、日期、仅拉取模式），不涉及策略参数覆盖。
- 若需动态调整阈值，应优先修改 `config.py` 常量或 YAML 文件，而非扩展 CLI。

## 4. 开发者应遵守的规则

1. **新增策略阈值** → 写入 `config.py` 对应章节，并提供辅助函数；禁止在业务逻辑文件中散落魔法数字。
2. **新增数据源** → 在 `data_sources.yaml` 中添加条目，必要时在 `data_source_manager.py` 的 `DEFAULT_DATA_SOURCES` 同步开发默认值。
3. **新增字段映射** → 在 `field_mapping.yaml` 的对应数据源下追加 raw_key 映射；如需新单位转换，在 `converters` 段声明后在映射中引用。
4. **不要引入环境变量** → 当前仓库未使用 `os.environ`/`.env`，新增配置项请沿用上述三种方式之一。
5. **测试覆盖** → 所有新增常量/映射应在 `tests/test_config.py` 或对应测试文件中断言其默认值与边界行为。

## 5. 已知局限

- 无统一配置加载入口，`config.py` 与 YAML 文件各自独立加载，缺少合并/校验层。
- 无运行时热重载能力，修改 YAML 或 `config.py` 需重启进程。
- 无敏感信息（API Key、密码）管理方案，YAML 中的连接参数应以占位符形式存在并由部署侧注入。