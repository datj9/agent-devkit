"""Unit tests for number formatting and table rendering."""

import importlib

import pytest

render = importlib.import_module("devkit_projects_render")


@pytest.mark.unit
@pytest.mark.parametrize(
    "n,expected",
    [
        (0, "0"),
        (999, "999"),
        (1_000, "1.0K"),
        (1_234, "1.2K"),
        (12_345, "12.3K"),
        (999_999, "1000.0K"),
        (1_000_000, "1.0M"),
        (1_234_567, "1.2M"),
        (1_000_000_000, "1.0B"),
        (2_500_000_000, "2.5B"),
    ],
)
def test_format_count(n, expected):
    assert render.format_count(n) == expected


@pytest.mark.unit
def test_format_count_negative():
    assert render.format_count(-1500) == "-1.5K"


@pytest.mark.unit
def test_render_report_includes_header_and_total_row():
    rows = [
        {"repo": "web", "5h": 1_200_000, "7d": 14_500_000, "30d": 58_200_000, "all": 203_400_000, "sessions": 42},
        {"repo": "mobile", "5h": 800_000, "7d": 9_100_000, "30d": 33_000_000, "all": 142_000_000, "sessions": 28},
    ]
    output = render.render_report(rows)
    assert "REPO" in output
    assert "web" in output
    assert "mobile" in output
    assert "TOTAL" in output
    # Tokens summed
    assert "2.0M" in output  # 5h total = 2.0M
    assert "23.6M" in output  # 7d total = 23.6M
    # Sessions summed
    assert "70" in output


@pytest.mark.unit
def test_render_report_sorts_by_default_7d_desc():
    rows = [
        {"repo": "small", "5h": 0, "7d": 1_000, "30d": 1_000, "all": 1_000, "sessions": 1},
        {"repo": "large", "5h": 0, "7d": 5_000, "30d": 5_000, "all": 5_000, "sessions": 1},
    ]
    output = render.render_report(rows)
    large_pos = output.index("large")
    small_pos = output.index("small")
    assert large_pos < small_pos


@pytest.mark.unit
def test_render_report_pushes_synthetic_buckets_to_bottom():
    rows = [
        {"repo": "(other)", "5h": 0, "7d": 5_000_000, "30d": 5_000_000, "all": 5_000_000, "sessions": 1},
        {"repo": "web", "5h": 0, "7d": 1_000_000, "30d": 1_000_000, "all": 1_000_000, "sessions": 1},
    ]
    output = render.render_report(rows)
    saturn_pos = output.index("web")
    other_pos = output.index("(other)")
    assert saturn_pos < other_pos


@pytest.mark.unit
def test_render_report_empty_shows_hint():
    output = render.render_report([])
    assert "no usage data" in output.lower() or "(empty)" in output.lower()
