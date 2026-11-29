"""``nemar.summary-checks.v1``: the rules of a dataset recipe summary
(``dataQuality`` at level ``dataset``, ``$defs/datasetRecipeSummary``) that
JSON Schema cannot state, because each compares one value with another.

``docs/processing-extensions.md`` (Summary checks) is the normative text. A
writer runs them before it stores a summary, and a reader before it shows one,
after the schema has passed. ``views/vectors/summary-checks.v1.json`` holds the
cases every implementation reproduces; this module is the Python reference.
"""

from __future__ import annotations

from collections.abc import Mapping

SUMMARY_CHECKS_FORMAT = "nemar.summary-checks.v1"
WORDS = (
    "of_below_values",
    "of_exceeds_total",
    "categorical_length_mismatch",
    "categorical_n_exceeds_passed",
    "not_processed_counts_row_repeated",
    "not_processed_row_uncounted",
    "not_processed_counts_differ",
)
STATUSES = ("failed", "skipped")


def check_summary(entry: Mapping) -> list[dict]:
    """The findings of one schema-valid dataset recipe summary, each
    ``{"word", "at"}`` (``at`` a slash path inside the entry): the
    distributions in key order, then the categorical summaries in key order,
    then the ``not_processed_counts`` rows in order, then the ``not_processed``
    entries in order, then the counts by status
    (``failed``, then ``skipped``); each item's words in the order of
    :data:`WORDS`. An empty list passes. A member the summary does not carry
    is not checked, so a summary written before 0.8.0 passes.

    - ``of_below_values``: a distribution whose ``n`` plus its histogram's
      ``missing`` exceeds its ``of`` (``at`` = ``distributions/<name>/of``);
    - ``of_exceeds_total``: a distribution whose ``of`` exceeds the run's
      ``counts.total`` (``at`` = ``distributions/<name>/of``);
    - ``categorical_length_mismatch``: a categorical summary whose ``counts``,
      or whose ``mean_summed_variance_pct`` when not null, has another length
      than its ``categories`` (``at`` = ``categorical/<name>``);
    - ``categorical_n_exceeds_passed``: a categorical summary whose ``n``
      exceeds the run's ``counts.passed`` (``at`` = ``categorical/<name>/n``);
    - ``not_processed_counts_row_repeated``: a row whose ``status``, ``code``
      and ``step`` an earlier row has (``at`` = ``not_processed_counts/<index>``);
    - ``not_processed_row_uncounted``: a ``not_processed`` entry whose
      ``status``, ``code`` and ``step`` (null when absent) no
      ``not_processed_counts`` row has, when the rows are present
      (``at`` = ``not_processed/<index>``);
    - ``not_processed_counts_differ``: the rows of one status, summed over
      ``count``, differ from ``counts.<status>`` (``at`` = ``counts/<status>``).
    """
    findings: list[dict] = []
    counts = entry.get("counts", {})
    for name, distribution in entry.get("distributions", {}).items():
        of = distribution.get("of")
        if of is None:
            continue
        at = f"distributions/{name}/of"
        missing = distribution.get("histogram", {}).get("missing", 0)
        if distribution.get("n", 0) + missing > of:
            findings.append(_finding("of_below_values", at))
        if of > counts.get("total", 0):
            findings.append(_finding("of_exceeds_total", at))
    for name, summary in entry.get("categorical", {}).items():
        size = len(summary.get("categories", []))
        variance = summary.get("mean_summed_variance_pct")
        if len(summary.get("counts", [])) != size or (
            variance is not None and len(variance) != size
        ):
            at = f"categorical/{name}"
            findings.append(_finding("categorical_length_mismatch", at))
        if summary.get("n", 0) > counts.get("passed", 0):
            findings.append(
                _finding("categorical_n_exceeds_passed", f"categorical/{name}/n")
            )
    rows = entry.get("not_processed_counts")
    if rows is None:
        return findings
    seen: set[tuple] = set()
    for index, row in enumerate(rows):
        key = (row.get("status"), row.get("code"), row.get("step"))
        if key in seen:
            at = f"not_processed_counts/{index}"
            findings.append(_finding("not_processed_counts_row_repeated", at))
        seen.add(key)
    for index, listed in enumerate(entry.get("not_processed", [])):
        key = (listed.get("status"), listed.get("code"), listed.get("step"))
        if key not in seen:
            at = f"not_processed/{index}"
            findings.append(_finding("not_processed_row_uncounted", at))
    for status in STATUSES:
        summed = sum(row.get("count", 0) for row in rows if row.get("status") == status)
        if summed != counts.get(status, 0):
            findings.append(_finding("not_processed_counts_differ", f"counts/{status}"))
    return findings


def _finding(word: str, at: str) -> dict:
    return {"word": word, "at": at}
