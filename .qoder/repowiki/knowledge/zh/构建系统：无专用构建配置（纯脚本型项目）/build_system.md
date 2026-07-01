经全面检索，该仓库未包含任何构建系统相关文件。仓库根目录及子目录中不存在以下任一文件：Makefile、Dockerfile、build.sh、setup.py、requirements.txt、pyproject.toml、tox.ini、pytest.ini、.github/ 等 CI/CD 或打包配置文件。

该项目是一个纯 Python 脚本集合（pipeline.py、filters.py、scoring.py、planner.py 等），通过 `python run.py` 直接运行，测试通过 `pytest` 在 tests/ 目录下执行，但缺少 pytest 配置文件和依赖清单。整个工程没有定义统一的构建、打包、发布或容器化流程，属于典型的本地开发脚本形态，不具备可复现的构建流水线。