"""Write the quality vectors from the cases here.

Writes ``quality/vectors/quality-verdicts.v1.json`` (each instance's verdict,
from jsonschema, on the binary64 reading JSON.parse gives) and
``quality/vectors/item-checks.v1.json`` (each item list's findings, from the
Python reference ``neuroschema.quality.check_items``) and
``quality/vectors/conformance-checks.v1.json`` (each conformance document's
findings, from ``neuroschema.quality.check_conformance``). ``docs/quality-axes.md``
says how an implementation replays them.

Usage::

    uv run python scripts/generate_quality_vectors.py           # write the files
    uv run python scripts/generate_quality_vectors.py --check   # fail if any differs
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

from neuroschema.quality import (
    CONFORMANCE_CHECKS_FORMAT,
    ITEM_CHECKS_FORMAT,
    check_conformance,
    check_items,
)
from neuroschema.views.models import schema_validator

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "quality" / "vectors"
VERDICTS_PATH = VECTORS / "quality-verdicts.v1.json"
ITEM_CHECKS_PATH = VECTORS / "item-checks.v1.json"
CONFORMANCE_CHECKS_PATH = VECTORS / "conformance-checks.v1.json"
VERDICTS_FORMAT = "nemar.quality-verdicts.v1"
SPEC = "docs/quality-axes.md"
SAFE = 2**53 - 1

STATE = "definitions/qualityState.schema.json"
ITEM = "definitions/qualityItemResult.schema.json"
PROVENANCE = "definitions/qualityProvenance.schema.json"
METADATA = "extensions/metadataQuality.schema.json"
ANNOTATION = "extensions/annotationQuality.schema.json"
CONFORMANCE = "extensions/conformance.schema.json"
METRIC = "definitions/qualityMetric.schema.json"
DATA_QUALITY = "extensions/dataQuality.schema.json"
PROCESSING_EXAMPLE = ROOT / "examples" / "dataset-ds002718-processing.json"
DATASET_EXAMPLE = ROOT / "examples" / "dataset-quality-axes.json"
RECORD_EXAMPLE = ROOT / "examples" / "record-quality-axes.json"
NEEDS_REASON = ("not_applicable", "not_computable", "failed", "unknown", "withheld")


# ── Building rows ─────────────────────────────────────────────────────────


def item(state: str = "measured", **fields) -> dict:
    """A record-level row in ``state``, with its value and reason rules met."""
    base = {
        "id": "metadata.readme",
        "state": state,
        "value": "present" if state == "measured" else None,
        "with": None,
        "of": None,
        "reason": "no_events" if state in NEEDS_REASON else None,
    }
    return base | fields


def counts(present=30, placeholder=4, absent=88, unknown=2) -> dict:
    return {
        "present": present,
        "placeholder": placeholder,
        "absent": absent,
        "unknown": unknown,
    }


def dataset_item(**fields) -> dict:
    """A clean dataset-level row: 30 of 124 applicable recordings present."""
    return item(**{"with": 30, "of": 124, "counts": counts()} | fields)


def without(document: dict, member: str) -> dict:
    out = copy.deepcopy(document)
    del out[member]
    return out


def provenance(**fields) -> dict:
    base = {
        "checker": {"name": "nemar-metadata", "version": "1.0.0"},
        "item_set_version": "1",
        "dataset_version": "1.0.0",
        "source_commit": "0123456789abcdef0123456789abcdef01234567",
        "input_sha256": "a" * 64,
        "validator": {"name": "@bids/validator", "version": "2.0.6"},
        "bids_schema_version": "1.10.0",
        "computed_at": "2026-11-28T12:00:00Z",
    }
    return base | fields


# ── Verdict cases: (schema, name, covers, instance) ───────────────────────


def state_verdicts() -> list[tuple]:
    words = [
        "measured",
        "not_applicable",
        "not_supported",
        "not_processed",
        "not_computable",
        "failed",
        "unknown",
        "withheld",
    ]
    cases = [(STATE, f"state_{w}", f"The state word {w}.", w) for w in words]
    return [
        *cases,
        (STATE, "state_stale", "stale is derived on read, never a state.", "stale"),
        (STATE, "state_partial", "partial is measured with low coverage.", "partial"),
        (STATE, "state_capitalized", "The words are lowercase.", "Measured"),
    ]


def item_verdicts() -> list[tuple]:
    cases = [
        (ITEM, f"item_measured_{v}", f"measured with value {v}.", item(value=v))
        for v in ("present", "placeholder", "absent")
    ]
    cases += [
        (ITEM, f"item_{s}", f"{s} with a reason and no value.", item(s))
        for s in NEEDS_REASON
    ]
    cases += [
        (
            ITEM,
            "item_not_processed",
            "not_processed: no value, no reason.",
            item("not_processed"),
        ),
        (
            ITEM,
            "item_not_supported_no_reason",
            "not_supported with no reason.",
            item("not_supported"),
        ),
        (
            ITEM,
            "item_not_supported_datatype",
            "not_supported with a datatype word.",
            item("not_supported", reason="meg"),
        ),
        (
            ITEM,
            "item_value_unmeasured",
            "A value with a state other than measured.",
            item("not_processed", value="absent"),
        ),
        (
            ITEM,
            "item_measured_no_value",
            "measured with a null value.",
            item(value=None),
        ),
        (
            ITEM,
            "item_value_word",
            "A value outside the three classes.",
            item(value="n/a"),
        ),
        (
            ITEM,
            "item_failed_no_reason",
            "failed with a null reason.",
            item("failed", reason=None),
        ),
        (
            ITEM,
            "item_withheld_no_reason",
            "withheld with a null reason.",
            item("withheld", reason=None),
        ),
        (
            ITEM,
            "item_measured_reason",
            "measured with a reason.",
            item(reason="load_failed"),
        ),
        (
            ITEM,
            "item_not_processed_reason",
            "not_processed with a reason.",
            item("not_processed", reason="queued"),
        ),
        (
            ITEM,
            "item_unknown_member",
            "A member the shape does not define.",
            item(stale=True),
        ),
        (
            ITEM,
            "item_missing_reason",
            "reason is required, even when null.",
            without(item(), "reason"),
        ),
        (ITEM, "item_with_negative", "A negative with.", dataset_item(**{"with": -1})),
        (
            ITEM,
            "item_with_beyond_2_53",
            "A with above 2^53 - 1.",
            dataset_item(**{"with": SAFE + 1}),
        ),
        (
            ITEM,
            "item_with_fraction",
            "A fractional with.",
            dataset_item(**{"with": 1.5}),
        ),
        (
            ITEM,
            "item_id_trailing_newline",
            "An id with a trailing newline.",
            item(id="metadata.readme\n"),
        ),
        (
            ITEM,
            "item_id_uppercase_axis",
            "An id whose first segment is uppercase.",
            item(id="Metadata.readme"),
        ),
        (
            ITEM,
            "item_id_dollar",
            "An id with a $, unsafe as a document key.",
            item(id="metadata.read$me"),
        ),
        (
            ITEM,
            "item_id_one_segment",
            "An id with no element segment.",
            item(id="metadata"),
        ),
        (
            ITEM,
            "item_dataset_counts",
            "A dataset row with all four counts.",
            dataset_item(),
        ),
        (
            ITEM,
            "item_counts_three",
            "counts with three members.",
            dataset_item(counts=without(counts(), "unknown")),
        ),
        (
            ITEM,
            "item_counts_fifth",
            "counts with a fifth member.",
            dataset_item(counts=counts() | {"not_computable": 0}),
        ),
        (
            ITEM,
            "item_counts_negative",
            "A negative count.",
            dataset_item(counts=counts(absent=-1)),
        ),
        (
            ITEM,
            "item_record_unmeasured_counts",
            "A record-level not_processed row with counts: only measured rows "
            "carry counts.",
            item("not_processed", counts=counts(0, 0, 0, 1)),
        ),
        (
            ITEM,
            "item_not_applicable_counts",
            "Counts on a not_applicable row.",
            item(
                "not_applicable", **{"with": 0, "of": 124}, counts=counts(0, 0, 0, 124)
            ),
        ),
        (
            ITEM,
            "item_not_supported_counts",
            "Counts on a not_supported row.",
            item(
                "not_supported", **{"with": 0, "of": 124}, counts=counts(0, 0, 0, 124)
            ),
        ),
        (
            ITEM,
            "item_failed_counts",
            "Counts on a failed row.",
            item("failed", **{"with": 0, "of": 124}, counts=counts(0, 0, 0, 124)),
        ),
        (
            ITEM,
            "item_withheld_with",
            "A withheld row with with: nothing kept off the page is counted.",
            item("withheld", **{"with": 3, "of": None}),
        ),
        (
            ITEM,
            "item_withheld_of",
            "A withheld row with of.",
            item("withheld", of=124),
        ),
        (
            ITEM,
            "item_withheld_counts",
            "A withheld row with counts.",
            item("withheld", counts=counts(3, 0, 0, 0)),
        ),
        (
            ITEM,
            "item_withheld_value",
            "A withheld row with a value.",
            item("withheld", value="present"),
        ),
        (
            ITEM,
            "item_counts_fraction",
            "A fractional count.",
            dataset_item(counts=counts(absent=0.5)),
        ),
    ]
    return cases


def provenance_verdicts() -> list[tuple]:
    nulls = provenance(
        item_set_version=None,
        dataset_version=None,
        source_commit=None,
        validator=None,
        bids_schema_version=None,
    )
    return [
        (PROVENANCE, "provenance", "A full provenance block.", provenance()),
        (PROVENANCE, "provenance_nulls", "Every nullable member null.", nulls),
        (
            PROVENANCE,
            "provenance_nanoseconds",
            "computed_at with nine digits.",
            provenance(computed_at="2026-11-28T12:00:00.123456789Z"),
        ),
        (
            PROVENANCE,
            "provenance_no_z",
            "computed_at without Z.",
            provenance(computed_at="2026-11-28T12:00:00"),
        ),
        (
            PROVENANCE,
            "provenance_commit_39",
            "source_commit of 39 hex digits.",
            provenance(source_commit="0" * 39),
        ),
        (
            PROVENANCE,
            "provenance_no_input_sha256",
            "input_sha256 missing.",
            without(provenance(), "input_sha256"),
        ),
        (
            PROVENANCE,
            "provenance_validator_member",
            "A validator with a path.",
            provenance(
                validator={"name": "@bids/validator", "version": "2", "path": "/x"}
            ),
        ),
    ]


def _example(path: Path, ns: str, **changes) -> dict:
    """The example's entry for one namespace, with members replaced."""
    entry = json.loads(path.read_text(encoding="utf-8"))["extensions"][ns]
    return copy.deepcopy(entry) | changes


