本仓库为扁平脚本式 A 股量化选股系统，未使用任何 Python 包管理器或依赖声明文件。经检查根目录及子目录，不存在 requirements.txt、setup.py、pyproject.toml、Pipfile、poetry.lock、environment.yml、go.mod、package.json、vendor/ 等任何依赖清单或 vendoring 目录。所有模块均以顶层 .py 文件组织，通过相对导入和绝对导入引用同仓代码，不引入自定义包结构。

- 第三方依赖来源：适配器层依赖外部库（如 baostock、duckdb、pandas、numpy、yaml、logging 等），但这些依赖仅以裸 import 语句出现在源码中，无任何版本约束；运行环境需预先在系统中安装对应包，否则导入失败即崩溃。
- 配置驱动替代硬编码：config.py 在模块加载时尝试从同级 config.yaml 覆盖常量，若缺失则回退默认值，属于运行时配置而非依赖声明。
- 测试依赖：tests/ 下使用 pytest 编写用例，但同样未见 requirements-test.txt 或 pyproject.test 等独立声明。

结论：该仓库不具备可复现的依赖管理系统，开发者需在本地环境中自行保证第三方库已安装且版本兼容，无法通过单一命令重建运行环境。此模式适合个人研究脚本，不适合团队协作或 CI 自动化部署。