"""The quality state words, the item result and the provenance block (0.7.0).

Validates inline documents against the schema files and runs
``neuroschema.quality.check_items`` on real item lists. No mocks. Expected
failures are asserted as (validator, path) pairs so a negative test cannot pass
for the wrong reason. ``quality/vectors/`` comes from
``scripts/generate_quality_vectors.py``; these tests replay it and hold it to
the generator.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from neuroschema.quality import ITEM_CHECKS_FORMAT, WORDS, check_items
from neuroschema.validate import validate_document
from tests.helpers import failures

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = ROOT / "schema"
DEFINITIONS = SCHEMA_DIR / "definitions"
STATE = DEFINITIONS / "qualityState.schema.json"
ITEM = DEFINITIONS / "qualityItemResult.schema.json"
PROVENANCE = DEFINITIONS / "qualityProvenance.schema.json"
VECTORS = ROOT / "quality" / "vectors"
SAFE = 2**53 - 1

STATES = [
    "measured",
    "not_applicable",
    "not_supported",
    "not_processed",
    "not_computable",
    "failed",
    "unknown",
    "withheld",
]
NEEDS_REASON = ["not_applicable", "not_computable", "failed", "unknown", "withheld"]
NO_REASON = ["measured", "not_processed"]


def errors_for(schema_path: Path, instance) -> set[tuple[str, str]]:
    return failures(validate_document(instance, schema_path))


def item(state: str = "measured", **fields) -> dict:
    """A record-level item result in ``state``, with its reason rule met."""
    base = {
        "id": "metadata.readme",
        "state": state,
        "value": "present" if state == "measured" else None,
        "with": None,
        "of": None,
        "reason": "no_events" if state in NEEDS_REASON else None,
    }
    return base | fields


def dataset_item(**fields) -> dict:
    """The clean dataset-level item of the card: 30 of 124 present."""
    counts = {"present": 30, "placeholder": 4, "absent": 88, "unknown": 2}
    return item(**{"with": 30, "of": 124, "counts": counts} | fields)


# ── qualityState ──────────────────────────────────────────────────────────


def test_the_state_words_are_the_eight_in_order():
    schema = json.loads(STATE.read_text(encoding="utf-8"))
    assert schema["type"] == "string"
    assert schema["enum"] == STATES


def test_the_state_description_says_stale_is_derived():
    description = json.loads(STATE.read_text(encoding="utf-8"))["description"]
    assert "stale" in description and "derived on read" in description


@pytest.mark.parametrize("word", STATES)
def test_each_state_word_is_valid(word):
    assert errors_for(STATE, word) == set()


@pytest.mark.parametrize("word", ["stale", "partial", "in_progress", "Measured", ""])
def test_no_other_word_is_a_state(word):
    assert errors_for(STATE, word) == {("enum", "")}


# ── qualityItemResult ─────────────────────────────────────────────────────


@pytest.mark.parametrize("value", ["present", "placeholder", "absent"])
def test_measured_with_each_value(value):
    assert errors_for(ITEM, item(value=value)) == set()


@pytest.mark.parametrize("state", STATES[1:])
def test_each_unmeasured_state_with_its_reason_rule(state):
    assert errors_for(ITEM, item(state)) == set()


def test_not_supported_takes_a_reason_or_none():
    assert errors_for(ITEM, item("not_supported", reason="meg")) == set()
    assert errors_for(ITEM, item("not_supported", reason=None)) == set()


@pytest.mark.parametrize("state", STATES[1:])
def test_a_value_with_an_unmeasured_state_is_refused(state):
    assert errors_for(ITEM, item(state, value="present")) == {("type", "value")}


def test_no_value_with_measured_is_refused():
    assert errors_for(ITEM, item(value=None)) == {("type", "value")}


def test_an_unknown_value_word_is_refused():
    assert errors_for(ITEM, item(value="n/a")) == {("enum", "value")}


@pytest.mark.parametrize("state", NEEDS_REASON)
def test_no_reason_where_one_is_needed_is_refused(state):
    assert errors_for(ITEM, item(state, reason=None)) == {("type", "reason")}


@pytest.mark.parametrize("state", NO_REASON)
def test_a_reason_where_none_belongs_is_refused(state):
    assert errors_for(ITEM, item(state, reason="load_failed")) == {("type", "reason")}


def test_a_reason_is_a_failure_code():
    assert errors_for(ITEM, item("failed", reason="Load Failed")) == {
        ("anyOf", "reason")
    }


def test_an_unknown_member_is_refused():
    assert errors_for(ITEM, item(stale=True)) == {("additionalProperties", "")}


@pytest.mark.parametrize("member", ["id", "state", "value", "with", "of", "reason"])
def test_every_member_but_counts_is_required(member):
    doc = item()
    del doc[member]
    assert errors_for(ITEM, doc) == {("required", "")}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (-1, {("minimum", "with")}),
        (SAFE + 1, {("maximum", "with")}),
        (1.5, {("type", "with")}),
        (True, {("type", "with")}),
    ],
)
def test_with_is_a_capped_count(value, expected):
    assert errors_for(ITEM, dataset_item(**{"with": value})) == expected


@pytest.mark.parametrize("value", [0, SAFE, None])
def test_with_takes_zero_the_cap_and_null(value):
    assert errors_for(ITEM, item(**{"with": value})) == set()


@pytest.mark.parametrize(
    "value",
    ["metadata.readme", "signal.lineNoiseAfterDb", "annotation.c3_hed_valid"],
)
def test_ids_of_an_inventory(value):
    assert errors_for(ITEM, item(id=value)) == set()


@pytest.mark.parametrize(
    "value",
    [
        "metadata.readme\n",
        "Metadata.readme",
        "metadata.read$me",
        "metadata",
        "metadata.",
        "metadata.1readme",
        "metadata.readme-file",
    ],
)
def test_ids_outside_the_grammar_are_refused(value):
    assert errors_for(ITEM, item(id=value)) == {("pattern", "id")}


def test_an_id_is_at_most_128_characters():
    long = "metadata." + "a" * 60 + "." + "b" * 60
    assert len(long) > 128
    assert errors_for(ITEM, item(id=long)) == {("maxLength", "id")}


def test_counts_with_all_four_members():
    assert errors_for(ITEM, dataset_item()) == set()


def test_counts_with_three_members_are_refused():
    doc = dataset_item()
    del doc["counts"]["unknown"]
    assert errors_for(ITEM, doc) == {("required", "counts")}


def test_counts_with_a_fifth_member_are_refused():
    doc = dataset_item()
    doc["counts"]["not_computable"] = 0
    assert errors_for(ITEM, doc) == {("additionalProperties", "counts")}


@pytest.mark.parametrize(
    ("value", "validator"), [(-1, "minimum"), (0.5, "type"), (SAFE + 1, "maximum")]
)
def test_counts_are_capped_counts(value, validator):
    doc = dataset_item()
    doc["counts"]["absent"] = value
    assert errors_for(ITEM, doc) == {(validator, "counts/absent")}


def test_no_schema_names_a_stale_property():
    """stale is derived on read from provenance, never stored (ADR rule)."""

    def keys(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("properties", "patternProperties") and isinstance(
                    value, dict
                ):
                    yield from value
                if key == "required" and isinstance(value, list):
                    yield from value
                yield from keys(value)
        elif isinstance(node, list):
            for value in node:
                yield from keys(value)

    for path in sorted(SCHEMA_DIR.rglob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        assert "stale" not in set(keys(schema)), path.name


# ── qualityProvenance ─────────────────────────────────────────────────────


def provenance(**fields) -> dict:
    base = {
        "checker": {"name": "nemar-metadata", "version": "1.0.0"},
        "item_set_version": "1",
        "dataset_version": "1.0.0",
        "source_commit": "0" * 40,
        "input_sha256": "a" * 64,
        "validator": {"name": "@bids/validator", "version": "2.0.6"},
        "bids_schema_version": "1.10.0",
        "computed_at": "2026-11-28T12:00:00Z",
    }
    return base | fields


def test_provenance_valid():
    assert errors_for(PROVENANCE, provenance()) == set()


def test_provenance_takes_nulls_where_nullable():
    doc = provenance(
        item_set_version=None,
        dataset_version=None,
        source_commit=None,
        validator=None,
        bids_schema_version=None,
        computed_at="2026-11-28T12:00:00.123456789Z",
    )
    assert errors_for(PROVENANCE, doc) == set()


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("computed_at", "2026-11-28T12:00:00", {("pattern", "computed_at")}),
        ("computed_at", "2026-11-28T12:00:00Z\n", {("pattern", "computed_at")}),
        ("source_commit", "0" * 39, {("pattern", "source_commit")}),
        ("source_commit", "A" * 40, {("pattern", "source_commit")}),
        ("input_sha256", None, {("type", "input_sha256")}),
        ("checker", {"name": "Nemar", "version": "1"}, {("pattern", "checker/name")}),
        ("checker", {"name": "nemar"}, {("required", "checker")}),
        (
            "validator",
            {"name": "@bids/validator", "version": "2", "path": "/x"},
            {("additionalProperties", "validator")},
        ),
    ],
)
def test_provenance_refusals(field, value, expected):
    assert errors_for(PROVENANCE, provenance(**{field: value})) == expected


@pytest.mark.parametrize("member", list(provenance()))
def test_every_provenance_member_is_required(member):
    doc = provenance()
    del doc[member]
    assert errors_for(PROVENANCE, doc) == {("required", "")}


def test_the_input_digest_is_named_as_part_of_the_key():
    schema = json.loads(PROVENANCE.read_text(encoding="utf-8"))
    assert "key" in schema["properties"]["input_sha256"]["description"]


# ── check_items ───────────────────────────────────────────────────────────


def test_a_clean_dataset_item():
    assert check_items([dataset_item()], "dataset") == []


def test_a_clean_dataset_item_without_counts():
    doc = dataset_item()
    del doc["counts"]
    assert check_items([doc], "dataset") == []


def test_a_clean_record_list():
    items = [item(), item("not_supported", id="signal.lineNoiseAfterDb")]
    assert check_items(items, "record") == []


def test_row_repeated():
    assert check_items([item(), item()], "record") == [
        {"word": "row_repeated", "at": "items/1"}
    ]


@pytest.mark.parametrize("field", ["with", "of"])
def test_counts_at_record_level_for_with_and_of(field):
    assert check_items([item(**{field: 3})], "record") == [
        {"word": "counts_at_record_level", "at": "items/0"}
    ]


def test_counts_at_record_level_for_counts():
    doc = item(counts={"present": 1, "placeholder": 0, "absent": 0, "unknown": 0})
    assert check_items([doc], "record") == [
        {"word": "counts_at_record_level", "at": "items/0"}
    ]


@pytest.mark.parametrize(("with_", "of"), [(125, 124), (None, 124), (30, None)])
def test_with_exceeds_of(with_, of):
    doc = dataset_item(**{"with": with_, "of": of})
    del doc["counts"]
    assert check_items([doc], "dataset") == [
        {"word": "with_exceeds_of", "at": "items/0"}
    ]


def test_counts_exceed_of():
    doc = dataset_item()
    doc["counts"]["absent"] = 89
    assert check_items([doc], "dataset") == [
        {"word": "counts_exceed_of", "at": "items/0"}
    ]


def test_counts_without_of():
    """Counts with no coverage: coverage_missing, then counts_exceed_of."""
    doc = dataset_item(**{"with": None, "of": None})
    assert check_items([doc], "dataset") == [
        {"word": "coverage_missing", "at": "items/0"},
        {"word": "counts_exceed_of", "at": "items/0"},
    ]


@pytest.mark.parametrize("state", STATES[1:])
def test_counts_only_on_measured_rows(state):
    """The schema refuses counts on any state but measured (no check needed)."""
    doc = item(
        state, counts={"present": 0, "placeholder": 0, "absent": 0, "unknown": 1}
    )
    if state == "withheld":
        assert errors_for(ITEM, doc) == {("not", "")}
    else:
        assert errors_for(ITEM, doc | {"with": 0, "of": 1}) == {("not", "")}


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"with": 3}, {("type", "with")}),
        ({"of": 124}, {("type", "of")}),
        ({"value": "present"}, {("type", "value")}),
        (
            {"counts": {"present": 3, "placeholder": 0, "absent": 0, "unknown": 0}},
            {("not", "")},
        ),
    ],
)
def test_a_withheld_row_counts_nothing(fields, expected):
    """Nothing a withheld row keeps off the page leaks through a count."""
    assert errors_for(ITEM, item("withheld", **fields)) == expected


def test_coverage_missing():
    doc = dataset_item(**{"with": None, "of": None})
    del doc["counts"]
    assert check_items([doc], "dataset") == [
        {"word": "coverage_missing", "at": "items/0"}
    ]


def test_a_dataset_scoped_element_states_one_of_one():
    assert check_items([item(**{"with": 1, "of": 1})], "dataset") == []


@pytest.mark.parametrize("state", STATES[1:])
def test_unmeasured_dataset_rows_need_no_coverage(state):
    assert check_items([item(state)], "dataset") == []


def test_findings_in_row_order_then_word_order():
    """Every row in order; each row's findings in the order of WORDS."""
    bad = dataset_item(id="metadata.participants", **{"with": 200})
    bad["counts"]["absent"] = 200
    items = [dataset_item(), bad, dataset_item()]
    assert check_items(items, "dataset") == [
        {"word": "with_exceeds_of", "at": "items/1"},
        {"word": "counts_exceed_of", "at": "items/1"},
        {"word": "row_repeated", "at": "items/2"},
    ]


