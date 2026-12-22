from __future__ import annotations

from pia_harness.code_tool import MAX_PREVIEW, data_preview


def test_a_history_shows_its_keys_the_row_count_and_the_first_row() -> None:
    rows = [
        {"date": f"2025-12-{day:02d}", "close": 110500 + day, "volume_shares": 24859171}
        for day in range(1, 30)
    ]
    data = {"name": "삼성전자(005930)", "code": "005930", "bars": "day", "rows": rows}
    assert data_preview(data) == (
        '{"name": "삼성전자(005930)", "code": "005930", "bars": "day", "rows": [29 items, '
        'first: {"date": "2025-12-01", "close": 110501, "volume_shares": 24859171}]}'
    )


def test_the_innermost_rows_show_however_deep_they_sit() -> None:
    # PIA's ETF table data: etfs -> an ETF -> closes -> a close row (Codex review).
    data = {
        "etfs": [
            {
                "code": "360750",
                "name": "TIGER 미국S&P500",
                "closes": [{"date": "2026-06-22", "close": 21510}] * 130,
            }
        ]
        * 4
    }
    assert data_preview(data) == (
        '{"etfs": [4 items, first: {"code": "360750", "name": "TIGER 미국S&P500", "closes": '
        '[130 items, first: {"date": "2026-06-22", "close": 21510}]}]}'
    )


def test_long_text_is_cut_and_the_whole_stays_short() -> None:
    assert data_preview(
        {"note": "x" * 50, "values": [], "none": None, "flag": True}
    ) == ('{"note": "' + "x" * 40 + '…", "values": [], "none": null, "flag": true}')
    wide = {f"key_{index}": index for index in range(200)}
    preview = data_preview(wide)
    assert len(preview) == MAX_PREVIEW and preview.endswith("…")
