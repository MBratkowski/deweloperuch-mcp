"""The issue about what is new on the service (.github/scripts/report_service_changes.py)."""

import json
from pathlib import Path
from typing import Any

import pytest

import report_service_changes

NAMES: dict[str, list[str]] = {
    "api": ["/api/cities"],
    "actions": ["fetchStandaloneValuation"],
    "routes": ["/wycena"],
    "links": ["/", "/wycena"],
}
KNOWN: dict[str, Any] = {"build_id": "OLD", **NAMES, "skipped": {}}


def scan_output(known: dict[str, Any] | None = None, **changes: Any) -> dict[str, Any]:
    """What ``scan_bundles.py --json`` prints, with ``drift`` when compared with ``known``."""
    scan: dict[str, Any] = {"build_id": "NEW", **NAMES, "incomplete": []}
    scan |= {"redirects": {}, "missing": {}, **changes}
    scan["actions"] = dict.fromkeys(scan["actions"], "f" * 42)
    if known is not None:
        drift = {}
        for kind in NAMES:
            drift[f"{kind}_added"] = sorted(set(scan[kind]) - set(known[kind]))
            drift[f"{kind}_removed"] = sorted(set(known[kind]) - set(scan[kind]))
        scan["drift"] = drift
    return scan


def run(tmp_path: Path, scan: dict[str, Any], known: dict[str, Any] | None) -> int:
    (tmp_path / "scan.json").write_text(json.dumps(scan), encoding="utf-8")
    if known is not None:
        (tmp_path / "known.json").write_text(json.dumps(known), encoding="utf-8")
    options = {"scan": "scan.json", "known": "known.json", "issue-dir": "issue"}
    return report_service_changes.main(
        [part for name, file in options.items() for part in (f"--{name}", str(tmp_path / file))]
    )


def known_after(tmp_path: Path) -> dict[str, Any]:
    known: dict[str, Any] = json.loads((tmp_path / "known.json").read_text(encoding="utf-8"))
    return known


def test_the_first_scan_becomes_known_without_an_issue(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, scan_output(), None) == 0

    assert not (tmp_path / "issue").exists()
    assert known_after(tmp_path) == {**KNOWN, "build_id": "NEW"}
    assert "- `/api/cities`" in capsys.readouterr().out


def test_something_new_is_an_issue_once(tmp_path: Path) -> None:
    new = {"api": ["/api/cities", "/api/rent"], "links": ["/", "/najem", "/wycena"]}

    assert run(tmp_path, scan_output(KNOWN, **new), KNOWN) == 0

    title = (tmp_path / "issue" / "title.txt").read_text(encoding="utf-8")
    body = (tmp_path / "issue" / "body.md").read_text(encoding="utf-8")
    assert title == "New on deweloperuch.pl: /najem, /api/rent"
    assert "- `/najem`" in body
    assert "- `/api/rent`" in body
    known = known_after(tmp_path)
    assert report_service_changes.issue(scan_output(known, **new), known) is None


def test_a_new_build_without_changes_only_updates_the_build(tmp_path: Path) -> None:
    assert run(tmp_path, scan_output(KNOWN), KNOWN) == 0

    assert not (tmp_path / "issue").exists()
    assert known_after(tmp_path) == {**KNOWN, "build_id": "NEW"}


def test_what_only_disappeared_is_no_issue_and_links_stay_known(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, scan_output(KNOWN, api=[], links=["/"]), KNOWN) == 0

    out = capsys.readouterr().out
    assert not (tmp_path / "issue").exists()
    assert "No longer there: `/api` paths" in out
    assert "linked" not in out
    assert (known_after(tmp_path)["api"], known_after(tmp_path)["links"]) == ([], NAMES["links"])


def test_a_moved_page_is_an_issue_once_and_the_build_counts_as_scanned(tmp_path: Path) -> None:
    moved = {"redirects": {"/wycena": "/kalkulatory/wycena"}, "missing": {"/statystyki": 410}}
    scan = scan_output(KNOWN, incomplete=["a", "b"], **moved)

    assert run(tmp_path, scan, KNOWN) == 0

    body = (tmp_path / "issue" / "body.md").read_text(encoding="utf-8")
    assert "- `/wycena: redirects to /kalkulatory/wycena`" in body
    assert "- `/statystyki: HTTP 410`" in body
    known = known_after(tmp_path)
    assert known["build_id"] == "NEW"
    assert report_service_changes.issue(scan, known) is None


def test_an_incomplete_scan_reports_what_is_new_forgets_nothing_and_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    scan = scan_output(KNOWN, api=["/api/rent"], incomplete=["no webpack runtime"])

    assert run(tmp_path, scan, KNOWN) == 1

    assert "/api/rent" in (tmp_path / "issue" / "title.txt").read_text(encoding="utf-8")
    known = known_after(tmp_path)
    assert known["api"] == ["/api/cities", "/api/rent"]
    assert "build_id" not in known  # so the next run scans this build again
    out = capsys.readouterr().out
    assert "No longer there" not in out
    assert "- `no webpack runtime`" in out


def test_names_from_the_service_cannot_break_out_of_the_markup() -> None:
    assert report_service_changes.code("/a`\n@x\x1b") == "`/a??@x?`"
    assert len(report_service_changes.code("x" * 1000)) == 202
