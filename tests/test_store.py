def test_resolve_snapshot_finds_top_level_name(tmp_path):
    import pandas as pd

    from pts.data.store import resolve_snapshot, write_snapshot

    p = write_snapshot({"x": pd.DataFrame({"a": [1]})}, {"name": "etf_cboe_v1"}, root=tmp_path)
    assert resolve_snapshot("latest:etf_cboe_v1", tmp_path) == p