def _edited(entry: dict, path: str, value) -> dict:
    """The entry with the member at a slash path replaced."""
    out = copy.deepcopy(entry)
    *parents, last = path.split("/")
    node = out
    for part in parents:
        node = node[int(part)] if isinstance(node, list) else node[part]
    if isinstance(node, list):
        node[int(last)] = value
    else:
        node[last] = value
    return out


def namespace_verdicts() -> list[tuple]:
    metadata = _example(DATASET_EXAMPLE, "metadataQuality")
    annotation = _example(DATASET_EXAMPLE, "annotationQuality")
    conformance = _example(DATASET_EXAMPLE, "conformance")
    row = metadata["items"][0]
    rows = [row | {"id": f"metadata.item{i}"} for i in range(257)]
    issue = conformance["issues"][0]
    return [
        (METADATA, "metadata_dataset", "The example's dataset entry.", metadata),
        (
            METADATA,
            "metadata_record",
            "The example's record entry.",
            _example(RECORD_EXAMPLE, "metadataQuality"),
        ),
        (
            METADATA,
            "metadata_record_dataset_shape",
            "level record with the dataset shape: identical in 0.7.0.",
            metadata | {"level": "record"},
        ),
        (
            METADATA,
            "metadata_unknown_level",
            "A level that is neither.",
            metadata | {"level": "recording"},
        ),
        (
            METADATA,
            "metadata_stray_member",
            "A member beside the three.",
            metadata | {"score": 0.9},
        ),
        (
            METADATA,
            "metadata_item_set_null",
            "item_set_version null.",
            _edited(metadata, "provenance/item_set_version", None),
        ),
        (METADATA, "metadata_items_257", "257 rows.", metadata | {"items": rows}),
        (METADATA, "metadata_items_256", "256 rows.", metadata | {"items": rows[:256]}),
        (
            METADATA,
            "metadata_hed",
            "A hed block, which is annotationQuality's.",
            metadata | {"hed": annotation["hed"]},
        ),
        (ANNOTATION, "annotation_dataset", "The example's dataset entry.", annotation),
        (
            ANNOTATION,
            "annotation_record",
            "The example's record entry.",
            _example(RECORD_EXAMPLE, "annotationQuality"),
        ),
        (
            ANNOTATION,
            "annotation_hed_versions",
            "A hed block with two schemas.",
            annotation
            | {
                "hed": {
                    "validator_version": "0.6.0",
                    "schema_versions": ["8.3.0", "sc:1.0.0"],
                }
            },
        ),
        (
            ANNOTATION,
            "annotation_hed_17",
            "17 HED schema versions.",
            _edited(annotation, "hed/schema_versions", [f"8.{i}.0" for i in range(17)]),
        ),
        (CONFORMANCE, "conformance", "The example's entry.", conformance),
        (
            CONFORMANCE,
            "conformance_failed",
            "Errors and passed false.",
            conformance | {"passed": False, "counts": {"error": 2, "warning": 5}},
        ),
        (
            CONFORMANCE,
            "conformance_passed_with_errors",
            "Errors and passed true.",
            conformance | {"counts": {"error": 2, "warning": 5}},
        ),
        (
            CONFORMANCE,
            "conformance_issue_path",
            "An issue with a path.",
            _edited(conformance, "issues/0", issue | {"path": "sub-01/eeg"}),
        ),
        (
            CONFORMANCE,
            "conformance_issue_message",
            "An issue with its text.",
            _edited(conformance, "issues/0", issue | {"message": "text"}),
        ),
        (
            CONFORMANCE,
            "conformance_severity_info",
            "Severity info.",
            _edited(conformance, "issues/0/severity", "info"),
        ),
        (
            CONFORMANCE,
            "conformance_level_record",
            "level record.",
            conformance | {"level": "record"},
        ),
        (
            CONFORMANCE,
            "conformance_no_validator",
            "provenance.validator null.",
            _edited(conformance, "provenance/validator", None),
        ),
    ]


