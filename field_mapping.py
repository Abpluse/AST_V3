"""
字段映射配置加载器 (field_mapping.py)
======================================
从 field_mapping.yaml 加载 FIELD_MAPPINGS 和 CONVERTERS。
供 FieldMapper 使用，不在代码中硬编码映射关系。
"""

import os
import yaml


def _load_field_mapping() -> tuple:
    """
    从 YAML 文件加载字段映射配置

    Returns:
        (FIELD_MAPPINGS, CONVERTERS)
    """
    yaml_path = os.path.join(os.path.dirname(__file__), "field_mapping.yaml")

    if not os.path.exists(yaml_path):
        return {}, {}

    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    mappings = data.get("field_mappings", {})
    converters = data.get("converters", {})
    return mappings, converters


# 加载映射配置（模块级全局常量）
FIELD_MAPPINGS, CONVERTERS = _load_field_mapping()
