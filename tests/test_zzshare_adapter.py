import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from field_mapper import FieldMapper
from field_mapping import FIELD_MAPPINGS


def test_to_ts_code_sz():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter._to_ts_code("sz000977") == "000977.SZ"


def test_to_ts_code_sh():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter._to_ts_code("sh600519") == "600519.SH"


def test_to_ts_code_gem():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter._to_ts_code("sz300750") == "300750.SZ"


def test_to_ts_code_tushare():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter._to_ts_code("000977.SZ") == "000977.SZ"


def test_to_ts_code_none():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter._to_ts_code("") is None
    assert adapter._to_ts_code(None) is None


def test_to_ts_code_bj():
    """\u5317\u4ea4\u6240\u4ee3\u7801\u8f6c\u6362"""
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter._to_ts_code("bj833269") == "833269.BJ"


def test_to_ts_code_uppercase():
    """\u5927\u5199\u524d\u7f00\u4e5f\u652f\u6301"""
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter._to_ts_code("SZ000977") == "000977.SZ"
    assert adapter._to_ts_code("SH600519") == "600519.SH"
    assert adapter._to_ts_code("BJ833269") == "833269.BJ"


def test_to_ts_code_short():
    """\u8fc7\u77ed\u4ee3\u7801\u8fd4\u56de None"""
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter._to_ts_code("s") is None
    assert adapter._to_ts_code("sz") is None


def test_fetch_margin_empty():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter.fetch_margin(["sz000977"]) == {}


def test_fetch_finance_lrb_empty():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter.fetch_finance_lrb(["sz000977"]) == {}


def test_fetch_finance_xjll_empty():
    """\u73b0\u91d1\u6d41\u91cf\u8868 - zzshare \u4e0d\u652f\u6301"""
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter.fetch_finance_xjll(["sz000977"]) == {}


def test_fetch_notice_empty():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter.fetch_notice(["sz000977"]) == {}


def test_fetch_technical_empty():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter.fetch_technical(["sz000977"]) == {}


def test_zzshare_in_field_mappings():
    assert "zzshare" in FIELD_MAPPINGS


def test_zzshare_mapping_coverage():
    zz = FIELD_MAPPINGS.get("zzshare", {})
    for f in ["price","change_pct","dif","dea","macd_hist","kdj_k","kdj_d","kdj_j",
              "rsi_6","ma5","ma10","ma20","mfi","adx","avg_amount",
              "name","sector"]:
        assert f in zz, f"missing: {f}"


def test_zzshare_mapping_raw_keys():
    cfg = FIELD_MAPPINGS.get("zzshare", {}).get("price", {})
    assert "close" in cfg.get("raw_keys", [])


def test_zzshare_in_default_sources():
    from data_source_manager import DEFAULT_DATA_SOURCES
    assert "zzshare" in DEFAULT_DATA_SOURCES


def test_field_mapper_zzshare_price():
    assert FieldMapper().map_field("zzshare", "price", {"close": 25.50}) == 25.50


def test_field_mapper_zzshare_pct_chg():
    assert FieldMapper().map_field("zzshare", "change_pct", {"pct_chg": 3.5}) == 3.5


def test_field_mapper_zzshare_name():
    assert FieldMapper().map_field("zzshare", "name", {"name": "\u6d6a\u6f6e\u4fe1\u606f"}) == "\u6d6a\u6f6e\u4fe1\u606f"


def test_field_mapper_zzshare_sector():
    assert FieldMapper().map_field("zzshare", "sector", {"industry": "\u8ba1\u7b97\u673a"}) == "\u8ba1\u7b97\u673a"


def test_field_mapper_zzshare_sector_fallback():
    assert FieldMapper().map_field("zzshare", "sector", {"sector": "\u4fe1\u606f\u6280\u672f"}) == "\u4fe1\u606f\u6280\u672f"


def test_source_name():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter.source_name == "zzshare"
