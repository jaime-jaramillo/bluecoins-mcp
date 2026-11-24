from __future__ import annotations

from datetime import date, timedelta

from mcp.types import ToolAnnotations

READ_ONLY_ANNOTATIONS = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)


def round_money(value: float | int | None) -> float:
    """Round monetary amount to 2 decimal places and normalize -0.0 to 0.0."""
    if value is None:
        return 0.0
    rounded = round(float(value), 2)
    return 0.0 if rounded == 0.0 else rounded


def parse_iso_date(value: str, field_name: str = "date") -> date:
    """Parse strict YYYY-MM-DD date string or raise ValueError with a helpful message."""
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError(
            f"Invalid ISO date for '{field_name}': {value!r}. Expected YYYY-MM-DD."
        ) from exc


def date_range_bounds(start_date: str, end_date: str) -> tuple[str, str]:
    """Return inclusive start timestamp and exclusive next-day end timestamp."""
    start = parse_iso_date(start_date, "start_date")
    end = parse_iso_date(end_date, "end_date")
    if start > end:
        raise ValueError(
            f"start_date must be on or before end_date (got {start_date} > {end_date})."
        )
    end_exclusive = end + timedelta(days=1)
    return f"{start.isoformat()} 00:00:00", f"{end_exclusive.isoformat()} 00:00:00"
