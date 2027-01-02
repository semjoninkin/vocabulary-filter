<!-- SPDX-License-Identifier: CC0-1.0 -->

# Semantic Filter Script

This script is intended to analyze Markdown files for linguistic, affective, and
moral vocabulary. The corpus under review is configured later. Corpus texts are
read-only input and remain unchanged.

## Analysis sources

- **Harvard General Inquirer**: general semantic and evaluative categories.
- **NRC VAD**: valence, arousal, and dominance scores.
- **Moral Foundations**: vocabulary associated with moral foundations.
- **Model passes**: every selected entry of `models.yaml` that refers to the
  model pass runs as a separate sub-pass. The model pass always runs the whole
  list. The passes are described in [Passes](#passes).

## Installation

All dependencies are conda-forge packages pinned in
[environment/environment/environment.yml](../environment/environment/environment.yml).
See [environment/README.md](../environment/README.md).

```bash
bash environment/environment/setup-environment.sh
```

| Package | Version | Role |
| --- | --- | --- |
| `pytorch` | `2.15.0`, CPU build `cpu_generic_py312_he39f7a4_6` | CPU build of PyTorch from conda-forge |
| `transformers` | `5.27.1` | Hugging Face library for the model passes |

conda-forge does not publish PyTorch 2.16.0, so the environment pins 2.15.0.
Installing the environment downloads no model. Only `filter/lexer/inference.py` imports
transformers, and only when the model passes run with real models. CI runs the
model passes only with a synthetic scorer and neither downloads nor runs any model.

## Stages

1. **Deterministic matching (current):** recursive discovery of Markdown files,
   excluding `.git` and the script's directory `filter/`, counting of lowercase
   word tokens, and matching against the local `words.yaml`. Stage 1 requires
   Python 3.11 or later. Discovery and dry runs need only the standard library;
   word matching also requires the packages pinned in `environment/environment/environment.yml`.
2. **Lexicon loading (planned):** download and loading of the three lexicons at
   run time into a cache directory.
3. **Run and report (planned):** scoring of texts with the lexicons and RoBERTa,
   followed by generation of the full analysis report.

Lexicons are never committed to the repository or redistributed with it. The
NRC VAD license forbids redistribution. The planned cache directory is
`filter/.cache`.

## Command line

```bash
python filter/lexicon_filter.py --repo-root . --out lexicon_report.json --dry-run
```

A dry run lists the Markdown files, prints the file and token counts, and writes
a minimal JSON summary.

```bash
python filter/lexicon_filter.py --repo-root . --words words.yaml --out word_report.json --match-words
```

By default only Markdown files are scanned. The option `--include-code` also
scans Python (`*.py`) files and no other file type. The independent option
`--include-config` also scans YAML files, shell scripts, and Dockerfiles. The two
options can be combined.

With neither option, the script reports that stages 2 and 3 are not implemented
and exits with status 2.

## Local word matching

Matching is case-insensitive. In `word` mode, an entry matches
the whole word or phrase within a line. In `pattern` mode, the
entry's regular expressions define the matches, including the case-sensitive
rules for *I*. Pattern matching joins soft-wrapped lines within a paragraph,
and each hit records the line on which it starts. Patterns do not join text
across blank lines, headings, list-item boundaries, or fenced code lines.
The typographic apostrophes ’ (U+2019) and ‘ (U+2018) are treated as straight
apostrophes during tokenization and matching; the reported match retains the
original characters.

Overlapping matches of the same entry are merged into one span;
matches from different entries are reported separately. Each hit records the
file, line, canonical term, category, matched text, status, `keep` value, and
Markdown `context`, and `match_type`.

All Markdown contexts are scanned, including fenced code, subject to the stop list described below. The `context` field
is one of `text`, `code_block`, `inline_code`, `link`, or `heading`, determined
by the first character of the match. Import suggestions add the context `import`. Fenced code takes precedence, followed by
inline code, links, and headings.

## Pipeline

Word matching (`--match-words`) runs these stages in order:

1. **Tokenization:** word tokens are extracted from the Markdown text.
2. **Stemming:** each token is stemmed with the NLTK Snowball stemmer for
   English.
3. **spaCy lemmatization:** each token is lemmatized with spaCy and the
   `en_core_web_sm` model.
4. **Matching against `words.yaml`:** tokens are matched to entries.
5. **Report:** hits are written as JSON.

Each hit records `match_type`:

- `exact`: the text matches the listed form or one of the entry's patterns.
  Pattern mode is unchanged and remains a complement to the other stages.
- `lemma`: the spaCy lemma of the token equals a single-word entry.
  For example, `resources` matches `resource`, and `owned` and `owning`
  match `own`.
- `stem`: the Snowball stem of the token equals the stem of a single-word
  entry, and neither the exact form nor the lemma matched.

When more than one type applies to the same entry and span, the precedence is
exact > lemma > stem. Lemma matches follow the entry's normal status rules:
`flagged`, or `needs_review` when the entry has a `keep` field. A match found
only through a stem is always `needs_review`, never `flagged`.

## Manual-review routing (temporary)

Until statistics and models are added, every hit goes to manual review,
Markdown text included. One rule, `route_all_to_review` in
`filter/lexer/report.py`, runs after matching and before recorded reviews are
applied. It changes every `flagged` hit to `needs_review`: hits in Markdown
text, in Python source, in configuration files (YAML, shell, Dockerfile), in
file and directory names (`context: path`), and in soft-mode files of
unsupported types. The status value `flagged` remains part of the report
schema for future stages, but it is temporarily inactive: no report hit has it.
Soft-mode hits keep their `mode: soft`
and `warning` fields. The existing rules are unchanged: stem-only matches and
entries with a `keep` field stay `needs_review`, and a recorded decision in
`reviews.yaml` still turns a `needs_review` hit into `reviewed`. Binary files
are still skipped in soft mode.

## Passes

`passes.yaml` in the repository root defines the passes of the filter. It is a
mapping with one key, `passes`. Each pass has `order` (a unique positive
integer), `name` (unique), `kind`, and `status`. The run order is the
order number, not the position in the file and not anything written in Python.

| Order | Name | Kind | Status | Existing component |
| --- | --- | --- | --- | --- |
| 1 | `lexical` | `lexical` | `implemented` | Word matching against `words.yaml`, which produces the hits |
| 2 | `dictionary` | `dictionary` | `separate` | Stage 2 dictionary scoring, `filter/score_dictionaries.py`, which writes separate output files and does not change the word report |
| 3 | `cleanup_before` | `cleanup` | `implemented` | Deterministic rules of `rules.yaml`, recorded before the model pass |
| 4 | `model` | `model` | `implemented` | Model passes; one sub-pass per selected entry of `models.yaml` whose `runs_in` is `model`, in file order |
| 5 | `cleanup_after` | `cleanup` | `implemented` | The same cleanup rules, recorded after the model pass |
| 6 | `verification` | `verification` | `implemented` | LLM verdicts of `verdicts.yaml` and explicit `allow` decisions of `cleanup_after`; false positives move to `rejected` |

`status: placeholder` marks a pass that has no implementation. Such a pass does
nothing. A new pass is added by a new entry in `passes.yaml` and, when its kind
is new, one implementation class registered in `KINDS` in
`filter/lexer/strategy.py`.

`filter/lexer/definitions.py` loads and validates `passes.yaml`: order numbers
and names are unique, the same kind may appear more than once, and `kind` and `status` are known values.
`filter/lexer/strategy.py` defines the common interface `Pass` with `apply`,
and one implementation per kind. `--match-words` applies the passes to the
hits after the word report is built. The model sub-passes run only with
`--model-passes`. Report mode is unchanged: passes record outcomes and do not
change hit statuses.

## Cleanup rules (report mode)

`rules.yaml` in the repository root holds the deterministic cleanup rules
described in `DHARMA.md`. It is a mapping with one key, `rules`, whose value
is a list of rules. The list starts empty, until rules are agreed. Each rule
has these fields:

| Field | Meaning |
| --- | --- |
| `id` | Unique name of the rule |
| `term` | Canonical entry from `words.yaml` |
| `scope` | `code` (Python source, and code blocks, inline code, and import statements in Markdown), `prose` (Markdown text, links, and headings), `config` (YAML, shell, and Dockerfile files), or `any` (every hit, including file and directory names and soft-mode files) |
| `before` | Optional regular expression (Python syntax) searched in the text left of the match on the same line |
| `after` | Optional regular expression searched in the text right of the match on the same line |
| `decision` | `allow` or `deny` |
| `reason` | Why the rule decides this way |
| `source` | Key from `SOURCES.md`, or a reference to the canon |
| `retired` | Optional date (`YYYY-MM-DD`); a retired rule stays in the file for history and is ignored |

`filter/lexer/rules.py` loads and validates the file: rule ids are unique,
every term is an entry of `words.yaml`, `scope` and `decision` have known
values, and every regular expression compiles. An invalid file stops
`--match-words` with exit status 1 and a message. A missing file means that
there are no rules. The option `--rules` selects another file.

For each hit, the active rules with the same term and a matching scope are
collected, and their `before` and `after` expressions are checked. If any
matching rule says `deny`, the outcome is `deny`; otherwise, if any matching
rule says `allow`, the outcome is `allow`. The checks are literal: no model
and no part-of-speech analysis take part.

The cleanup kind runs twice, as `cleanup_before` and `cleanup_after`. Each
records its outcome on the hit under the pass name:
`cleanup_before: {decision: allow|deny, rules: [ids]}` and
`cleanup_after: {decision: allow|deny, rules: [ids]}`, where `rules` lists the
ids of the rules that gave the decision, in file order. A hit that no rule
matches has neither field. The status of the hit does not change:
every hit stays `needs_review`, or `reviewed` when a recorded review applies.
With the empty `rules.yaml` of this repository, all reports are the same as
before the cleanup pass.

## Verification (report mode)

`verdicts.yaml` in the repository root holds the verdicts of the verification
pass. The verdicts are produced by an LLM review. The list starts empty. It is
a mapping with one key, `verdicts`. Each verdict has `term`, `verdict`
(`false_positive` or `confirmed`), `reason`, `source` (for example
`llm-review`), and `date` (`YYYY-MM-DD`). Optional `file`, `line`, and
`context` limit the verdict to matching hits. A verdict without them applies
to every hit of the term. The option `--verdicts` selects another file.

The verification pass moves a hit from `hits` to the `rejected` list of the
report when its verdict is `false_positive`, or when `cleanup_after` decided
`allow` and no verdict confirms the hit. A `deny` decision is not a false
positive and stays. A moved hit keeps its fields and gains
`rejection: {by: verdict, reason, source}` or
`rejection: {by: cleanup_after, reason, rules}`. A hit with a `confirmed`
verdict stays and is marked `verified: true`. When both a verdict and the
scope could apply, the verdict with more scope fields wins, and among equally
specific verdicts the later one in the file wins. A `confirmed` verdict keeps
the hit even when `cleanup_after` decided `allow`.

The statuses of the remaining hits do not change. When hits move, `hit_count`,
the status, match-type, and context counts, and the per-file counts are
recomputed from the remaining hits. `rejected` is present only when at least one hit was
rejected. With the empty `rules.yaml` and `verdicts.yaml` of
this repository, the hits stay the same and `rejected` is absent.

## Model registry

`models.yaml` in the repository root is the only place where the models of
the dharma filter and their passes are declared. It is a mapping with one
key, `models`, whose value is a list of entries. Each entry has `id` (a unique
short key), `model` (the Hugging Face name), `pass` (`emotion` or `toxicity`),
`runs_in` (the name of the pass in `passes.yaml` that runs the model, or `null`), `runtime` (`local-cpu` or `cuda`), `license`,
`training_data` (`name` and `license`), `params`, `size`, `threshold`,
`ignored_labels`, and `status` (`selected` or `deferred`).

`filter/lexer/models.py` loads and validates the file. Every entry has all
fields. A selected entry has a model and a license; a deferred entry may have
`null` for values that are not known yet. The license of the training data is
also `null` when no license is recorded for it. The loader reads metadata
only and downloads no model. The model passes take their models from this registry.

## Model passes (report mode)

```bash
python filter/lexicon_filter.py --repo-root . --words words.yaml --out word_report.json --match-words --model-passes
```

With `--model-passes`, the model pass reads every entry of `models.yaml` with
`status: selected` whose `runs_in` names that pass, and runs each one as a
separate sub-pass, in the order of the file. Deferred entries do not run.
Without `--model-passes`, the filter loads no model.

Each selected model is a text classifier, not a classifier of single words.
The context of a hit is the line containing it (for a path hit, the file or
directory name component). Each pass classifies every distinct context that
contains a hit. A pass flags all hits of a context when at least one label
outside `ignored_labels` has a score greater than or equal to the `threshold`
of the entry. Both current entries have the threshold 0.5. The card of
`SamLowe/roberta-base-go_emotions` states 0.5 as the typical threshold, and
its `neutral` label is ignored. The card of `unitary/toxic-bert` states no
threshold; 0.5 is the point where a sigmoid label changes from a negative to
a positive logit. Neither value was fitted to data. Inputs longer than 512
tokens are truncated by the tokenizer.

The results are combined as a union. A hit flagged by at least one pass gets
`model: {passes: [...], priority: <n>}`, where `passes` lists the keys of the
entries in the order they ran, and `priority` is the number of those passes.
The field is omitted when no pass flags the hit. The priority only orders the
review: `review_order` in `filter/lexer/passes.py` returns the hits with
higher priority first, while the report keeps its original order. The status
of a hit does not change, and its cleanup pass outcome remains on the same hit.

`filter/lexer/passes.py` runs the passes with a scorer factory. The command
line gives it `create_transformers_scorer` from `filter/lexer/inference.py`,
which creates a transformers text-classification pipeline on CPU for each
pass. Tests give it a synthetic scorer.

## Self-scan of the filter directory

By default the scan excludes the `filter/` directory, including its code,
documentation, fixtures, and baselines. The option `--include-filter` opts in
to scanning `filter/` itself, so that the filter can check the repository that contains it.
It combines with `--include-code`, `--include-config`, and `--include-soft`,
and works with `--dry-run` and `--match-words`. Reported paths stay relative to
the repository root.

```bash
python filter/lexicon_filter.py --repo-root . --words words.yaml \
  --include-code --include-config --include-filter --match-words \
  --out self_scan_report.json
```

With `--include-filter`, the self-scan covers the filter code and
documentation: Python files, `filter/README.md`, shell scripts, and YAML
configuration, according to the file-type options. It leaves out the data that
contains flagged words by design:

- `filter/fixtures/`, the test fixtures, including the code fixtures and the
  gold corpus;
- `filter/ci_baselines/`, the JSON baselines, which record reported hits;
- `filter/reviews.yaml`, the review baseline, which records the terms of
  reviewed hits.

`filter/lexicons.yaml` is a manifest of external dictionaries rather than a
list of terms, so the self-scan includes it. The excluded directories and the
excluded file are also left out of the scan of directory and file names.
Without `--include-filter`, the scan behaves as before.

CI runs this self-scan in a report-only step and uploads the report
and a summary of hits by file type and by file as the
`repository-self-scan` artifact. The report is not compared with a
baseline, and hits do not fail CI. The separate **Rules and Verdicts** check
matches verdict entries against the same self-scan, so verdicts can
refer to hits in Markdown, code, configuration, and `filter/`.

## Python source

Python files are scanned only when `--include-code` is given. In a `*.py`
file every hit has context `code_file`, except for import suggestions, which have context `import`. Status rules and `match_type`
(`exact`, `lemma`, `stem`) are the same as for Markdown, so a review can see
whether a hit came from an exact form, a lemma, or a stem.

Identifiers are not split. `user_name`, `tool_id`, and `userName` produce no
hits, because an underscore or a camelCase boundary does not end a word for
matching. Words in comments and string literals are tokenized normally.

## Stop list

The root file `stoplist.yaml`, next to `words.yaml`, contains two lists:
`keywords` (Python keywords and soft keywords) and `stdlib_modules` (names of
top-level Python standard library modules, excluding names that start with an
underscore). It is a static snapshot generated from Python 3.12.16. The filter
only reads this file; `--stoplist` selects another configuration with the same
structure.

The stop list removes hits in `code_file`, `code_block`, and `inline_code`.
Prose, headings, and links (`text`, `heading`, `link`) are scanned as before.
Suppression compares the whole identifier containing a hit with the listed
names, preserving case, because Python names are case-sensitive. Every match
type on a listed name is removed. A different inflection that is not listed,
such as `resources`, remains a finding. A phrase that contains a listed word
along with other words is not removed merely because of that word.

## Import suggestions

Python import statements are read from Python files scanned with
`--include-code`, and from fenced code blocks and inline code in Markdown.
The forms `import x`, `import x as y`, `from x import y`, and relative imports
are recognized. Each component of a dotted module path is checked with the
same exact, lemma, and stem matching as other text.

If a module-name component matches an active entry in `words.yaml`, its hit is
reported once with `context: import` and `suggestion: suggest_rename`. The
status and `match_type` remain as determined by the matching rules. Comments
and string literals are not treated as import statements.

Only the module path is checked by the import rule: the name after `import`
in `import x`, or the name between `from` and `import` in `from x import y`.
Aliases, and names listed after `import` in a `from` statement, remain ordinary
code findings if they match the dictionary.

If an imported component is in the stop list, the stop list takes precedence:
its hits are removed and no rename is suggested. For example, the standard
library module in `import resource` produces no finding, while `import utility`
produces a rename suggestion. This decision is made separately for each
component, including components of relative imports. The filter never renames
or otherwise modifies scanned files.



`filter/reviews.yaml` records decisions for `needs_review` hits. It is a list
of items with `term`, `file`, `matched`, `decision` (`keep` or `replace`), and
an optional `note`. A `needs_review` hit whose term, file, and matched text
equal an item receives status `reviewed`, and the decision is included in the
report. Reviewed hits are counted separately. The baseline starts empty. The
`--reviews` option selects another baseline file.

Entries with status `cleared` are omitted. Matches for candidate entries
without a `keep` field are `flagged`. The root `README.md` describes preserved
technical senses, quotations, and code identifiers, and leaves the distinction
between senses to review; its statistical safeguards concern the later
contextual embedding method. It defines no automatic rule for distinguishing
those senses. Matches for entries with a `keep` field are therefore
`needs_review`, and the report includes an explanation. The explicit exclusion
of mathematical occurrences of *I* in `words.yaml` still applies.

Git ignores the cache directory and generated reports named `lexicon_report.json`.

## YAML, shell scripts, and Dockerfiles

These files are scanned only when `--include-config` is given, in both
`--dry-run` and `--match-words`. The default scan remains Markdown only, so the
default scan of this repository does not match `words.yaml` against itself.

- `yaml`: file names ending in `.yaml` or `.yml`.
- `shell`: file names ending in `.sh` or `.bash`.
- `dockerfile`: files named `Dockerfile`, starting with `Dockerfile.`, or ending
  in `.Dockerfile`.
- `.txt` files are not scanned with `--include-config`.

Detection is case-sensitive. If a name also ends in `.md`, `.py`, or `.txt`,
that suffix takes precedence over the Dockerfile patterns.

The whole file is matched line by line against `words.yaml` with the same
exact, lemma, and stem pipeline as Markdown and Python, including comments and
strings. Identifiers are not split. Every such hit has `context: config_file`.
Status rules are unchanged: stem-only matches and entries with a `keep` field
are `needs_review`. The stop list and the Python import rule do not apply.

## File types

Every hit has a `file_type` field: `markdown`, `python`, `yaml`, `shell`, or
`dockerfile`. A path hit on a directory has `file_type: directory`. A path hit
on a file has the type of that file, or `other` when the file's content type is
not supported, such as a `.txt` file. Path names continue to be scanned for all
file types.

## Soft mode for unknown file types

Unknown file types are scanned in soft mode, and the results require manual
review. These file types are not formally supported, and interpreting their
content as Markdown can produce incorrect or misleading hits.

Soft mode is enabled only by `--include-soft`, in both `--dry-run` and
`--match-words`. It includes `.txt` files, files without an extension, and files
with any other unsupported extension. `--include-soft` can be combined with
`--include-code` and `--include-config`. Files of a formally supported type are
never scanned in soft mode, even when the flag for that formal type is absent.
Without `--include-soft`, the scan is unchanged.

- The decoded content is processed as free text with the Markdown pipeline,
  including the same tokenization, contexts, exact, lemma, and stem matching,
  and the Markdown rules for the stop list and code.
- Every content hit from such a file has `file_type: other`, `mode: soft`, and
  `warning: "File type is not formally supported; results are prone to errors and require manual review."`
  Formal hits and path hits do not receive these additional fields.
- The status of every soft hit is `needs_review`. A recorded decision in
  `reviews.yaml` still changes it to `reviewed`.
- A soft-mode candidate containing a NUL byte or invalid UTF-8 is skipped
  without failing the scan. Binary files are omitted from the `files` field.
  With `--include-soft`, the report contains `skipped_binary_files`, the number
  of skipped files, even when that number is zero.
- Soft-mode discovery excludes `.git`, the `filter/` directory when scanning this
  repository, cache directories (`.cache`, `__pycache__`, `.pytest_cache`),
  untracked files and directories ignored by Git, and symbolic links to files.
  The command line also excludes the output report it writes from soft scanning, so
  a previous report is not read again.

This warning is documented here because the root `README.md` is part of the
repository self-scan baseline.

## Directory and file names

Word matching (`--match-words`) also scans the names of all files and
directories under the scan root, regardless of file extension. The contents of
Markdown files, and of Python files with `--include-code`, are scanned
separately as before. A dry run is unchanged.

- Each directory name is scanned once, not once for every file beneath it.
  The name of the scan root itself is not scanned.
- The `filter/` directory is excluded when scanning this repository, as are
  `.git`, cache directories (`.cache`, `__pycache__`, `.pytest_cache`), and
  untracked files and directories ignored by Git. Inside a Git working tree,
  Git determines ignored paths. Outside a Git working tree, local `.gitignore`
  files are read by the filter.
- Names are split into words on `/`, `-`, `_`, `.`, and digits. camelCase is
  not split. A file extension is a word like any other.
- Each word goes through the same exact, lemma, and stem matching as text.
  The stop list does not apply to path names.
- A path hit has `context: path`, and `file` is the relative path of the file
  or directory. `line` is `null`, because a name has no line number.
  `matched` is the matching word from that file or directory name.
  `path_type` is `file` or `directory`. Status rules are the same as for text:
  stem-only matches and entries with a `keep` field are `needs_review`.
- Path hits follow the content hits in the report and are included in all
  aggregate counts, including `counts_by_context.path`. The `files` field
  continues to count content hits only.

## Test fixtures

The `fixtures/` directory contains twelve Markdown files:

- `positive/positive.md` and `positive/coverage.md`: together, these texts
  exercise every non-cleared entry in `words.yaml`.
- `negative/negative.md`: technical and mathematical texts with no expected
  hits, including the cleared entries.
- `false_positive/false_positive.md`: mathematical and technical senses expected
  to be marked `needs_review`.
- `markdown/markdown.md`: hits in each Markdown context.
- `line_breaks/line_breaks.md`: soft line breaks and paragraph boundaries.
- `apostrophes/apostrophes.md`: straight and typographic apostrophes.
- `word_forms/word_forms.md`: listed forms and inflections matched through lemmas.
- `stem/stem.md`: matches found only through stems.
- `precedence/precedence.md`: exact, lemma, and stem matches side by side.
- `reviews/reviews.md` and `reviews/reviews.yaml`: a fixture-only review decision.
- `code/sample_identifiers.py`: Python identifiers, comments, string literals,
  and stemming pairs. It is read as text and is not collected by pytest.

`fixtures/expected.json` lists the exact expected hits per category and file.
The fixtures are excluded when scanning the root of this repository and are
discovered when the fixtures directory is scanned directly.

```bash
python -m pytest -v filter/tests
```

- `code/stoplist_imports.py` and `code/stoplist_prose.md`: suppressed keywords
  and standard library imports, import suggestions, and prose that is routed to
  manual review. Their expected hits, together with those of
  `code/sample_identifiers.py`, are in `code/expected.json`.
- `code/keyword_words.yaml`: fixture-only dictionary for checking keyword
  suppression.

- `paths/`: non-Markdown files and directories whose names exercise exact,
  lemma, and stem matches, camelCase, digits, extensions, and names without
  matches. `paths/expected.json` lists the expected path hits.

- `config/`: YAML (`.yaml` and `.yml`), shell (`.sh` and `.bash`), and Dockerfile
  content with exact, lemma, and stem matches, unsplit identifiers, a file
  without matches, and a `.txt` file whose content is not scanned.
  `config/expected.json` lists the expected hits.

- `soft/`: a `.txt` file with exact, lemma, and stem matches, an extensionless
  file, an unknown extension, a file without matches, and a binary file that is
  skipped. `soft/expected.json` lists the expected results. Tests and CI copy
  the input files to a temporary directory before scanning, because
  `soft/expected.json` is itself an unsupported file type and would otherwise
  be scanned in soft mode.

## Modules

The implementation is split into the package `filter/lexer/`. Each module
has one responsibility, and imports point in one direction only:
tokenization, then stemming and lemmatization, then the stop list and
matching, then the report, then the command-line entry point.

| Module | Input | Output |
| --- | --- | --- |
| `filter/lexer/tokenization.py` | Document text: Markdown, or Python source scanned as text | Lowercase word tokens, Markdown blocks and contexts, joined lines with offset maps, and module-name spans of import statements |
| `filter/lexer/stemming.py` | A lowercase word | Its NLTK Snowball stem (English) |
| `filter/lexer/lemmatization.py` | Document text and the spans of its word tokens | One lowercase spaCy lemma (`en_core_web_sm`) per span |
| `filter/lexer/stoplist.py` | The path of `stoplist.yaml` | The set of names suppressed in code contexts, and a check whether the identifier containing a hit is one of them |
| `filter/lexer/matching.py` | Document text, compiled `words.yaml` entries, the file name, the code-file flag, and the stop list | Hits with `exact`, `lemma`, or `stem` match types, after stop-list suppression and the import rule (`context: import`, `suggestion: suggest_rename`) |
| `filter/lexer/file_types.py` | A file name or path | The file type, or no type for a file whose content is not scanned |
| `filter/lexer/soft.py` | The scan root and excluded directories | Files of unsupported types and their decoded UTF-8 text, with binary files skipped |
| `filter/lexer/evaluation.py` | Gold items and compiled `words.yaml` entries | Per-item outcomes and precision, recall, and F1 |
| `filter/lexer/report.py` | The scan root, dictionary entries, review decisions, the stop list, and the code flag | The stage 1 report as a dictionary, including file discovery and the review baseline |
| `filter/lexer/rules.py` | The path of `rules.yaml` and the canonical terms of `words.yaml` | Validated cleanup rules, and a recorded cleanup outcome on each hit that a rule matches, without changing the hit status |
| `filter/lexer/models.py` | The path of `models.yaml` | Validated model registry entries |
| `filter/lexer/verdicts.py` | The path of `verdicts.yaml` and the canonical terms of `words.yaml` | Validated verdicts of the verification pass |
| `filter/lexer/definitions.py` | The path of `passes.yaml` | Validated pass definitions, sorted by order number |
| `filter/lexer/strategy.py` | Pass definitions, report hits, and a pass context | The hits after every pass has been applied, in order |
| `filter/lexer/passes.py` | Report hits, registry entries, and a scorer factory | Recorded model-pass outcomes on the hits that at least one pass flags, without changing the hit status |
| `filter/lexer/inference.py` | A selected model registry entry | A CPU scorer that returns label scores for texts |
| `filter/lexer/paths.py` | The scan root and excluded directories | Relative file and directory name components with their positions, after exclusions |
| `filter/lexicon_filter.py` | Command-line arguments | The JSON report file and the printed summary; a thin entry point that re-exports the names imported by the tests |

Dependencies: `soft` imports `file_types` and `paths`; `file_types` depends only on the standard library; `paths` depends only on the standard library and Git when available; `tokenization` depends only on the standard library; `stemming` imports
only NLTK; `lemmatization` imports `tokenization`; `stoplist` depends only on the
standard library and PyYAML; `matching` imports `paths`, `tokenization`, `stemming`,
`lemmatization`, and `stoplist`; `report` imports `file_types`, `soft`, `paths`, `tokenization`, `matching`,
and `stoplist`; the entry point imports the package. No module imports the
entry point. `filter/check_import_cycles.py` checks this import graph in CI.

`filter/ci_baselines/` holds the JSON reports produced by CI before this
split. CI compares the current dry-run report directly with its baseline. For the code fixture report and the repository word report,
`filter/content_report.py` removes path hits and subtracts their counts, removes `file_type` from the remaining hits,
removes the `config_file` counter when it is zero, and
CI compares the result with the unchanged baseline byte for byte. Path hits
from `filter/fixtures/paths/` are compared separately with
`filter/fixtures/paths/expected.json`.

## Continuous integration

The **Semantic Filter** workflow in
`.github/workflows/validation-lexicon-filter.yml` runs on pushes to
`main`, `staging`, and feature branches matching `feat/**`, and on pull requests
for `main` and `staging`. It runs for
every changed file, because the self-scan reads file names as well as the
contents of several file types, and it also supports manual starts.
It creates the CPU Conda environment `semantic-filter` from `environment/environment/environment.yml`, compiles the script and tests,
runs dry scans of the fixtures and this repository, matches this repository
against `words.yaml`, and runs the tests. It uploads the reports and JUnit test
results as workflow artifacts. CI is report-only: findings in the scanned texts
never fail the workflow, and only test failures or errors do. Stage 1 does not
download external lexicons or run models.

CI also compares the configuration fixtures with
`filter/fixtures/config/expected.json`. A separate report-only step scans this
repository with `--include-config` and uploads the report and a count summary
as the `repository-config-self-scan` artifact. That report is not compared with
a baseline; `words.yaml` and `stoplist.yaml` are expected to produce many hits.

CI compares the soft-mode fixtures with `filter/fixtures/soft/expected.json`.
Another report-only step scans this repository with `--include-soft` and uploads
the report and a count summary as the `repository-soft-self-scan` artifact.

Before installing dependencies, compiling the filter, or running its tests,
the **Validate interpreter with CPython regression tests** step runs
`bash filter/validate_interpreter.sh`. The script runs `python -m test` on the
same interpreter to run the CPython regression test modules listed in
`filter/interpreter_tests.txt`, without enabling network tests. A missing test
suite or a failed regression test fails CI because it indicates a broken
environment, not a finding in scanned text. Passing shows that the standard
library parts imported by the filter behave according to the CPython test suite on this
runner and Python version. It does not establish the correctness of the filter,
which is covered by the 60 tests and the baselines, or the correctness of spaCy
or NLTK.

## Gold corpus evaluation

The labeled corpus is `filter/fixtures/gold/gold.yaml`. Its header states that the labels are a draft written by the assistant and are pending human review. The file is YAML, so it is not counted among the twelve Markdown fixtures and is not part of the default Markdown scan.

Each item has `id`, `text` (one original English sentence), `term` (the `words.yaml` entry under test), `label`, and `reviewed: false`. An optional `note` records the basis of the label.

- `problematic`: the tested term carries the unintended instrumental, coercive, or personal meaning described in the root `README.md` and in the entry.
- `technical`: the tested term appears in a legitimate technical sense that should not be treated as a problem. The basis is the entry's `keep` field, or the statement in the root `README.md` that scientific terms and quotations stay unchanged.
- `absent`: the sentence does not contain the tested term, including near-misses and stemming traps.
- `unclear`: the root `README.md` and the entry give no basis to decide. These items are excluded from the metrics and counted separately.

`filter/evaluate_gold.py` runs `match_text` on each sentence with `words.yaml`. A hit counts only when its `term` equals the item's tested term.

- TP: `problematic` and at least one hit for that term.
- FN: `problematic` and no hit for that term.
- FP: `technical` or `absent` and at least one hit for that term.
- TN: `technical` or `absent` and no hit for that term.

Precision is TP / (TP + FP), recall is TP / (TP + FN), and F1 is their harmonic mean. A ratio with a zero denominator is reported as null.

Two views are reported. `all_hits` counts every hit for the tested term. `flagged_only` counts a hit only when its status is `flagged`; `needs_review` and `reviewed` are treated as not asserted.

The breakdown by `match_type` counts an item as a TP or FP for a match type when an asserted hit of that type is present. An item with hits of more than one type is counted under each of those types. FN and TN items have no asserted hit, so they are counted under every match type.

CI runs this evaluation as a report-only step, uploads `gold_eval.json` as the `gold-evaluation` artifact, and writes the Markdown tables to the job summary. Metric values never fail the workflow.

## Stage 2: external dictionary scores

Stage 2 adds numeric scores from external dictionaries to the stage 1 findings.
It is a separate CI job, **Stage 2 Dictionary Scoring**, so the stage 1 tests
and baselines do not depend on downloading anything.

Sources, pinned by URL and SHA-256 in `filter/lexicons.yaml`:

- Harvard General Inquirer (Harvard IV-4 categories such as Positiv, Negativ,
  Power, and Weak). Many categories may be copyrighted, and commercial application of a
  category requires contacting the maintainers. The official host could not be
  reached, so an interim copy is scored: the Internet Archive snapshot of
  `inqtabs.txt` from 2024-07-08, pinned by its SHA-256. `TODO.txt` tracks the
  switch back to the official Harvard file once the host is reachable again.
- NRC Valence, Arousal, and Dominance Lexicon, version 2.1. Free for
  non-commercial research and educational purposes only. Redistribution is not
  permitted.
- Moral Foundations Dictionary 2.0, from its Open Science Framework project.
  The project states no explicit license.

The dictionaries are downloaded at run time into `filter/.cache/lexicons`,
which is not committed, and checked against the manifest checksum. A checksum
mismatch is an error. A download is retried several times; if it still fails,
the dictionary job fails with an error, because that is an environment problem.
No dictionary content is stored in this repository. In particular, NRC VAD is
never redistributed.

Each active single-word entry of `words.yaml` is looked up by the entry word
and by its spaCy lemma. Pattern-mode and multi-word entries are recorded as
`not_applicable`. Each hit of the repository self-scan and of the gold corpus
is looked up by the lemma of its matched text. For each lookup the output
records the General Inquirer categories, the NRC valence, arousal, and
dominance values, and the Moral Foundations foundation and virtue or vice.

The summary groups entries and hits by `words.yaml` category and overall:
counts, coverage per dictionary, mean and median valence, arousal, and
dominance, shares of General Inquirer categories, and Moral Foundations
counts. For the gold corpus it reports the same statistics per label, including
mean valence, arousal, and dominance for items labeled problematic and
technical. These are descriptive statistics only; nothing is tuned to them.

Outputs are `dictionary_scores.json` and `summary.json` in the
`dictionary-scores` artifact, and Markdown tables in the job summary. Scores
are report-only and never fail CI.

The scores describe how external dictionaries rate a word out of context. They
do not decide whether an occurrence is problematic, do not separate technical senses
from other senses, and do not measure the correctness of the filter. Tests run on
small synthetic lexicon files in `filter/fixtures/lexicons/` with invented
words and values.

## License

This script is released under CC0 1.0 Universal. External lexicons and models
remain subject to their respective licenses.
