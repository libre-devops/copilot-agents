"""The best-effort KQL helpers behind the fetch and process column check and the time window rule."""

from __future__ import annotations

import pytest
from sca.kql import hardcoded_windows, is_empty_datatable, output_columns, strip_comments


@pytest.mark.parametrize(
    ("kql", "columns"),
    [
        ("T | project A, B", ["A", "B"]),
        ("T | project A, B = tostring(x), C\n| take 5", ["A", "B", "C"]),
        ("T | project A | extend B = 1, C = strcat('a', 'b')", ["A", "B", "C"]),
        ("T | project A, B | top 5 by A desc | where B == 'x' | sort by A", ["A", "B"]),
        ("T | distinct A, B", ["A", "B"]),
        ("T | project ['Odd Name'] = A", ["Odd Name"]),
        ("T | project A = iff(x == 1, 'a|b', 'c'), B", ["A", "B"]),
        ("(X | project Q) | project A // trailing | project Z\n", ["A"]),
        ("T | project-keep A, B", ["A", "B"]),
        ("T | summarize count() by A", None),
        ("T | project-rename A = B", None),
        ("T | project-keep A*", None),
        ("T | where A > 1", None),
        ("T | project tostring(A)", None),
        ("T", None),
    ],
)
def test_output_columns(kql, columns):
    assert output_columns(kql) == columns


def test_strip_comments_keeps_strings():
    assert strip_comments("T | where Url == 'http://x' // note") == "T | where Url == 'http://x' "


@pytest.mark.parametrize(
    ("kql", "found"),
    [
        ("T | where TimeGenerated > ago(7d)", ["ago(7d)"]),
        ("T | where TimeGenerated > ago( 24h )", ["ago( 24h )"]),
        ("T | where TimeGenerated > ago({{LookbackHours}}h)", []),
        ("T | where TimeGenerated > now(-1d)", ["now(-1"]),
        ("T | where TimeGenerated > ago(5m) // ago(9d) in a comment", ["ago(5m)"]),
        ("T | where TimeGenerated > ago(totimespan('{{Window}}'))", []),
    ],
)
def test_hardcoded_windows(kql, found):
    assert hardcoded_windows(kql) == found


@pytest.mark.parametrize(
    ("kql", "empty"),
    [
        ("datatable(Value: string) []", True),
        ("  datatable (Value:string, Note:string)[ ]\n", True),
        ("(datatable(Value: string) [])", True),
        ("// Empty by default: set the list in the profile.\ndatatable(Value: string) []", True),
        ('datatable(Value: string) ["a"]', False),
        ("datatable(Value: string) [] | union Other", False),
        ("Watchlist_CL | project Value = Upn", False),
        ("", False),
    ],
)
def test_is_empty_datatable(kql, empty):
    assert is_empty_datatable(kql) is empty
