## 1. 系统概览
AST_V3 采用「YAML 配置文件 + Python 模块常量」双层配置模型：所有策略阈值、权重、仓位表等以 `config.yaml` 为唯一可编辑入口，`config.py` 提供带注释的默认值；当 YAML 缺失或解析失败时自动回退到代码常量。数据源注册与字段映射分别由 `data_sources.yaml` 和 `field_mapping.yaml` 独立管理，形成「策略参数 / 数据源声明 / 字段映射」三块解耦的配置域。

## 2. 核心文件与职责
- `config.py`：全局常量定义 + YAML 覆盖加载器（`load_yaml()`），模块导入时自动执行，将 YAML 中的键按 `name_map` 映射到同名/别名模块变量。
- `config.yaml`：策略全量运行时配置，按 `pool/filter/scoring/veto/plan/chan` 六大分区组织，与 `config.py` 中常量一一对应。
- `data_sources.yaml`：可插拔数据源声明（westock/tdx/neodata/zzshare/baostock/tdx2db），含 type/priority/command_template 等元信息。
- `data_source_manager.py`：`DataSourceManager` 单例，按 priority 排序并动态注册适配器（duckdb/python_lib 分支），提供 `get_fallback_source` 回退能力。
- `field_mapping.yaml`：多数据源原始键名 → Stock 统一属性的映射表，支持 `raw_keys` 列表与 `converter` 转换函数。
- `field_mapping.py`：轻量加载器，暴露 `FIELD_MAPPINGS`、`CONVERTERS` 两个模块级常量供上层使用。

## 3. 架构与约定
- **分层加载**：`config.py` 通过 `_set_flat(mod, cfg, name_map)` 把 YAML 扁平键写入模块命名空间，支持标量、list→tuple、dict.update 三种覆盖语义，异常被吞掉后静默回退。
- **数据源优先级**：`data_sources.yaml` 中 `priority` 越小越优先；`DataSourceManager._sort_by_priority` 在构造期排序，`get_fallback_source` 按顺序查找下一个已注册源。
- **动态适配器注册**：`register_all_adapters` 根据 `type` 字段选择注册路径，`python_lib` 类型通过 `importlib` 按 `{source}_adapter` 约定动态导入类名，新增数据源只需加 YAML 条目 + 对应适配器文件。
- **字段映射解耦**：`field_mapping.yaml` 以数据源为维度维护 `raw_keys` 候选列表与可选 `converter`（如 `yi_to_yuan` ×1e8），`FieldMapper` 消费该映射而不关心来源差异。
- **无环境变量/Secrets 注入**：当前仓库未引入 `.env`、`os.environ` 读取或第三方配置库（pydantic-settings 等），所有外部化均通过同目录 YAML 文件完成。

## 4. 开发者规则
1. **修改策略参数只改 `config.yaml`**：不要直接改 `config.py` 常量；若需新增参数，先在 `config.py` 添加默认值与 `load_yaml` 映射，再在 YAML 中补充。
2. **新增数据源三步走**：
   - 在 `data_sources.yaml` 增加条目（type/priority 必填）；
   - 实现 `adapters/<name>_adapter.py` 并导出 `<Name>Adapter`；
   - 在 `data_source_manager.register_all_adapters` 的 `python_lib` 分支中添加映射（或遵循 `{source}_adapter` 命名约定）。 
3. **新增字段映射**：在 `field_mapping.yaml` 对应数据源段追加 `stock_attr: { raw_keys: [...], converter: ... }`，保持 `raw_keys` 为候选列表以便容错。
4. **避免硬编码路径**：`data_sources.yaml` 中 `tdx2db.db_path`、`dayfiledir` 等环境相关路径应通过部署脚本或启动参数注入，不要在代码里写死绝对路径。
5. **配置校验**：当前 `load_yaml` 对类型不做断言，建议在测试用例中覆盖非法 YAML 场景，确保回退行为稳定。