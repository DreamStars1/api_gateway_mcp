"""面向界面与 MCP 资源的人类可读时间（北京时间）。

约定：SQLite ``datetime('now')`` 按 UTC 存储；``DatabaseRepository`` 解析出的
naive ``datetime`` 视为 UTC 墙上时间，再换算为 ``Asia/Shanghai`` 供展示。
"""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

UTC = UTC
BEIJING = ZoneInfo("Asia/Shanghai")


def _coerce_naive_utc(value: datetime | str | None) -> datetime | None:
    """将存储层返回值规范为 naive UTC（无时区信息的墙上时钟）。

    Args:
        value: SQLite/ORM 返回的 ``datetime``，或 ``YYYY-MM-DD HH:MM:SS`` 形式字符串。

    Returns:
        datetime | None: 成功则为 naive UTC；无法解析则为 ``None``。
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        out = value
        if out.tzinfo is not None:
            out = out.astimezone(UTC).replace(tzinfo=None)
        return out
    if isinstance(value, str):
        s = value.strip().replace("T", " ")[:19]
        try:
            return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
    return None


def naive_utc_to_beijing_naive(value: datetime | str | None) -> datetime | None:
    """将 UTC 墙上时间换算为北京时区墙上时间（仍返回 naive，便于界面按本地钟面展示）。

    Args:
        value: 视为 UTC 的 naive ``datetime``，或可解析的时间字符串。

    Returns:
        datetime | None: 北京时区的 naive 时间；输入无效则为 ``None``。
    """
    base = _coerce_naive_utc(value)
    if base is None:
        return None
    aware_utc = base.replace(tzinfo=UTC)
    beijing = aware_utc.astimezone(BEIJING)
    return beijing.replace(tzinfo=None)


def format_beijing_hhmm(value: datetime | str | None) -> str | None:
    """格式化为北京时区的 ``HH:MM``。

    Args:
        value: UTC 存储值或字符串，解析规则同 :func:`naive_utc_to_beijing_naive`。

    Returns:
        str | None: 格式化成功则返回 ``HH:MM``；无法解析则为 ``None``。
    """
    bj = naive_utc_to_beijing_naive(value)
    if bj is None:
        return None
    return bj.strftime("%H:%M")


def format_beijing_mmdd_hhmm(value: datetime | str | None) -> str:
    """格式化为北京时区的 ``MM-DD HH:mm``。

    Args:
        value: UTC 存储值或字符串。

    Returns:
        str: 成功则返回 ``MM-DD HH:mm``；无法解析则返回空串。
    """
    bj = naive_utc_to_beijing_naive(value)
    if bj is None:
        return ""
    return bj.strftime("%m-%d %H:%M")


def format_beijing_iso_space(value: datetime | str | None) -> str | None:
    """格式化为北京时区的 ``YYYY-MM-DD HH:MM:SS``（无时区后缀，便于邮件/正文）。

    Args:
        value: UTC 存储值或字符串。

    Returns:
        str | None: 成功则返回空格分隔日期时间；无法解析则为 ``None``。
    """
    bj = naive_utc_to_beijing_naive(value)
    if bj is None:
        return None
    return bj.strftime("%Y-%m-%d %H:%M:%S")


def format_beijing_iso_offset(value: datetime | str | None) -> str | None:
    """格式化为北京时区 ISO 8601 字符串（含 ``+08:00``，便于 JSON/API 调试）。

    Args:
        value: UTC 存储值或字符串。

    Returns:
        str | None: 成功则返回带时区偏移的 ISO 字符串；无法解析则为 ``None``。
    """
    base = _coerce_naive_utc(value)
    if base is None:
        return None
    aware = base.replace(tzinfo=UTC).astimezone(BEIJING)
    return aware.isoformat(timespec="seconds")
