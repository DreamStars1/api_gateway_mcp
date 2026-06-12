"""datetime_display 工具单元测试。"""

from datetime import datetime

from app.application.utils.datetime_display import (
    format_beijing_hhmm,
    format_beijing_iso_offset,
    naive_utc_to_beijing_naive,
)


def test_naive_utc_to_beijing_crosses_calendar_date():
    """UTC 傍晚对应北京时间次日凌晨。"""
    utc_wall = datetime(2026, 4, 7, 17, 52, 0)
    bj = naive_utc_to_beijing_naive(utc_wall)
    assert bj == datetime(2026, 4, 8, 1, 52, 0)


def test_format_beijing_hhmm():
    assert format_beijing_hhmm(datetime(2026, 4, 7, 17, 52, 0)) == "01:52"


def test_format_beijing_iso_offset_from_sqlite_string():
    s = "2026-04-07 17:52:00"
    out = format_beijing_iso_offset(s)
    assert out == "2026-04-08T01:52:00+08:00"