def _without_rows(summary: dict) -> dict:
    """The summary with nemar-floor's not_processed_counts left out."""
    out = copy.deepcopy(summary)
    del out["recipes"]["nemar-floor"]["not_processed_counts"]
    return out


def signal_verdicts() -> list[tuple]:
    """The signal axis (dataQuality and qualityMetric) members of 0.8.0."""
    metric = {
        "value": 93.2,
        "unit": "%",
        "description": "Share of samples kept after bad-window rejection.",
        "bounds": {"min": 0, "max": 100},
        "recipe": {"name": "nemar-floor", "version": "1.0.0"},
    }
    summary = _example(PROCESSING_EXAMPLE, "dataQuality")
    floor = "recipes/nemar-floor"
    classes = "recipes/nemar-ica/categorical/nemar-quality:dominantClass"
    first = next(iter(summary["recipes"]["nemar-floor"]["distributions"]))
    row = summary["recipes"]["nemar-floor"]["not_processed_counts"][0]
    before = copy.deepcopy(summary)
    for entry in before["recipes"].values():
        entry.pop("categorical", None)
        entry.pop("not_processed_counts")
        for distribution in entry["distributions"].values():
            del distribution["of"]
        for listed in entry["not_processed"]:
            del listed["step"]
    totals = summary["recipes"]["nemar-ica"]["categorical"][
        "nemar-quality:dominantClass"
    ]
    cases = [
        (METRIC, f"metric_direction_{w}", f"direction {w}.", metric | {"direction": w})
        for w in ("higher_better", "lower_better", "none")
    ]
    return [
        *cases,
        (METRIC, "metric_no_direction", "No direction: optional.", metric),
        (METRIC, "metric_direction_up", "direction up.", metric | {"direction": "up"}),
        (
            DATA_QUALITY,
            "signal_summary_members",
            "The dataset example: coverage, class totals, steps and step counts.",
            summary,
        ),
        (
            DATA_QUALITY,
            "signal_summary_before_0_8_0",
            "A summary stored before 0.8.0, with none of the members.",
            before,
        ),
        (
            DATA_QUALITY,
            "signal_of_negative",
            "Coverage of -1.",
            _edited(summary, f"{floor}/distributions/{first}/of", -1),
        ),
        (
            DATA_QUALITY,
            "signal_category_trailing_space",
            "A category ending in a space, under a classifier that leaves them open.",
            _edited(
                summary,
                classes,
                totals
                | {
                    "classifier": "mine",
                    "categories": ["Brain ", *totals["categories"][1:]],
                },
            ),
        ),
        (
            DATA_QUALITY,
            "signal_iclabel_categories",
            "ICLabel with a category it does not have.",
            _edited(summary, f"{classes}/categories/6", "Unknown"),
        ),
        (
            DATA_QUALITY,
            "signal_classifier_null",
            "Class totals no classifier produced, without variance.",
            _edited(
                summary,
                classes,
                totals | {"classifier": None, "mean_summed_variance_pct": None},
            ),
        ),
        (
            DATA_QUALITY,
            "signal_not_processed_counts_64",
            "64 not-processed rows.",
            _edited(summary, f"{floor}/not_processed_counts", [row] * 64),
        ),
        (
            DATA_QUALITY,
            "signal_not_processed_counts_65",
            "65 not-processed rows.",
            _edited(summary, f"{floor}/not_processed_counts", [row] * 65),
        ),
        (
            DATA_QUALITY,
            "signal_step_null",
            "A not-processed entry and row with no step.",
            _edited(
                _edited(summary, f"{floor}/not_processed/0/step", None),
                f"{floor}/not_processed_counts/0/step",
                None,
            ),
        ),
        (
            DATA_QUALITY,
            "signal_nothing_summed",
            "Class totals with no recording summed and no variance member.",
            _edited(
                summary,
                classes,
                {k: v for k, v in totals.items() if k != "mean_summed_variance_pct"}
                | {"n": 0, "counts": [0] * 7},
            ),
        ),
        (
            DATA_QUALITY,
            "signal_variance_when_nothing_summed",
            "A variance member, even null, with no recording summed.",
            _edited(
                summary,
                classes,
                totals | {"n": 0, "counts": [0] * 7, "mean_summed_variance_pct": None},
            ),
        ),
        (
            DATA_QUALITY,
            "signal_rows_omitted_for_overflow",
            "Rows left out for overflow, marked.",
            _edited(
                _without_rows(summary),
                f"{floor}/not_processed_counts_omitted",
                True,
            ),
        ),
        (
            DATA_QUALITY,
            "signal_rows_and_omitted_marker",
            "The overflow marker beside the rows.",
            _edited(summary, f"{floor}/not_processed_counts_omitted", True),
        ),
        (
            DATA_QUALITY,
            "signal_checkpoints_member",
            "A checkpoints member: per-checkpoint counts live in processing.",
            _edited(
                summary,
                f"{floor}/checkpoints",
                {"import": {"passed": 17, "failed": 1, "skipped": 0, "total": 18}},
            ),
        ),
    ]


