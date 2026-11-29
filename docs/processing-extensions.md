# Processing extensions: dataQuality, processing and signalJourney

These three namespaces (neuroschema 0.5.0; record-level views from 0.6.0; the signal axis members of the dataset summary from 0.8.0) carry what the NEMAR backend indexes from its recipe runs.
The signalJourney record a run writes stays the source of every step, parameter and metric; these documents are projections of those records, each carrying the SHA-256 of the record it came from.
The NEMAR backend (`nemar-api`) is the only writer of all three.

## Levels and keys

| Namespace | Levels | Shape selector | Keyed by |
|---|---|---|---|
| `dataQuality` | record and dataset | `level`: `record` or `dataset` | `recipes.<recipe id>` |
| `processing` | record and dataset | `level`: `record` or `dataset` | `recipes.<recipe id>` |
| `signalJourney` | record and dataset (same shape) | none | `recipes.<recipe id>` |

One entry per recipe: a recording processed by `nemar-floor` and `nemar-ica` has two entries.
Each `dataQuality` entry records its `input_kind` (`bids` or `zarr`) and `profile` (`archive` or `serving`); a `zarr` input always describes the serving copy.
A recording's entry may list in `views_skipped` the views its run did not write for that recording, each `{key, kind, reason}`, so a missing view is explained ([views.md](views.md#views-a-run-skipped)).
In a recording's entry, every store input of a view names the copy the entry's run read (its `profile` is the entry's `profile`), so a view of the serving copy cannot ride in an entry of the archive.
`dataQuality` is closed at every level, its root included, unlike the other namespaces, whose roots stay open: it holds the views a browser draws, so a member beside `level` and `recipes` (a second `views` list, a stray counts block) is refused rather than carried along unchecked.

## What the schema checks and what the writer must check

The schema checks types, closed objects, identifier patterns, the view declarations ([views.md](views.md)), a metric's single producer (a plugin or a recipe), and the status rules (a passed checkpoint has no code; a completed link has a location, digest and signalJourney version).
In a recording's `metrics`, it also pairs each name with its producer: a bare name is a recipe's metric, with the producer `recipe`, and `<plugin>:<name>` is a plugin's, with the producer `plugin`, one colon and then a letter followed by letters, digits, `_` or `-`.
A plugin's name has the prefix's grammar (a letter, then letters, digits, `_` and `-`, at most 64 characters), so every plugin can name its metrics and each name stays a safe document key.
JSON Schema cannot compare one value with another, so the writer enforces:

- every checkpoint's counts satisfy passed + failed + skipped = total once reconciled (at most total while a run reports live);
- every checkpoint of one run has the same total, and the `dataQuality` dataset `counts.total` equals it;
- the keys of a dataset `processing` entry's `counts` equal its `declared_checkpoints`;
- after a recording's first non-passed checkpoint, every later declared checkpoint is `skipped` with the same `code` and `step`;
- each checkpoint name is one the recipe version declares in the registry;
- a histogram has one count fewer than its edges, its edges strictly increase, and `n` = sum(counts) + underflow + overflow;
- every range (a metric's `bounds`, each `observed_range` entry) has min <= max when both are set;
- an `observed_range` entry equals the min and max of the same metric's distribution when both exist;
- the `dataQuality` dataset `counts.passed` equals the last declared checkpoint's `passed`, and its `failed` + `skipped` equals that checkpoint's `total` - `passed`.

`tests/helpers.py` checks the examples against these rules; the package does not ship them.
The writer also enforces rules that `tests/helpers.py` does not check:

- a recipe's metric is a bare name the recipe declares;
- the view rules listed in [views.md](views.md): unique roles, declared columns present in each file, and the caps.

### Record checks

Four rules of a recording's `dataQuality` entry compare one value with another, so JSON Schema cannot state them; the backend checks them before it stores an entry, and a renderer before it draws the entry's views, so neither relies on the writer alone.
`neuroschema.records.check_record(recipe_id, entry)` is the reference (`nemar.record-checks.v1`): it takes the entry and its key under `recipes`, since an entry does not hold its own key, and returns each finding as `{word, at}`, `at` a slash path inside the entry, the metrics first in key order, then the views, then the views skipped, each in document order.
[`views/vectors/record-checks.v1.json`](../views/vectors/record-checks.v1.json) holds the cases every implementation reproduces, and `scripts/generate_kind_vectors.py` writes them.

| Word | Meaning |
|---|---|
| `metric_producer_mismatch` | A metric `<plugin>:<name>` whose producer is another plugin, or a bare metric whose producer recipe is not the entry's recipe. |
| `view_source_mismatch` | A view whose `source` is a recipe other than the entry's; a view a plugin wrote is the plugin's, and is not checked here. |
| `view_key_repeated` | A view key a view earlier in the entry has, or a key of `views_skipped` that repeats or names a view the entry declares. |

A finding refuses the entry: the backend does not store it, and a renderer draws none of its views, since a view or a metric credited to the wrong producer would mislead.

### Summary checks

A dataset recipe summary (`dataQuality` at level `dataset`) has seven rules that compare one value with another, so JSON Schema cannot state them;
a writer checks them before it stores a summary, and a reader before it shows one, after the schema has passed.
`neuroschema.summary.check_summary(entry)` is the reference (`nemar.summary-checks.v1`):
it returns each finding as `{word, at}`, `at` a slash path inside the entry,
the distributions first in key order, then `categorical` in key order, then the `not_processed_counts` rows in order, then the `not_processed` entries in order, then `counts/failed` and `counts/skipped`;
each item's words come in the order of the table.
A member the summary does not carry is not checked, so a summary written before 0.8.0 passes.
[`views/vectors/summary-checks.v1.json`](../views/vectors/summary-checks.v1.json) holds the cases every implementation reproduces, and `scripts/generate_kind_vectors.py` writes them.

| Word | Meaning |
|---|---|
| `of_below_values` | A distribution whose `n` plus its histogram's `missing` exceeds its `of`: a value or a missing value from a recording the metric does not apply to (`at` = `distributions/<name>/of`). |
| `of_exceeds_total` | A distribution whose `of` exceeds the run's `counts.total` (`at` = `distributions/<name>/of`). |
| `categorical_length_mismatch` | A categorical summary whose `counts`, or whose `mean_summed_variance_pct` when not null, has another length than its `categories` (`at` = `categorical/<name>`). |
| `categorical_n_exceeds_passed` | A categorical summary whose `n` exceeds the run's `counts.passed` (`at` = `categorical/<name>/n`). |
| `not_processed_counts_row_repeated` | A `not_processed_counts` row whose `status`, `code` and `step` an earlier row has (`at` = `not_processed_counts/<index>`). |
| `not_processed_row_uncounted` | A `not_processed` entry whose `status`, `code` and `step` (null when absent) no `not_processed_counts` row has, when the rows are present: a listed recording the aggregate does not count (`at` = `not_processed/<index>`). |
| `not_processed_counts_differ` | The `not_processed_counts` rows of one status, summed over `count`, differ from `counts.<status>` (`at` = `counts/<status>`). |

A finding refuses the summary: a coverage, a class total or a count that does not add up would put a wrong number on a page.
A writer may hold stricter rules of its own;
for example, NEMAR's writer states `of` equal to `counts.total` for every distribution it writes.

## Signal axis members (0.8.0)

0.8.0 adds members a quality surface needs to draw the signal axis (`docs/quality-axes.md`).
Every one is optional, so a record or summary stored before 0.8.0, which a store never rewrites, stays valid;
a writer from 0.8.0 on writes them all, and a reader falls back as each row says.

| Member | Where | Meaning | When absent |
|---|---|---|---|
| `direction` | `qualityMetric` | `higher_better`, `lower_better` or `none`: whether a larger value is better, a smaller one, or neither. Descriptive, not a threshold. | the reader's own inventory declares the direction |
| `of` | each `distribution` | recordings the metric applies to in this run, counted before any failed: the coverage denominator, `n` of `of` | `counts.total` |
| `categorical` | `datasetRecipeSummary` | class totals per categorical metric, keyed by metric name: `classifier` (or null), `categories` (at most 64, printable ASCII), `counts` summed over the recordings, `mean_summed_variance_pct` (or null), `n` recordings summed, `unit` and `description` | no class totals |
| `not_processed_counts_omitted` | `datasetRecipeSummary` | `true` when the run had more than 64 distinct rows and left `not_processed_counts` out; never beside it | a summary with neither was written before 0.8.0 |
| `step` | each `notProcessed` entry | the recipe step that failed or skipped the recording, or null | no step named |
| `not_processed_counts` | `datasetRecipeSummary` | every not-processed recording counted by `{status, code, step}`, at most 64 rows, with no cap by path | only the capped `not_processed` listing |

For ICLabel class totals (`nemar-quality:dominantClass`),
`counts[i]` is the sum over the recordings that passed of the `counts[i]` of each recording's `nemar.ic-classes` view (`content.nemar.ic-classes.v1`),
the categories are ICLabel's seven in its order (the schema fixes them when `classifier` is `ICLabel`, as the view content does),
and `mean_summed_variance_pct[i]` is the mean over the `n` recordings of each recording's `summed_variance_pct[i]`:
a sum of per-recording sums would mean nothing.
A recording whose classifier did not run is not summed, and `n` says so.
`mean_summed_variance_pct` is present exactly when `n` is at least 1 (the schema states it):
with no recording summed there is no mean, so the member is omitted,
and `null` keeps one meaning, that the metric has no variance.

There is no per-checkpoint member in the summary:
`extensions.processing` already carries each checkpoint's counts for the same run.

## Checkpoints

The standard checkpoints, in order: `import`, `preprocess`, `ica`, `iclabel`, `quality`, then `stored`, which the backend sets when the derivatives are copied.
Views are written at `quality`; there is no `figures` checkpoint.
A recipe declares the subset it runs; the names are an open vocabulary (`^[a-z][a-z0-9_]{0,31}$`) so a new checkpoint needs no schema release.

## Digests and locations

Every digest is the SHA-256 of a file's bytes.
Every `location` is a relative POSIX path inside the run's product (the same string as the signalJourney `outputTargets` location): no leading slash, no `..` segment, no URI scheme, no backslash, no control characters.
Paths are not normalized: `./a`, `a//b` and a trailing `/` are accepted, so the writer emits the canonical form.
A view's files, their formats and their caps are described in [views.md](views.md); no figure image is stored.

## From qc-summary.v1 to the dataQuality dataset level

| qc-summary.v1 | dataQuality dataset entry |
|---|---|
| `format` | dropped (the namespace is the format) |
| `dataset_id` | the core document's `dataset_id` |
| `recipe` (fixed `nemar-floor`) | the `recipes` map key (any recipe) |
| `recipe_version`, `dataset_version`, `input_kind`, `profile` | same names |
| `describes` | dropped (follows from `profile`) |
| `record_sha256` | same name |
| `discovered`, `succeeded`, `failed`, `skipped` | `counts.total`, `counts.passed`, `counts.failed`, `counts.skipped` |
| `distributions` | same, keyed by metric name, numeric edges; each also states its `unit` and may carry a `description` |
| (none) | `observed_range`: lowest and highest value per metric observed across recordings (a metric's `bounds` is instead the valid range its producer declares) |
| `not_processed`, `not_processed_truncated` | same names |
| (none) | from 0.8.0: `of` on each distribution, `categorical`, `step` on each `not_processed` entry, and `not_processed_counts` ([Signal axis members](#signal-axis-members-080)) |

## Reusable definitions

Other schemas reference these by path (`../definitions/...`, `../extensions/...`, `../views/...`); in nemar-cli's vendored bundle they become `nsc:/definitions/...`, `nsc:/extensions/...` and `nsc:/views/...`:

- `checkpointCounts.schema.json`: the counts shape nemar-cli's live progress object reuses;
- `qualityMetric.schema.json`: one metric and its single producer, with an optional `direction` from 0.8.0. A plugin manifest declares each metric output with this shape and the producer `plugin`; `recipe` is for a metric a recipe writes into its own records;
- `view.schema.json#/$defs/view`: one view declaration, which a recipe or plugin writes into its signalJourney record;
- `dataQuality.schema.json#/$defs/datasetRecipeSummary`: the dataset quality summary the backend projects from a recipe run.
