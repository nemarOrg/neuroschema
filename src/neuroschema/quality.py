"""``nemar.quality-item-checks.v1``: the rules of a quality namespace's
``items`` that JSON Schema cannot state, because each compares one row with
another or with the namespace's level.

``docs/quality-axes.md`` (Item checks) is the normative text.
``qualityItemResult.schema.json`` states the rules about one row; these are the
rest, and only those. A writer runs them before it stores a document and a
reader before it shows one, after the schema has passed.
``quality/vectors/item-checks.v1.json`` holds the cases every implementation
reproduces; this module is the Python reference.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

ITEM_CHECKS_FORMAT = "nemar.quality-item-checks.v1"
LEVELS = ("dataset", "record")
WORDS = (
    "row_repeated",
    "counts_at_record_level",
    "with_exceeds_of",
    "counts_exceed_of",
    "counts_on_unmeasured",
)
# The states whose rows carry no counts: nothing was measured on this version.
UNMEASURED = ("not_processed", "not_supported", "not_applicable")


def check_items(items: Sequence[Mapping], level: str) -> list[dict]:
    """The findings of a namespace's ``items`` at ``level`` (``dataset`` or
    ``record``), each ``{"word", "at"}`` with ``at`` = ``items/<index>``: the
    rows in order, and each row's findings in the order of :data:`WORDS`.
    An empty list passes. Each row is a schema-valid ``qualityItemResult``.

    - ``row_repeated``: a row whose ``id`` an earlier row has (one row per
      element, at both levels);
    - ``counts_at_record_level``: a record-level row whose ``with`` or ``of``
      is not null, or that carries ``counts``;
    - ``with_exceeds_of``: a dataset-level row whose ``with`` is greater than
      its ``of``, or where one of them is null and the other is not;
    - ``counts_exceed_of``: a dataset-level row whose four ``counts`` sum to
      more than ``of``, or that carries ``counts`` while ``of`` is null;
    - ``counts_on_unmeasured``: a row that carries ``counts`` while its state
      is ``not_processed``, ``not_supported`` or ``not_applicable``.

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
            if (with_ is None) != (of is None) or (with_ is not None and with_ > of):
                findings.append(_finding("with_exceeds_of", at))
            if counts is not None and (of is None or sum(counts.values()) > of):
                findings.append(_finding("counts_exceed_of", at))
        if counts is not None and row.get("state") in UNMEASURED:
            findings.append(_finding("counts_on_unmeasured", at))
    return findings


def _finding(word: str, at: str) -> dict:
    return {"word": word, "at": at}
