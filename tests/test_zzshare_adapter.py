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


def test_fetch_margin_empty():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter.fetch_margin(["sz000977"]) == {}


def test_fetch_finance_lrb_empty():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter.fetch_finance_lrb(["sz000977"]) == {}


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
    for f in ["price","change_pct","dif","dea","macd_hist","kdj_k","kdj_d","kdj_j","rsi_6","ma5","ma10","ma20","mfi","adx","avg_amount"]:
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


def test_source_name():
    from adapters.zzshare_adapter import ZzshareAdapter
    adapter = ZzshareAdapter()
    assert adapter.source_name == "zzshare"