def verdict_cases() -> list[tuple]:
    return [
        *state_verdicts(),
        *item_verdicts(),
        *provenance_verdicts(),
        *namespace_verdicts(),
        *signal_verdicts(),
    ]


def _errors(validator, instance) -> list[list[str]]:
    pairs = {
        (e.validator, "/".join(str(p) for p in e.absolute_path))
        for e in validator.iter_errors(instance)
    }
    return [list(pair) for pair in sorted(pairs)]


def verdicts() -> dict:
    cases = []
    for schema, name, covers, instance in verdict_cases():
        errors = _errors(schema_validator(schema), instance)
        cases.append(
            {
                "name": name,
                "covers": covers,
                "schema": schema,
                "instance": instance,
                "valid": not errors,
                "errors": errors,
            }
        )
    return {
        "format": VERDICTS_FORMAT,
        "spec": SPEC,
        "description": (
            "Quality states, item results, provenance blocks, quality namespaces "
            "and the signal axis members of dataQuality and qualityMetric "
            "with jsonschema's verdicts, for an implementation that checks them "
            "with another engine. schema is a path under schema/. Each verdict is "
            "on the binary64 reading of the instance, as JSON.parse reads it. Only "
            "valid binds an implementation; errors list each failing keyword and "
            "instance path jsonschema reports."
        ),
        "cases": cases,
    }


