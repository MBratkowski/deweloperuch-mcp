"""Turn a scan of deweloperuch.pl into an issue about what is new
(.github/workflows/service-scan.yml).

Reads the output of ``recon/scan_bundles.py --json --compare KNOWN`` and the ``KNOWN``
file it was compared with; sends no request and needs only the standard library::

    python .github/scripts/report_service_changes.py \\
        --scan scan.json --known known/scan.json --issue-dir issue

- When the service offers something ``KNOWN`` does not have, writes ``title.txt`` and
  ``body.md`` to ``--issue-dir``; the workflow opens the issue. Something that only
  disappeared is no reason for an issue (a tool that needed it fails in live.yml), but an
  issue lists it, and so does the run's summary.
- Brings ``KNOWN`` up to date, so nothing is reported twice. Links depend on the content of
  the day, so a link once seen stays known; the other names follow the last complete scan.
- ``build_id`` in ``KNOWN`` is the build of the last complete scan: the next scan passes it
  to ``--unless-build``. An incomplete scan leaves it out, so that build is scanned again.

Without a ``KNOWN`` file (the first run; the scan then has no ``--compare``) everything found
becomes known: the summary lists it and there is no issue.

A page of the scanner's list that moved or is gone makes a scan incomplete, but it is
itself news and stays so until the list is fixed: it is reported once and counts as
complete here.

Exit codes: 0 (issue or not), 1 the scan was incomplete for another reason (what it found
is reported all the same), 2 wrong arguments.
"""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SECTIONS = {
    "links": "Kinds of pages linked on the site",
    "routes": "Page routes in the client",
    "api": "`/api` paths used by the client",
    "actions": "Server actions",
}
TITLE_NAMES = 3
MAX_NAME = 200
COMPLETE, INCOMPLETE = 0, 1
NEXT_STEPS = """\
## What to do

- Decide whether a tool should cover it. If not, close the issue: it will not be reported again.
- Record the finding in `docs/discovery/` (endpoints.md, pages-rsc.md).
- A page that moved or is gone: fix `PAGES` in `recon/scan_bundles.py`, or its part of the \
site is no longer scanned.
"""


def code(name: str) -> str:
    """``name`` as inline code: it comes from the service, so nothing in it may be markup."""
    shown = "".join(char if char.isprintable() and char != "`" else "?" for char in name)
    return f"`{shown[:MAX_NAME]}`"


def skipped_pages(scan: dict[str, Any]) -> dict[str, str]:
    """Pages of the scanner's list that gave nothing, with the reason."""
    moved = {page: f"redirects to {target or '?'}" for page, target in scan["redirects"].items()}
    return moved | {page: f"HTTP {status}" for page, status in scan["missing"].items()}


def is_complete(scan: dict[str, Any]) -> bool:
    return len(scan["incomplete"]) == len(skipped_pages(scan))


def bullets(names: Sequence[str]) -> str:
    return "\n".join(f"- {code(name)}" for name in names)


def new_names(scan: dict[str, Any]) -> dict[str, list[str]]:
    return {kind: scan["drift"][f"{kind}_added"] for kind in SECTIONS}


def gone_names(scan: dict[str, Any]) -> dict[str, list[str]]:
    """What disappeared; nothing for links and for a scan that may have missed it."""
    if scan["incomplete"]:
        return {}
    return {kind: scan["drift"][f"{kind}_removed"] for kind in SECTIONS if kind != "links"}


def new_skipped(scan: dict[str, Any], known: dict[str, Any]) -> list[str]:
    before = known.get("skipped", {})
    return [
        f"{page}: {reason}"
        for page, reason in skipped_pages(scan).items()
        if before.get(page) != reason
    ]


def report(scan: dict[str, Any], known: dict[str, Any]) -> str:
    """The changes as Markdown; empty when there are none."""
    parts = [
        f"## New: {SECTIONS[kind]}\n\n{bullets(names)}"
        for kind, names in new_names(scan).items()
        if names
    ]
    if moved := new_skipped(scan, known):
        parts.append(f"## Scanned pages that moved or are gone\n\n{bullets(moved)}")
    parts += [
        f"## No longer there: {SECTIONS[kind]}\n\n{bullets(names)}"
        for kind, names in gone_names(scan).items()
        if names
    ]
    return "\n\n".join(parts)


def first_report(scan: dict[str, Any]) -> str:
    """Everything the first scan found, as Markdown."""
    parts = [f"## {title}\n\n{bullets(list(scan[kind]))}" for kind, title in SECTIONS.items()]
    return "\n\n".join(["First scan: from now on this is known.", *parts])


def issue(scan: dict[str, Any], known: dict[str, Any]) -> tuple[str, str] | None:
    """Title and body of the issue; ``None`` when nothing is new."""
    names = [name for found in new_names(scan).values() for name in found]
    names += new_skipped(scan, known)
    if not names:
        return None
    named = ", ".join(code(name)[1:-1] for name in names[:TITLE_NAMES])
    more = f" and {len(names) - TITLE_NAMES} more" if len(names) > TITLE_NAMES else ""
    head = (
        f"The scheduled scan of deweloperuch.pl (build {code(str(scan['build_id']))}, before "
        f"{code(str(known.get('build_id')))}) found changes. `*` stands for a place, an entity "
        "or a number."
    )
    return f"New on deweloperuch.pl: {named}{more}", "\n\n".join(
        [head, report(scan, known), NEXT_STEPS]
    )


def updated(scan: dict[str, Any], known: dict[str, Any] | None) -> dict[str, Any]:
    """``known`` after this scan (see the module's docstring)."""
    known = known or {}
    names = {
        kind: sorted(
            {*scan[kind], *(known.get(kind, ()) if kind == "links" or scan["incomplete"] else ())}
        )
        for kind in SECTIONS
    }
    build = {"build_id": scan["build_id"]} if is_complete(scan) else {}
    return {**build, **names, "skipped": skipped_pages(scan)}


def arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Report what is new on deweloperuch.pl.")
    parser.add_argument("--scan", type=Path, required=True, help="output of scan_bundles.py")
    parser.add_argument(
        "--known", type=Path, required=True, help="what is known; updated or created"
    )
    parser.add_argument("--issue-dir", type=Path, required=True, help="for title.txt and body.md")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = arguments(argv)
    scan = json.loads(args.scan.read_text(encoding="utf-8"))
    known = json.loads(args.known.read_text(encoding="utf-8")) if args.known.exists() else None
    print(first_report(scan) if known is None else report(scan, known) or "Nothing new.")
    if known is not None and (found := issue(scan, known)):
        args.issue_dir.mkdir(parents=True, exist_ok=True)
        for name, text in zip(("title.txt", "body.md"), found, strict=True):
            (args.issue_dir / name).write_text(text, encoding="utf-8")
    after = json.dumps(updated(scan, known), indent=2, ensure_ascii=False) + "\n"
    args.known.write_text(after, encoding="utf-8")
    if is_complete(scan):
        return COMPLETE
    print("\n## Incomplete scan\n")
    print(bullets(scan["incomplete"]))
    return INCOMPLETE


if __name__ == "__main__":
    raise SystemExit(main())
