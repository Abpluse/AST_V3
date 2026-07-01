# -*- coding: utf-8 -*-
"""Write field_mapping.yaml"""
content = """\
# 字段映射配置 - 数据源键名 → Stock统一属性名
# 映射规则以配置驱动，不在代码中硬编码。
field_mappings:
  westock:
    price:
      raw_keys: ["price", "last"]
    change_pct:
      raw_keys: ["change_percent", "change_pct"]
    circ_market_cap:
      raw_keys: ["circulating_market_cap", "circ_market_cap"]
      converter: "yi_to_yuan"
    avg_amount:
      raw_keys: ["amount"]
      converter: "yi_to_yuan"
    dif:
      raw_keys: ["macd.DIF"]
    dea:
      raw_keys: ["macd.DEA"]
    macd_hist:
      raw_keys: ["macd.BAR"]
    kdj_k:
      raw_keys: ["kdj.KDJ_K"]
    kdj_d:
      raw_keys: ["kdj.KDJ_D"]
    kdj_j:
      raw_keys: ["kdj.KDJ_J"]
    rsi_6:
      raw_keys: ["rsi.RSI_6"]
    ma5:
      raw_keys: ["ma.MA_5"]
    ma10:
      raw_keys: ["ma.MA_10"]
    ma20:
      raw_keys: ["ma.MA_20"]
    main_net_flow:
      raw_keys: ["MainNetFlow"]
    jumbo_net_flow:
      raw_keys: ["JumboNetFlow"]
    main_flow_5d:
      raw_keys: ["MainNetFlow5D"]
    margin_day_chg:
      raw_keys: ["FinanceValueDOD"]
    pe_lyr:
      raw_keys: ["pe_lyr"]
  tdx:
    price:
      raw_keys: ["last"]
    dif:
      raw_keys: ["CAST_DIF"]
    main_net_flow:
      raw_keys: ["CAZAF"]
  neodata: {}
converters:
  yi_to_yuan:
    operation: "multiply"
    factor: 100000000
  pct_to_decimal:
    operation: "divide"
    factor: 100
"""
with open("E:/AST_V3/field_mapping.yaml", "w", encoding="utf-8") as f:
    f.write(content)
print("Written successfully")