# ── Item-check cases: (name, covers, level, items) ────────────────────────


def item_check_cases() -> list[tuple]:
    bad = dataset_item(id="metadata.participants", **{"with": 200})
    bad["counts"] = counts(absent=200)
    return [
        (
            "clean_dataset",
            "A clean dataset row with counts: 30 of 124.",
            "dataset",
            [dataset_item()],
        ),
        (
            "clean_dataset_no_counts",
            "A clean dataset row without counts.",
            "dataset",
            [without(dataset_item(), "counts")],
        ),
        (
            "clean_record",
            "A clean record-level list.",
            "record",
            [
                item(),
                item("not_supported", id="signal.lineNoiseAfterDb"),
                item("not_applicable", id="annotation.c0_events"),
            ],
        ),
        (
            "finding_row_repeated",
            "Two rows for one element.",
            "record",
            [item(), item(value="absent")],
        ),
        (
            "finding_counts_at_record_level",
            "A record-level row with with and of.",
            "record",
            [item(**{"with": 1, "of": 1})],
        ),
        (
            "record_counts",
            "A record-level row with counts.",
            "record",
            [item(counts=counts(1, 0, 0, 0))],
        ),
        (
            "finding_with_exceeds_of",
            "with greater than of.",
            "dataset",
            [without(dataset_item(**{"with": 125}), "counts")],
        ),
        (
            "with_without_of",
            "with set and of null.",
            "dataset",
            [without(dataset_item(of=None), "counts")],
        ),
        (
            "finding_counts_exceed_of",
            "Counts summing to 125 of 124.",
            "dataset",
            [dataset_item(counts=counts(absent=89))],
        ),
        (
            "counts_without_of",
            "Counts with with and of null.",
            "dataset",
            [dataset_item(**{"with": None, "of": None})],
        ),
        (
            "finding_coverage_missing",
            "A measured dataset row with with and of both null.",
            "dataset",
            [without(dataset_item(**{"with": None, "of": None}), "counts")],
        ),
        (
            "dataset_scoped_element",
            "An element counted once per dataset states 1 of 1.",
            "dataset",
            [item(**{"with": 1, "of": 1})],
        ),
        (
            "dataset_unmeasured_rows",
            "not_supported, not_applicable, not_processed and withheld rows at "
            "dataset level, with null with and of: no finding.",
            "dataset",
            [
                item("not_supported", id="signal.lineNoiseAfterDb"),
                item("not_applicable", id="annotation.c0_events"),
                item("not_processed", id="metadata.readability"),
                item("withheld", id="metadata.ethicsApproval"),
            ],
        ),
        (
            "measured_counts_beside_failed",
            "A measured row with counts beside a failed row without: no finding.",
            "dataset",
            [dataset_item(), item("failed", id="metadata.participants")],
        ),
        (
            "repeated_and_with_exceeds_of",
            "A repeated row whose with also exceeds of: row_repeated first.",
            "dataset",
            [dataset_item(), without(dataset_item(**{"with": 125}), "counts")],
        ),
        (
            "every_finding_in_order",
            "Rows in order, each row's words in order.",
            "dataset",
            [dataset_item(), bad, dataset_item()],
        ),
    ]


