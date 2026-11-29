"""The summary checks (nemar.summary-checks.v1) against their vectors.

``views/vectors/summary-checks.v1.json`` comes from
``scripts/generate_kind_vectors.py``, which runs ``neuroschema.summary``. These
tests replay it, hold the words to the page, check every case is schema-valid,
and show the vectors catch a port that skips a rule. No mocks: the summaries
are the example's, edited.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from neuroschema.summary import SUMMARY_CHECKS_FORMAT, WORDS, check_summary
from neuroschema.validate import validate_document
from neuroschema.views import load_registry

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "docs" / "processing-extensions.md"
DATA_QUALITY = ROOT / "schema" / "extensions" / "dataQuality.schema.json"
EXAMPLE = ROOT / "examples" / "dataset-ds002718-processing.json"
VECTORS = json.loads(
    (ROOT / "views" / "vectors" / "summary-checks.v1.json").read_text(encoding="utf-8")
)
CASES = VECTORS["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_summary_check_vectors_replay(case):
    assert check_summary(case["entry"]) == case["expected"]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_every_case_is_schema_valid(case):
    """The checks run after the schema: each case's summary passes it."""
    document = {"level": "dataset", "recipes": {case["recipe"]: case["entry"]}}
    assert validate_document(document, DATA_QUALITY) == []


def test_vector_file():
    assert VECTORS["format"] == SUMMARY_CHECKS_FORMAT == "nemar.summary-checks.v1"
    assert (ROOT / VECTORS["spec"]).resolve() == SPEC
    names = [c["name"] for c in CASES]
    assert len(names) == len(set(names))
    algorithms = {a["name"]: a for a in load_registry()["algorithms"]}
    assert algorithms[SUMMARY_CHECKS_FORMAT] == {
        "name": SUMMARY_CHECKS_FORMAT,
        "spec": "docs/processing-extensions.md",
        "vectors": "views/vectors/summary-checks.v1.json",
    }


def test_the_words_table_is_the_references():
    section = SPEC.read_text().split("### Summary checks", 1)[1]
    section = re.split(r"\n##+ ", section, maxsplit=1)[0]
    documented = re.findall(r"^\| `([a-z_]+)` \|", section, re.M)
    assert tuple(documented) == WORDS
    given = {f["word"] for c in CASES for f in c["expected"]}
    assert given == set(WORDS)


def test_the_example_passes():
    """Each recipe summary of the dataset example passes, and the vectors hold
    one clean case from it."""
    quality = json.loads(EXAMPLE.read_text(encoding="utf-8"))["extensions"][
        "dataQuality"
    ]
    for entry in quality["recipes"].values():
        assert check_summary(entry) == []
    assert next(c for c in CASES if c["name"] == "summary")["expected"] == []


def test_a_summary_without_the_members_passes():
    """A summary stored before 0.8.0 carries none of the members it checks."""
    case = next(c for c in CASES if c["name"] == "summary_before_0_8_0")
    entry = case["entry"]
    assert "categorical" not in entry
    assert "not_processed_counts" not in entry
    assert all("of" not in d for d in entry["distributions"].values())
    assert case["expected"] == []


@pytest.mark.parametrize(
    ("skipped", "name"),
    [
        ("of_below_values", "of_below_values"),
        ("of_exceeds_total", "of_exceeds_total"),
        ("categorical_length_mismatch", "categorical_counts_short"),
        ("categorical_n_exceeds_passed", "categorical_n_exceeds_passed"),
        ("not_processed_counts_row_repeated", "not_processed_counts_row_repeated"),
        ("not_processed_counts_differ", "not_processed_counts_short"),
        ("not_processed_row_uncounted", "not_processed_row_uncounted"),
    ],
)
def test_a_port_that_skips_a_rule_misses_a_case(skipped, name):
    """A port that never gives one word misses that word's case."""
    case = next(c for c in CASES if c["name"] == name)
    port = [f for f in check_summary(case["entry"]) if f["word"] != skipped]
    assert port != case["expected"]


def test_missing_values_count_against_of():
    """of counts every recording the metric applies to, so the values a
    histogram holds and the ones it counts as missing are both at most of."""
    case = next(c for c in CASES if c["name"] == "of_below_values_by_missing")
    distribution = next(iter(case["entry"]["distributions"].values()))
    assert distribution["n"] <= distribution["of"]
    assert case["expected"] == [
        {"word": "of_below_values", "at": case["expected"][0]["at"]}
    ]


def test_a_listed_recording_needs_its_row():
    """With the counts present, each listed recording's status, code and step
    has a row; a row for the same code at another step does not count."""
    case = next(c for c in CASES if c["name"] == "not_processed_row_uncounted")
    assert case["expected"] == [
        {"word": "not_processed_row_uncounted", "at": "not_processed/1"}
    ]
    without = next(c for c in CASES if c["name"] == "rows_omitted_for_overflow")
    assert "not_processed_counts" not in without["entry"]
    assert without["entry"]["not_processed_counts_omitted"] is True
    assert without["expected"] == []