def test_an_unknown_level_is_an_error():
    with pytest.raises(ValueError, match="level"):
        check_items([item()], "recording")


# ── The vectors ───────────────────────────────────────────────────────────


def _load_generator():
    path = ROOT / "scripts" / "generate_quality_vectors.py"
    spec = importlib.util.spec_from_file_location("generate_quality_vectors", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _vectors(name: str) -> dict:
    return json.loads((VECTORS / name).read_text(encoding="utf-8"))


def test_vectors_are_current():
    """The committed vectors are what the generator writes (its --check)."""
    generator = _load_generator()
    rendered = generator.render()
    assert {p.name for p in rendered} == {
        "quality-verdicts.v1.json",
        "item-checks.v1.json",
        "conformance-checks.v1.json",
    }
    for path, text in rendered.items():
        assert path.read_bytes() == text.encode("utf-8"), path.name
    assert generator.main(["--check"]) == 0


def test_check_reports_a_stale_file(tmp_path, monkeypatch, capsys):
    generator = _load_generator()
    stale = tmp_path / "item-checks.v1.json"
    stale.write_text("{}\n")
    monkeypatch.setattr(generator, "ITEM_CHECKS_PATH", stale)
    assert generator.main(["--check"]) == 1
    assert "item-checks.v1.json" in capsys.readouterr().err


def test_the_vector_formats():
    assert _vectors("quality-verdicts.v1.json")["format"] == "nemar.quality-verdicts.v1"
    checks = _vectors("item-checks.v1.json")
    assert checks["format"] == ITEM_CHECKS_FORMAT == "nemar.quality-item-checks.v1"
    for name in ("quality-verdicts.v1.json", "item-checks.v1.json"):
        cases = _vectors(name)["cases"]
        names = [c["name"] for c in cases]
        assert len(names) == len(set(names)), name


VERDICTS = _vectors("quality-verdicts.v1.json")["cases"]
ITEM_CHECKS = _vectors("item-checks.v1.json")["cases"]


@pytest.mark.parametrize("case", VERDICTS, ids=[c["name"] for c in VERDICTS])
def test_verdict_vectors_replay(case):
    errors = errors_for(SCHEMA_DIR / case["schema"], case["instance"])
    assert (not errors) == case["valid"]
    assert sorted(map(list, errors)) == case["errors"]


@pytest.mark.parametrize("case", ITEM_CHECKS, ids=[c["name"] for c in ITEM_CHECKS])
def test_item_check_vectors_replay(case):
    assert check_items(case["items"], case["level"]) == case["findings"]


def test_every_item_check_word_has_a_case():
    given = {f["word"] for c in ITEM_CHECKS for f in c["findings"]}
    assert given == set(WORDS)
    clean = [c for c in ITEM_CHECKS if not c["findings"]]
    assert {c["level"] for c in clean} == {"dataset", "record"}


def test_every_item_check_case_is_schema_valid():
    """The checks run after the schema: each case's rows pass it."""
    for case in ITEM_CHECKS:
        for row in case["items"]:
            assert errors_for(ITEM, row) == set(), case["name"]


@pytest.mark.parametrize(
    "schema",
    [
        "definitions/qualityState.schema.json",
        "definitions/qualityItemResult.schema.json",
        "definitions/qualityProvenance.schema.json",
        "definitions/qualityMetric.schema.json",
        "extensions/dataQuality.schema.json",
    ],
)
def test_each_definition_has_valid_and_refused_verdicts(schema):
    verdicts = {c["valid"] for c in VERDICTS if c["schema"] == schema}
    assert verdicts == {True, False}


SIGNAL_REFUSALS = {
    "metric_direction_up": ("enum", "direction"),
    "signal_of_negative": ("minimum", "recipes/nemar-floor/distributions/x/of"),
    "signal_category_trailing_space": (
        "pattern",
        "recipes/nemar-ica/categorical/nemar-quality:dominantClass/categories/0",
    ),
    "signal_iclabel_categories": (
        "const",
        "recipes/nemar-ica/categorical/nemar-quality:dominantClass/categories",
    ),
    "signal_not_processed_counts_65": (
        "maxItems",
        "recipes/nemar-floor/not_processed_counts",
    ),
    "signal_checkpoints_member": ("additionalProperties", "recipes/nemar-floor"),
    "signal_variance_when_nothing_summed": (
        "not",
        "recipes/nemar-ica/categorical/nemar-quality:dominantClass",
    ),
    "signal_rows_and_omitted_marker": ("not", "recipes/nemar-floor"),
}


@pytest.mark.parametrize("name", sorted(SIGNAL_REFUSALS))
def test_the_signal_axis_refusals_are_in_the_corpus(name):
    """The 0.8.0 members' refusals reach an ajv implementation through the
    verdict corpus, each for the one reason it covers."""
    case = next(c for c in VERDICTS if c["name"] == name)
    assert case["valid"] is False
    validator, path = SIGNAL_REFUSALS[name]
    if "/x/" in path:
        distribution = next(
            iter(case["instance"]["recipes"]["nemar-floor"]["distributions"])
        )
        path = path.replace("/x/", f"/{distribution}/")
    assert case["errors"] == [[validator, path]]


def test_the_signal_axis_members_are_valid_in_the_corpus():
    names = {c["name"]: c["valid"] for c in VERDICTS}
    for name in (
        "metric_direction_higher_better",
        "metric_no_direction",
        "signal_summary_members",
        "signal_summary_before_0_8_0",
        "signal_classifier_null",
        "signal_not_processed_counts_64",
        "signal_step_null",
        "signal_nothing_summed",
        "signal_rows_omitted_for_overflow",
    ):
        assert names[name] is True, name