def item_checks() -> dict:
    return {
        "format": ITEM_CHECKS_FORMAT,
        "spec": SPEC,
        "description": (
            "The rules of a quality namespace's items that JSON Schema cannot "
            "state. For each case, run the item checks on items at level and "
            "compare the findings: each {word, at}, at = items/<index>, the rows in "
            "order and each row's words in the order the spec lists them; an empty "
            "list passes. Every row is schema-valid."
        ),
        "cases": [
            {
                "name": name,
                "covers": covers,
                "level": level,
                "items": items,
                "findings": check_items(items, level),
            }
            for name, covers, level, items in item_check_cases()
        ],
    }


def conformance_check_cases() -> list[tuple]:
    base = _example(DATASET_EXAMPLE, "conformance")
    warning = base["issues"][0]
    error = warning | {"code": "JSON_INVALID", "sub_code": None, "severity": "error"}
    failed = base | {
        "passed": False,
        "counts": {"error": 2, "warning": 5},
        "issues": [error | {"count": 2}, *base["issues"]],
    }
    return [
        ("example", "The example: 0 errors, 5 warnings over two codes.", base),
        ("failed", "Two errors listed and counted, passed false.", failed),
        (
            "finding_error_issue_when_passed",
            "An error issue in a document that says it passed, with counts.error 0: "
            "the issue, then the error count it does not add up to.",
            base | {"issues": [*base["issues"], error | {"count": 1}]},
        ),
        (
            "finding_issue_counts_mismatch",
            "Listed warnings sum to 5, counts.warning says 6, nothing left out.",
            base | {"counts": {"error": 0, "warning": 6}},
        ),
        (
            "truncated_under",
            "Issues left out: listed warnings (5) under counts.warning (9) pass.",
            base | {"counts": {"error": 0, "warning": 9}, "issues_truncated": 3},
        ),
        (
            "truncated_equal_counts",
            "Issues left out, yet the listed issues already explain every count: "
            "a code left out occurred at least once, so this cannot happen.",
            base | {"issues_truncated": 1},
        ),
        (
            "truncated_room_short",
            "Three codes left out, but the counts leave room for two occurrences.",
            base | {"counts": {"error": 0, "warning": 7}, "issues_truncated": 3},
        ),
        (
            "truncated_room_exact",
            "Two codes left out and room for exactly two occurrences.",
            base | {"counts": {"error": 0, "warning": 7}, "issues_truncated": 2},
        ),
        (
            "truncated_over",
            "Issues left out, yet listed warnings (5) exceed counts.warning (4).",
            base | {"counts": {"error": 0, "warning": 4}, "issues_truncated": 1},
        ),
    ]


