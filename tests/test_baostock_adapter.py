import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from field_mapper import FieldMapper
from field_mapping import FIELD_MAPPINGS


def test_to_bs_code_sz():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter._to_bs_code("sz000977") == "sz.000977"


def test_to_bs_code_sh():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter._to_bs_code("sh600519") == "sh.600519"


def test_to_bs_code_bj():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter._to_bs_code("bj833269") == "bj.833269"


def test_to_bs_code_gem():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter._to_bs_code("sz300750") == "sz.300750"


def test_to_bs_code_tushare():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter._to_bs_code("000977.SZ") == "sz.000977"


def test_to_bs_code_none():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter._to_bs_code("") is None
    assert adapter._to_bs_code(None) is None


def test_to_bs_code_pure_number():
    """\u7eaf\u6570\u5b57\u4ee3\u7801\u81ea\u52a8\u6839\u636e\u524d\u7f00\u5224\u65ad\u4ea4\u6613\u6240"""
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter._to_bs_code("600519") == "sh.600519"
    assert adapter._to_bs_code("000001") == "sz.000001"
    assert adapter._to_bs_code("300750") == "sz.300750"


def test_to_bs_code_uppercase():
    """\u5927\u5199\u524d\u7f00\u4e5f\u652f\u6301\u8f6c\u6362"""
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter._to_bs_code("SZ000977") == "sz.000977"
    assert adapter._to_bs_code("SH600519") == "sh.600519"
    assert adapter._to_bs_code("BJ833269") == "bj.833269"


def test_to_bs_code_already_bs_format():
    """\u5df2\u7ecf\u662f baostock \u683c\u5f0f\u76f4\u63a5\u8fd4\u56de"""
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter._to_bs_code("sz.000977") == "sz.000977"
    assert adapter._to_bs_code("sh.600519") == "sh.600519"
    assert adapter._to_bs_code("bj.833269") == "bj.833269"


def test_to_bs_code_short():
    """\u8fc7\u77ed\u4ee3\u7801\u8fd4\u56de None"""
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter._to_bs_code("s") is None
    assert adapter._to_bs_code("sz") is None


def test_fetch_sector_ranking_empty():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter.fetch_sector_ranking() == {}


def test_fetch_fund_flow_empty():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter.fetch_fund_flow(["sz000977"]) == {}


def test_fetch_margin_empty():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter.fetch_margin(["sz000977"]) == {}


def test_fetch_notice_empty():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter.fetch_notice(["sz000977"]) == {}


def test_fetch_technical_empty():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter.fetch_technical(["sz000977"]) == {}


def test_baostock_in_field_mappings():
    assert "baostock" in FIELD_MAPPINGS


def test_baostock_mapping_coverage():
    bs = FIELD_MAPPINGS.get("baostock", {})
    for f in ["price", "change_pct", "pe_lyr", "turnover", "avg_amount", "is_st",
              "dif", "dea", "macd_hist", "kdj_k", "kdj_d", "kdj_j",
              "rsi_6", "ma5", "ma10", "ma20", "mfi", "adx",
              "name", "sector"]:
        assert f in bs, f"\u7f3a\u5c11 baostock \u5b57\u6bb5\u6620\u5c04: {f}"


def test_baostock_mapping_raw_keys():
    cfg = FIELD_MAPPINGS.get("baostock", {}).get("pe_lyr", {})
    assert "peTTM" in cfg.get("raw_keys", [])


def test_baostock_in_default_sources():
    from data_source_manager import DEFAULT_DATA_SOURCES
    assert "baostock" in DEFAULT_DATA_SOURCES


def test_field_mapper_baostock_price():
    assert FieldMapper().map_field("baostock", "price", {"close": 25.50}) == 25.50


def test_field_mapper_baostock_pct_chg():
    assert FieldMapper().map_field("baostock", "change_pct", {"pctChg": 3.5}) == 3.5


def test_field_mapper_baostock_pe():
    assert FieldMapper().map_field("baostock", "pe_lyr", {"peTTM": 20.5}) == 20.5


def test_field_mapper_baostock_is_st():
    assert FieldMapper().map_field("baostock", "is_st", {"isST": True}) is True


def test_field_mapper_baostock_name():
    assert FieldMapper().map_field("baostock", "name", {"code_name": "\u5e73\u5b89\u94f6\u884c"}) == "\u5e73\u5b89\u94f6\u884c"


def test_field_mapper_baostock_sector():
    assert FieldMapper().map_field("baostock", "sector", {"industry": "\u94f6\u884c"}) == "\u94f6\u884c"


def test_field_mapper_baostock_name_fallback():
    assert FieldMapper().map_field("baostock", "name", {"name": "\u6d66\u53d1\u94f6\u884c"}) == "\u6d66\u53d1\u94f6\u884c"


def test_source_name():
    from adapters.baostock_adapter import BaostockAdapter
    adapter = BaostockAdapter()
    assert adapter.source_name == "baostock"
