"""The quality namespaces metadataQuality, annotationQuality and conformance
(0.7.0), the deprecated nemar booleans, and docs/quality-axes.md.

Validates the examples and inline mutations of them against the schema files.
No mocks. Expected failures are asserted as (validator, path) pairs so a
negative test cannot pass for the wrong reason.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from neuroschema.quality import (
    CONFORMANCE_CHECKS_FORMAT,
    CONFORMANCE_WORDS,
    WORDS,
    check_conformance,
    check_items,
)
from neuroschema.validate import validate_document, validate_file
from tests.helpers import failures

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = ROOT / "schema"
EXTENSIONS = SCHEMA_DIR / "extensions"
EXAMPLES = ROOT / "examples"
DATASET_EXAMPLE = EXAMPLES / "dataset-quality-axes.json"
RECORD_EXAMPLE = EXAMPLES / "record-quality-axes.json"
SPEC = ROOT / "docs" / "quality-axes.md"
NAMESPACES = ("metadataQuality", "annotationQuality", "conformance")
CONDITIONS = {"allOf", "anyOf", "oneOf", "if", "then", "else", "not", "contains"}


def schema_path(ns: str) -> Path:
    return EXTENSIONS / f"{ns}.schema.json"


def errors_for(ns: str, instance) -> set[tuple[str, str]]:
    return failures(validate_document(instance, schema_path(ns)))


def example(path: Path, ns: str) -> dict:
    return copy.deepcopy(json.loads(path.read_text(encoding="utf-8"))["extensions"][ns])


def dataset(ns: str) -> dict:
    return example(DATASET_EXAMPLE, ns)


def record(ns: str) -> dict:
    return example(RECORD_EXAMPLE, ns)


# ── The examples ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("path", [DATASET_EXAMPLE, RECORD_EXAMPLE], ids=str)
def test_the_examples_validate_through_the_root(path):
    assert validate_file(path) == []


@pytest.mark.parametrize("path", [DATASET_EXAMPLE, RECORD_EXAMPLE], ids=str)
def test_the_examples_pass_the_item_checks(path):
    extensions = json.loads(path.read_text(encoding="utf-8"))["extensions"]
    for ns in ("metadataQuality", "annotationQuality"):
        entry = extensions[ns]
        assert check_items(entry["items"], entry["level"]) == [], ns


def test_the_examples_use_fictional_ids():
    dataset_doc = json.loads(DATASET_EXAMPLE.read_text(encoding="utf-8"))
    record_doc = json.loads(RECORD_EXAMPLE.read_text(encoding="utf-8"))
    assert dataset_doc["dataset_id"] == record_doc["dataset"] == "xx099999"
    assert set(dataset_doc["extensions"]) == set(NAMESPACES)
    assert set(record_doc["extensions"]) == {"metadataQuality", "annotationQuality"}


# ── Closed everywhere ─────────────────────────────────────────────────────


def _objects(node, path=""):
    """Every object shape that names properties, outside the conditions."""
    if isinstance(node, dict):
        if "properties" in node and node.get("type") == "object":
            yield path, node
        for key, value in node.items():
            if key not in CONDITIONS:
                yield from _objects(value, f"{path}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _objects(value, f"{path}/{index}")


@pytest.mark.parametrize("ns", NAMESPACES)
def test_each_namespace_is_closed_everywhere(ns):
    """Closed at the root, in every $defs entry and in every nested shape."""
    schema = json.loads(schema_path(ns).read_text(encoding="utf-8"))
    assert schema["additionalProperties"] is False
    shapes = list(_objects(schema))
    assert any(where.startswith("/$defs/") for where, _ in shapes)
    for where, node in shapes:
        closed = node.get("additionalProperties") is False
        keyed = "additionalProperties" in node and "propertyNames" in node
        assert closed or keyed, f"{ns}{where}"


@pytest.mark.parametrize("ns", NAMESPACES)
def test_a_stray_root_member_is_refused(ns):
    doc = dataset(ns) | {"stale": True}
    assert errors_for(ns, doc) == {("additionalProperties", "")}


@pytest.mark.parametrize("ns", ["metadataQuality", "annotationQuality"])
def test_a_stray_record_member_is_refused(ns):
    doc = record(ns) | {"score": 0.9}
    assert errors_for(ns, doc) == {("additionalProperties", "")}


# ── metadataQuality and annotationQuality ─────────────────────────────────


@pytest.mark.parametrize("ns", ["metadataQuality", "annotationQuality"])
@pytest.mark.parametrize("value", [None, 1])
def test_item_set_version_must_be_a_string(ns, value):
    doc = dataset(ns)
    doc["provenance"]["item_set_version"] = value
    assert ("type", "provenance/item_set_version") in errors_for(ns, doc)


@pytest.mark.parametrize("ns", ["metadataQuality", "annotationQuality"])
def test_items_hold_at_most_256_rows(ns):
    doc = dataset(ns)
    row = doc["items"][0]
    doc["items"] = [row | {"id": f"metadata.item{i}"} for i in range(257)]
    assert errors_for(ns, doc) == {("maxItems", "items")}
    doc["items"] = doc["items"][:256]
    assert errors_for(ns, doc) == set()


def test_a_record_level_with_the_dataset_shape_is_accepted():
    """The two shapes are identical in 0.7.0 except level."""
    doc = dataset("metadataQuality") | {"level": "record"}
    assert errors_for("metadataQuality", doc) == set()


@pytest.mark.parametrize("ns", ["metadataQuality", "annotationQuality"])
def test_an_unknown_level_is_refused(ns):
    doc = dataset(ns) | {"level": "recording"}
    assert errors_for(ns, doc) == {("enum", "level")}


@pytest.mark.parametrize("ns", ["metadataQuality", "annotationQuality"])
@pytest.mark.parametrize("member", ["level", "provenance", "items"])
def test_every_member_is_required(ns, member):
    doc = dataset(ns)
    del doc[member]
    assert ("required", "") in errors_for(ns, doc)


def test_a_bad_row_is_reported_at_its_path():
    doc = dataset("metadataQuality")
    doc["items"][1]["value"] = None
    assert errors_for("metadataQuality", doc) == {("type", "items/1/value")}


def test_metadata_quality_has_no_hed_block():
    doc = dataset("metadataQuality") | {
        "hed": {"validator_version": None, "schema_versions": []}
    }
    assert errors_for("metadataQuality", doc) == {("additionalProperties", "")}


def test_hed_schema_versions_hold_at_most_16():
    doc = dataset("annotationQuality")
    doc["hed"]["schema_versions"] = [f"8.{i}.0" for i in range(17)]
    assert errors_for("annotationQuality", doc) == {("maxItems", "hed/schema_versions")}


@pytest.mark.parametrize(
    ("hed", "expected"),
    [
        (
            {"validator_version": "0.6.0", "schema_versions": ["8.3.0", "sc:1.0.0"]},
            set(),
        ),
        ({"validator_version": None, "schema_versions": ["8.3.0\n"]}, {"pattern"}),
        ({"schema_versions": []}, {"required"}),
        (
            {"validator_version": None, "schema_versions": [], "x": 1},
            {"additionalProperties"},
        ),
    ],
)
def test_hed_block(hed, expected):
    doc = dataset("annotationQuality") | {"hed": hed}
    assert {v for v, _ in errors_for("annotationQuality", doc)} == expected


# ── conformance ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("member", ["path", "message", "file", "location"])
def test_an_issue_with_a_path_or_text_is_refused(member):
    doc = dataset("conformance")
    doc["issues"][0][member] = "sub-01/eeg/sub-01_task-rest_eeg.json"
    assert errors_for("conformance", doc) == {("additionalProperties", "issues/0")}


def test_severity_info_is_refused():
    doc = dataset("conformance")
    doc["issues"][0]["severity"] = "info"
    assert errors_for("conformance", doc) == {("enum", "issues/0/severity")}


def test_level_record_is_refused():
    doc = dataset("conformance") | {"level": "record"}
    assert errors_for("conformance", doc) == {("const", "level")}


def test_issues_hold_at_most_512():
    doc = dataset("conformance")
    issue = doc["issues"][0]
    doc["issues"] = [issue | {"code": f"CODE_{i}"} for i in range(513)]
    assert errors_for("conformance", doc) == {("maxItems", "issues")}


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("code", "sidecar_key", {("pattern", "issues/0/code")}),
        ("code", "README\n", {("pattern", "issues/0/code")}),
        ("sub_code", "Power Line", {("pattern", "issues/0/sub_code")}),
        ("count", 0, {("minimum", "issues/0/count")}),
    ],
)
def test_issue_members(field, value, expected):
    doc = dataset("conformance")
    doc["issues"][0][field] = value
    assert errors_for("conformance", doc) == expected


@pytest.mark.parametrize("member", ["validator", "bids_schema_version"])
def test_conformance_names_its_validator_and_bids_schema(member):
    doc = dataset("conformance")
    doc["provenance"][member] = None
    assert ("type", f"provenance/{member}") in errors_for("conformance", doc)


@pytest.mark.parametrize(
    ("errors", "passed", "valid"),
    [(0, True, True), (0, False, False), (3, False, True), (3, True, False)],
)
def test_passed_means_no_error(errors, passed, valid):
    doc = dataset("conformance")
    doc["counts"]["error"] = errors
    doc["passed"] = passed
    found = errors_for("conformance", doc)
    assert found == (set() if valid else {("const", "passed")})


# ── The deprecated nemar booleans ─────────────────────────────────────────


@pytest.mark.parametrize("member", ["processed", "hed_annotation"])
def test_the_booleans_are_deprecated_and_still_valid(member):
    schema = json.loads((EXTENSIONS / "nemar.schema.json").read_text())
    prop = schema["properties"][member]
    assert prop["deprecated"] is True
    assert prop["type"] == ["boolean", "null"]
    assert prop["description"].startswith(
        "Deprecated in 0.7.0 and removed in 0.8.0: nothing writes or reads it; "
        "quality is reported by the metadataQuality, annotationQuality and "
        "dataQuality namespaces."
    )
    for value in (True, False, None):
        doc = {"nemar": {member: value}}
        assert (
            validate_document(doc, EXTENSIONS / "extensionsContainer.schema.json") == []
        )


# ── The container and the managers ────────────────────────────────────────


def test_the_container_refs_each_namespace():
    container = json.loads((EXTENSIONS / "extensionsContainer.schema.json").read_text())
    for ns in NAMESPACES:
        assert container["properties"][ns]["$ref"] == f"../extensions/{ns}.schema.json"
        assert container["properties"][ns]["description"]
        assert container["x-extension-managers"][ns] == {
            "manager": "nemar-api",
            "collection": f"ext_{ns}",
        }


def test_an_embedded_namespace_error_is_reported_at_its_path():
    doc = json.loads(DATASET_EXAMPLE.read_text(encoding="utf-8"))
    doc["extensions"]["conformance"]["issues"][0]["message"] = "text"
    found = failures(validate_document(doc))
    assert ("additionalProperties", "extensions/conformance/issues/0") in found


# ── docs/quality-axes.md ──────────────────────────────────────────────────


def _section(heading: str) -> str:
    return SPEC.read_text(encoding="utf-8").split(heading, 1)[1].split("\n## ", 1)[0]


def test_the_state_table_is_the_enum():
    states = json.loads(
        (SCHEMA_DIR / "definitions" / "qualityState.schema.json").read_text()
    )["enum"]
    documented = re.findall(r"^\| `([a-z_]+)` \|", _section("## States"), re.M)
    assert documented == states


def test_the_item_check_table_is_the_reference():
    documented = re.findall(r"^\| `([a-z_]+)` \|", _section("## Item checks"), re.M)
    assert tuple(documented) == WORDS


def test_the_vectors_name_the_spec():
    for name in (
        "quality-verdicts.v1.json",
        "item-checks.v1.json",
        "conformance-checks.v1.json",
    ):
        vectors = json.loads((ROOT / "quality" / "vectors" / name).read_text())
        assert (ROOT / vectors["spec"]).resolve() == SPEC


@pytest.mark.parametrize("ns", NAMESPACES)
def test_every_namespace_has_valid_and_refused_verdicts(ns):
    cases = json.loads(
        (ROOT / "quality" / "vectors" / "quality-verdicts.v1.json").read_text()
    )["cases"]
    verdicts = {
        c["valid"] for c in cases if c["schema"] == f"extensions/{ns}.schema.json"
    }
    assert verdicts == {True, False}


def test_the_docs_link_the_page():
    assert "docs/quality-axes.md" in (ROOT / "README.md").read_text()
    assert "docs/quality-axes.md" in (ROOT / "CLAUDE.md").read_text()


def test_the_conformance_privacy_rule_is_documented():
    section = _section("## Conformance privacy")
    assert "never" in section and "path" in section and "issue text" in section


@pytest.mark.parametrize("core", ["dataset", "record"])
def test_the_quality_files_are_reachable_from_core(core):
    """A bundle that walks refs from the core roots carries every quality file."""
    from tests.test_processing_extensions import _reachable

    reachable = _reachable(SCHEMA_DIR / "core" / f"{core}.schema.json")
    assert reachable >= {
        "qualityState.schema.json",
        "qualityItemResult.schema.json",
        "qualityProvenance.schema.json",
        *(f"{ns}.schema.json" for ns in NAMESPACES),
    }


# ── Conformance checks ────────────────────────────────────────────────────

CONFORMANCE_CHECKS = json.loads(
    (ROOT / "quality" / "vectors" / "conformance-checks.v1.json").read_text()
)


@pytest.mark.parametrize("case", CONFORMANCE_CHECKS["cases"], ids=lambda c: c["name"])
def test_conformance_check_vectors_replay(case):
    assert check_conformance(case["document"]) == case["findings"]
    assert errors_for("conformance", case["document"]) == set()


def test_conformance_check_vector_file():
    assert CONFORMANCE_CHECKS["format"] == CONFORMANCE_CHECKS_FORMAT
    given = {f["word"] for c in CONFORMANCE_CHECKS["cases"] for f in c["findings"]}
    assert given == set(CONFORMANCE_WORDS)


def test_the_example_passes_the_conformance_checks():
    assert check_conformance(dataset("conformance")) == []


def test_an_error_issue_with_passed_true_is_refused():
    """The schema allows passed true with counts.error 0; the check refuses
    an error-severity issue listed beside it."""
    doc = dataset("conformance")
    doc["issues"].append(doc["issues"][0] | {"severity": "error", "count": 1})
    assert errors_for("conformance", doc) == set()
    assert check_conformance(doc) == [
        {"word": "error_issue_when_passed", "at": "issues/2"},
        {"word": "issue_counts_mismatch", "at": "counts/error"},
    ]


@pytest.mark.parametrize(
    ("warning", "truncated", "findings"),
    [
        (5, 0, []),
        (6, 0, ["counts/warning"]),
        (4, 0, ["counts/warning"]),
        (9, 2, []),
        (7, 2, []),
        (5, 1, ["issues_truncated"]),
        (7, 3, ["issues_truncated"]),
        (4, 2, ["counts/warning", "issues_truncated"]),
    ],
)
def test_issues_add_up_to_counts(warning, truncated, findings):
    doc = dataset("conformance")
    doc["counts"]["warning"] = warning
    doc["issues_truncated"] = truncated
    assert [f["at"] for f in check_conformance(doc)] == findings


def test_the_conformance_check_table_is_the_reference():
    documented = re.findall(
        r"^\| `([a-z_]+)` \|", _section("## Conformance checks"), re.M
    )
    assert tuple(documented) == CONFORMANCE_WORDS