def conformance_checks() -> dict:
    return {
        "format": CONFORMANCE_CHECKS_FORMAT,
        "spec": SPEC,
        "description": (
            "The rule of a conformance document that JSON Schema cannot state: "
            "its issues add up to its counts. For each case, run the conformance "
            "checks on document and compare the findings: each {word, at}, the "
            "issues in order, then counts/error, then counts/warning, then "
            "issues_truncated; an empty "
            "list passes. Every document is schema-valid."
        ),
        "cases": [
            {
                "name": name,
                "covers": covers,
                "document": document,
                "findings": check_conformance(document),
            }
            for name, covers, document in conformance_check_cases()
        ],
    }


def render() -> dict[Path, str]:
    """The text of each vectors file."""
    return {
        VERDICTS_PATH: json.dumps(verdicts(), indent=2) + "\n",
        ITEM_CHECKS_PATH: json.dumps(item_checks(), indent=2) + "\n",
        CONFORMANCE_CHECKS_PATH: json.dumps(conformance_checks(), indent=2) + "\n",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--check", action="store_true", help="fail if a committed file differs"
    )
    args = parser.parse_args(argv)
    stale = []
    for path, text in render().items():
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                stale.append(path.name)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    if stale:
        print(
            "Out of date; run scripts/generate_quality_vectors.py: " + ", ".join(stale),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
