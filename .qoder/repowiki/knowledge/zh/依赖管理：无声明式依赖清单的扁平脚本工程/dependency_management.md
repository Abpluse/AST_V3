本仓库未采用任何 Python 第三方依赖管理系统。经检查，根目录不存在 `requirements.txt`、`setup.py`、`pyproject.toml`、`Pipfile`、`poetry.lock`、`environment.yml` 等任何依赖声明文件，也不存在 `vendor/` 或 `lib/` 等 vendoring 目录。

代码仅使用标准库（`os`、`json`、`logging`、`typing`、`dataclasses`、`abc`）与 PyYAML（`yaml`），未见 pandas、numpy、tushare、akshare、baostock、requests 等常见量化/网络库的导入。数据源获取逻辑通过 `data_sources.yaml` + `data_source_manager.py` 以插件化方式组织，但具体实现仍为纯 Python 脚本，未引入外部包。

因此该仓库当前处于“零依赖”状态，所有功能由内置模块与 YAML 配置驱动，无需包管理器进行版本锁定或升级。若未来引入第三方库，建议补充 `requirements.txt` 或 `pyproject.toml` 并配合 lockfile 策略。