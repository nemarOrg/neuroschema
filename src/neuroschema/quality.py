"""``nemar.quality-item-checks.v1``: the rules of a quality namespace's
``items`` that JSON Schema cannot state, because each compares one row with
another or with the namespace's level; and ``nemar.quality-conformance-checks.v1``,
the rule of a ``conformance`` document that compares its issues with its counts.

``docs/quality-axes.md`` (Item checks) is the normative text.
``qualityItemResult.schema.json`` states the rules about one row; these are the
rest, and only those. A writer runs them before it stores a document and a
reader before it shows one, after the schema has passed.
``quality/vectors/item-checks.v1.json`` and
``quality/vectors/conformance-checks.v1.json`` hold the cases every
implementation reproduces; this module is the Python reference.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

ITEM_CHECKS_FORMAT = "nemar.quality-item-checks.v1"
CONFORMANCE_CHECKS_FORMAT = "nemar.quality-conformance-checks.v1"
CONFORMANCE_WORDS = ("error_issue_when_passed", "issue_counts_mismatch")
SEVERITIES = ("error", "warning")
LEVELS = ("dataset", "record")
WORDS = (
    "row_repeated",
    "counts_at_record_level",
    "coverage_missing",
    "with_exceeds_of",
    "counts_exceed_of",
)


def check_items(items: Sequence[Mapping], level: str) -> list[dict]:
    """The findings of a namespace's ``items`` at ``level`` (``dataset`` or
    ``record``), each ``{"word", "at"}`` with ``at`` = ``items/<index>``: the
    rows in order, and each row's findings in the order of :data:`WORDS`.
    An empty list passes. Each row is a schema-valid ``qualityItemResult``.

    - ``row_repeated``: a row whose ``id`` an earlier row has (one row per
      element, at both levels);
    - ``counts_at_record_level``: a record-level row whose ``with`` or ``of``
      is not null, or that carries ``counts``;
    - ``coverage_missing``: a dataset-level row whose state is ``measured``
      and whose ``with`` and ``of`` are both null (every dataset-level number
      carries its coverage; an element counted once per dataset states 1 of 1);
    - ``with_exceeds_of``: a dataset-level row whose ``with`` is greater than
      its ``of``, or where one of them is null and the other is not;
    - ``counts_exceed_of``: a dataset-level row whose four ``counts`` sum to
      more than ``of``, or that carries ``counts`` while ``of`` is null.

    The rules about one row alone (a value only when measured, counts only
    when measured, nothing counted on a withheld row) are the schema's.

    Raises ``ValueError`` for a level other than ``dataset`` or ``record``.
    """
    if level not in LEVELS:
        raise ValueError(f"level is dataset or record, not {level!r}")
    findings: list[dict] = []
    seen: set[str] = set()
    for index, row in enumerate(items):
        at = f"items/{index}"
        with_, of, counts = row.get("with"), row.get("of"), row.get("counts")
        if row.get("id") in seen:
            findings.append(_finding("row_repeated", at))
        seen.add(row.get("id"))
        if level == "record":
            if with_ is not None or of is not None or counts is not None:
                findings.append(_finding("counts_at_record_level", at))
        else:
            if row.get("state") == "measured" and with_ is None and of is None:
                findings.append(_finding("coverage_missing", at))
            if (with_ is None) != (of is None) or (with_ is not None and with_ > of):
                findings.append(_finding("with_exceeds_of", at))
            if counts is not None and (of is None or sum(counts.values()) > of):
                findings.append(_finding("counts_exceed_of", at))
    return findings


def _finding(word: str, at: str) -> dict:
    return {"word": word, "at": at}


def check_conformance(document: Mapping) -> list[dict]:
    """The findings of a schema-valid ``conformance`` document, each
    ``{"word", "at"}``: the issues in order, then the counts by severity
    (``error``, then ``warning``), then ``issues_truncated``. An empty list passes.

    - ``error_issue_when_passed``: an issue of severity ``error`` in a
      document whose ``passed`` is true (``at`` = ``issues/<index>``);
    - ``issue_counts_mismatch``: the listed issues of one severity, summed
      over their ``count``, differ from ``counts.<severity>`` while
      ``issues_truncated`` is 0, or exceed it while issues were left out
      (``at`` = ``counts/<severity>``); or issues were left out and the counts
      the listed issues leave unexplained, summed over both severities, are
      fewer than ``issues_truncated``, though each code left out occurred at
      least once (``at`` = ``issues_truncated``).

    That ``passed`` is true exactly when ``counts.error`` is 0 is the schema's.
    """
    findings: list[dict] = []
    issues = document.get("issues", [])
    if document.get("passed") is True:
        for index, issue in enumerate(issues):
            if issue.get("severity") == "error":
                findings.append(_finding("error_issue_when_passed", f"issues/{index}"))
    truncated = document.get("issues_truncated", 0)
    counts = document.get("counts", {})
    room = 0
    for severity in SEVERITIES:
        listed = sum(i["count"] for i in issues if i.get("severity") == severity)
        declared = counts.get(severity, 0)
        if listed > declared or (not truncated and listed != declared):
            findings.append(_finding("issue_counts_mismatch", f"counts/{severity}"))
        room += max(declared - listed, 0)
    # Each code left out occurred at least once, so the counts must leave room
    # for as many occurrences as there are codes left out.
    if truncated and room < truncated:
        findings.append(_finding("issue_counts_mismatch", "issues_truncated"))
    return findings
