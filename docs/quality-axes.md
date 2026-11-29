# Quality Axes

neuroschema (from 0.7.0) defines the words a quality surface uses for the state of one element,
the shape of one element's result,
and three closed extension namespaces that carry those results:
`metadataQuality` (metadata completeness),
`annotationQuality` (events and Hierarchical Event Descriptors, HED)
and `conformance` (the pinned Brain Imaging Data Structure (BIDS) validator's result).
The signal axis is `dataQuality` ([Processing Extensions](processing-extensions.md));
0.8.0 adds the members it needs, described in [Signal axis](#signal-axis).
The axes are reported side by side and never combined: no namespace holds a score, a grade or a percentage.

This page is the normative text for `qualityState`, `qualityItemResult`, `qualityProvenance`,
the three namespaces, and the vectors in `quality/vectors/`.

## States

Each element of a dataset version, or of one recording, is in exactly one state
(`schema/definitions/qualityState.schema.json`):

| Word | Meaning |
|---|---|
| `measured` | the checker ran on this version and produced a value |
| `not_applicable` | a declared rule says the element does not apply to this modality or design |
| `not_supported` | no checker exists for this modality; nothing is pending |
| `not_processed` | a checker exists and has not run on this version |
| `not_computable` | the checker ran and a declared prerequisite was missing |
| `failed` | the checker ran and failed, with its public code |
| `unknown` | the checker could not decide |
| `withheld` | a value exists and a named rule keeps it off the page |

There is no `stale`, `partial` or in-progress state.
`stale` is derived on read and never stored:
a reader compares a record's provenance (its dataset version and checker version)
with the current dataset version and the producer's current checker version.
No stored or projected document carries a `stale` member, and a test holds every schema to that.
"Partial" is `measured` with `with` below `of`.
In-progress is not a public state.

`not_supported` is never shown as `not_processed`,
and `unknown` is never shown as absent or zero.

## Item results

A `qualityItemResult` (`schema/definitions/qualityItemResult.schema.json`) is one row per element:

| Member | Type | Meaning |
|---|---|---|
| `id` | string | the element's id in the producer's inventory (for NEMAR, `metadata.readme`); neuroschema does not list ids |
| `state` | `qualityState` | the element's state |
| `value` | `present`, `placeholder`, `absent` or null | the measured class; `placeholder` is `n/a`, empty or a known sentinel |
| `with` | integer or null | dataset level: the applicable recordings in the class `value` names; record level and `withheld`: null |
| `of` | integer or null | dataset level: the applicable recordings; record level and `withheld`: null |
| `counts` | optional object | dataset level and `measured` only: `{present, placeholder, absent, unknown}`, all four |
| `reason` | failure code or null | the state's public code |

The schema states the rules about one row:

- `value` is set exactly when `state` is `measured`;
- `counts` is carried only when `state` is `measured`;
- a `withheld` row carries no `value`, `with`, `of` or `counts`,
  so nothing a rule keeps off the page leaks through a count;
- `reason` is a code when `state` is `not_applicable`, `not_computable`, `failed`, `unknown` or `withheld`;
  null when `measured` or `not_processed`;
  either for `not_supported` (a datatype word is allowed);
- every member is required except `counts`, and the row is closed.

Which class a dataset row's `value` names (its headline class) is the writer's rule;
the schema binds only the shape.
Rows hold class words and counts, never values: no ages and no free text.

## Item checks

The rules across rows, and between a row and its namespace's level, are the item checks (`nemar.quality-item-checks.v1`).
`neuroschema.quality.check_items(items, level)` is the Python reference;
a writer runs them before it stores a document and a reader before it shows one, after the schema has passed.
Each finding is `{word, at}`, with `at` = `items/<index>`,
the rows in order and each row's findings in the order below;
an empty list passes.

| Word | Finding |
|---|---|
| `row_repeated` | a row whose `id` an earlier row has (one row per element, at both levels) |
| `counts_at_record_level` | a record-level row whose `with` or `of` is not null, or that carries `counts` |
| `coverage_missing` | a dataset-level `measured` row whose `with` and `of` are both null |
| `with_exceeds_of` | a dataset-level row whose `with` is greater than `of`, or where one of them is null and the other is not |
| `counts_exceed_of` | a dataset-level row whose four `counts` sum to more than `of`, or that carries `counts` while `of` is null |

## Levels

`metadataQuality` and `annotationQuality` have two levels, selected by `level`:

- `dataset`: one document per dataset version; each row counts that version's recordings
  (`with` of `of` applicable recordings, with optional `counts`), so a dataset-level number always carries its coverage.
  A `measured` row states both (`coverage_missing` otherwise);
  an element counted once per dataset, not per recording, states 1 of 1.
  An unmeasured row may leave both null;
- `record`: one document per recording; each row is that recording's class, with `with` and `of` null and no `counts`.

The two shapes are identical except `level`.
`conformance` has a dataset level only.

## Provenance

Every quality document carries a `qualityProvenance` block (`schema/definitions/qualityProvenance.schema.json`).
Every member is required, and nullable where it can be absent:

| Member | Meaning |
|---|---|
| `checker` | `{name, version}` of the checker that computed the record |
| `item_set_version` | the version of the item set measured; a string in `metadataQuality` and `annotationQuality` |
| `dataset_version` | the dataset version the record describes |
| `source_commit` | the 40-digit commit the checker read |
| `input_sha256` | SHA-256 of the checker's input; part of the stored record's key |
| `validator` | `{name, version}` of the validator the record relies on; set in `conformance` |
| `bids_schema_version` | the BIDS schema version the validator used; a string in `conformance` |
| `computed_at` | when the checker ran, a UTC timestamp ending in `Z` |

A store keys each record by dataset, dataset version, namespace, checker version and input digest,
so a new checker version adds a record and rewrites none.
A reader shows the newest checker's record for the current dataset version,
otherwise the newest earlier one, which it marks stale.

## Namespaces

All three are closed at their root and in every `$defs` entry,
and each is managed by the NEMAR backend ([Extension Managers](extension-managers.md)).

### metadataQuality

How well a dataset version's BIDS description supports reuse.
Members: `level`, `provenance` (with a string `item_set_version`), and `items`, at most 256 rows.
The producer's item set names the elements;
NEMAR's is declared in its own inventory and changes through reviewed pull requests.

### annotationQuality

Events and HED, as rungs of a ladder, each its own element:
C0 (task recordings have events), C1 (event codes are described),
C2 (HED is declared and present) and C3 (the HED is valid).
Members: those of `metadataQuality`, and an optional `hed` block,
`{validator_version, schema_versions}`, that names the HED validator's version (or null)
and the HED schema versions the dataset declares, at most 16.
How much and how richly a dataset is annotated (C4 and C5) is not defined yet.

### conformance

The pinned BIDS validator's result for one dataset version, a precondition line above the axes, not an axis.
Members: `level` (always `dataset`), `provenance` (with `validator` and `bids_schema_version` set),
`passed` (true exactly when `counts.error` is 0), `counts {error, warning}`,
`issues` (at most 512 entries of `{code, sub_code, severity, count}`, severity `error` or `warning`)
and `issues_truncated` (the issue codes left out past 512).
The privacy rule and the checks across members are below.

## Conformance checks

The schema states that `passed` is true exactly when `counts.error` is 0.
That the listed issues add up to `counts` compares members with each other, which no schema can state:
it is the conformance checks (`nemar.quality-conformance-checks.v1`), with the Python reference `neuroschema.quality.check_conformance(document)`.
A writer runs them before it stores a document and a reader before it shows one, after the schema has passed.
Each finding is `{word, at}`, the issues in order, then `counts/error`, then `counts/warning`, then `issues_truncated`;
an empty list passes.

| Word | Finding |
|---|---|
| `error_issue_when_passed` | an issue of severity `error` in a document whose `passed` is true (`at` = `issues/<index>`) |
| `issue_counts_mismatch` | the listed issues of one severity, summed over `count`, differ from `counts.<severity>` while `issues_truncated` is 0, or exceed it while issues were left out (`at` = `counts/<severity>`); or issues were left out and the occurrences the listed issues leave unexplained, summed over both severities, are fewer than `issues_truncated`, though each code left out occurred at least once (`at` = `issues_truncated`) |

## Conformance privacy

A `conformance` document holds codes, severities, counts and versions only.
It never holds a path, a file name or issue text:
the issue object is closed, so a `path`, `file` or `message` member is refused,
and `code` and `sub_code` are identifiers, not prose.
A dataset's file names and the validator's messages stay with the validator's own report.

## Signal axis

The signal axis is the `dataQuality` namespace, not a fourth quality namespace:
its rows are recipe metrics and their distributions, not item rows.
0.8.0 gives it what a quality surface needs to draw it beside the other axes,
each member optional so stored records stay valid
([Processing Extensions, Signal axis members](processing-extensions.md#signal-axis-members-080)):

- `direction` on each `qualityMetric`: `higher_better`, `lower_better` or `none`.
  It says which way is better, never where good starts: it is descriptive, not a threshold.
- coverage on each dataset distribution: `of`, the recordings the metric applies to,
  so a page says "`n` of `of`" as it does for an item row's `with` of `of`.
- class totals in `categorical`, first for the ICLabel classes:
  per class, the components counted and the mean over recordings of the variance they account for.
- `step` on each not-processed recording and the uncapped aggregate `not_processed_counts`,
  so a page can say how many recordings one step stopped (for example, the step that places electrode positions) even when the listing by path is capped.
  A run with more than 64 distinct rows writes `not_processed_counts_omitted: true` instead,
  so a page tells it from a summary written before 0.8.0.

The summary checks (`nemar.summary-checks.v1`) hold these members to one another and to the run's counts.

## Removed

`nemar.processed` and `nemar.hed_annotation`, deprecated in 0.7.0, are removed in 0.8.0:
nothing wrote or read them, and quality is reported by `metadataQuality`, `annotationQuality` and `dataQuality`.
The `nemar` namespace's root stays open, so a document that still carries them stays valid, unchecked.

## Vectors

`scripts/generate_quality_vectors.py` writes the three files in `quality/vectors/`;
`--check` fails when a committed file differs.

- `quality-verdicts.v1.json` (`nemar.quality-verdicts.v1`): instances of each quality schema, and of `qualityMetric` and `dataQuality` for the signal axis members, with jsonschema's verdict,
  on the binary64 reading JavaScript's `JSON.parse` gives.
  `schema` is a path under `schema/`; only `valid` binds an implementation.
  `scripts/ajv/check.ts` replays it with ajv in strict mode.
- `item-checks.v1.json` (`nemar.quality-item-checks.v1`): item lists with their level and the findings `check_items` gives.
  Every row is schema-valid.
- `conformance-checks.v1.json` (`nemar.quality-conformance-checks.v1`): conformance documents and the findings `check_conformance` gives.
  Every document is schema-valid.
