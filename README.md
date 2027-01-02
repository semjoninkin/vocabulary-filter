# semantic-filter

A list of English words that can be technically correct yet carry an unintended meaning in technical and scientific prose, together with the external sources each word comes from, and the methodology for reviewing texts against the list.

## Purpose

- Words such as *use*, *tool*, *utilize* and *utility* describe something as a mere means. The list collects such words so that texts can be reviewed against it.
- The list is not a ban list. Scientific terms, code identifiers, formulas, paper titles and quotations stay unchanged.
- The review relies on external sources rather than on the judgement of a single reader: no reader is an oracle, and no one can check the whole English dictionary by hand.

## Background

The suspicion behind the list is language of instrumentality: treating something as a means.

- Martha C. Nussbaum (1995) lists seven notions of objectification: instrumentality, denial of autonomy, inertness, fungibility, violability, ownership, denial of subjectivity. Each notion suggests a word family, for example *resource, leverage, exploit, consume, deploy, asset, harness, own, interchangeable*.
- Immanuel Kant (1785), formula of humanity: never treat persons merely as a means.
- Martin Buber (1923): the I–It relation versus the I–Thou relation.
- Buddhist ethics of speech (right speech) gives principles but no word list.

Full references are in [SOURCES.md](SOURCES.md).

## Methodology

### 1. Candidate list

1. Start from seed words and from the notions in the sources above.
2. Expand the seed words through [WordNet](https://wordnet.princeton.edu/) synonyms and related words, so that the list is not invented by hand.
3. Add words from inclusive-terminology lists of style guides (Google, Microsoft) for technical jargon such as *master* / *slave*.
4. Record every word in [words.yaml](words.yaml) with its category and source. A word without an external source is marked `intuition`.
5. For each word, record in `keep` the technical senses that stay unchanged (see below).

### 2. Lexicon filter

The text under review contains a finite vocabulary (the first target repository has about 6,100 distinct words of three or more letters). Only these words are passed through annotated lexicons, and only the flagged words are reviewed:

- Harvard General Inquirer: category *Means* closely matches instrumental language; also *Power*, *Hostile*.
- NRC VAD Lexicon: about 20,000 words with a *dominance* score (control and submission).
- Moral Foundations Dictionary: words tagged by moral foundations such as harm and authority.

### 3. Contextual embedding method (critical)

Before the method runs, the words are prepared with [NLTK](https://www.nltk.org/) (Apache 2.0): tokenization, lemmatization, WordNet synonyms for the candidate list, and VADER for tonality. Details are in [SOURCES.md](SOURCES.md).

1. Pass the ~6,000 distinct words of the repository under review through embeddings from open-weight models, and compute a mean-context vector for each word.
2. For the candidate words from [words.yaml](words.yaml), measure how far their vector neighbours in the repository texts shift toward subordination and control compared with a neutral corpus.
3. Set the anomaly threshold statistically, not by eye. For example, a word is flagged when its shift exceeds two standard deviations. Everything below the threshold stays unmarked, and work continues.

[spaCy](https://spacy.io/) (MIT) is used for syntactic parsing and for separating the senses of a word by its context. spaCy computes no contextual vectors itself; BERT or RoBERTa can be plugged in through the spacy-transformers extension. Details are in [SOURCES.md](SOURCES.md).

#### Safeguards

1. **Multiple testing.** With about 6,000 words and a threshold of two standard deviations, roughly 5 % of the words, more than a hundred, exceed the threshold by chance alone. The threshold therefore controls the false discovery rate (Benjamini–Hochberg procedure), and the shifts are compared with those of random word sets.
2. **Comparable neutral corpus.** The neutral corpus consists of scientific prose, for example arXiv abstracts, rather than general text such as Wikipedia. Otherwise the filter flags scientific style instead of subordination and control.
3. **Agreement of models.** Two or three different open-weight models are run; a word is flagged only when the models agree.
4. **Rare words.** The mean vector of a rare word is noisy. A word needs a minimum number of occurrences, or its shift carries a confidence interval (for example by bootstrap).
5. **Control set.** Before any real run, the method is checked on a control set: clearly instrumental words have to be flagged, and clearly neutral words have to pass.
6. **Replacements.** For each flagged word, the filter proposes neutral alternatives from WordNet.
7. **Reproducibility.** Model versions, corpus versions and random seeds are pinned, so that every run can be repeated.

### 4. Linters

Accepted words can be turned into a style package for [Vale](https://vale.sh/), so that any repository can check its texts in CI. [alex](https://alexjs.com/) and [proselint](https://github.com/amperser/proselint) give further external rules.

### 5. Operating-system names

- The word *user* is built deep into operating systems (the `USER` directive, `useradd`, "non-root user") and stays unchanged in that sense.
- Any operating-system account name that contains the word *user* is replaced with a neutral name, unless the documentation of the system or package explicitly requires that exact name. This applies to account names created within a project and to default account names inherited from upstream packages alike.
- Examples:
  - `mambauser`, the default account of the official micromamba image, is renamed to `mamba` with the method from the micromamba-docker documentation (user and group ids unchanged);
  - an account such as `appuser` or `devuser` created in a Dockerfile becomes a name that describes its role, for example `app` or `runner`.
- A name stays unchanged only where the documentation requires it, or where no documented rename method exists, because an undocumented rename adds a layer on top of a layer and makes images diverge from upstream.

### 6. Imperative wording

Instructions to the reader describe how things work instead of commanding. For example, "Choose the variant by hardware" becomes "The variant depends on the hardware", and the heading "Which environment to choose" becomes "Which environment fits". The word itself stays where it carries a mathematical sense, such as "a chosen section".

### 7. Impersonal description

The texts describe the work impersonally. Personal pronouns that refer to the authors (we, our, ours, us, let's, I, me, my, mine) or address the reader (you, your, yours) are listed one by one in [words.yaml](words.yaml), so that an automated check catches each form. Quoted text from cited sources stays unchanged, and so do mathematical symbols such as *I* for an identity matrix.

### 8. Manual review while reading

The list grows during reading of the reviewed texts, before and alongside the automated methods. The list is expected to keep growing.

1. A reader flags a word or phrase that reads as instrumental, possessive, imperative, personal or ambiguous.
2. All occurrences in the reviewed repository are counted and a sample is read in context, so that the decision rests on the actual usage rather than on the word alone.
3. The senses found are separated into established technical terms and other usage. Technical terms go into `keep`.
4. A neutral replacement is chosen for the other usage and recorded in `note` with an example. The replacement describes the mechanism or the structure, not a substitute label.
5. The word is recorded with status `candidate`. A word that turns out to carry no problem is recorded with status `cleared`, so that it is not reviewed again.
6. Words in the explanations of this list are held to the same rules: an explanation does not use a flagged word outside its `keep` senses.
7. Changes in the reviewed repository follow in a separate pull request, after review.

Phrases are recorded as single entries when the problem lies in the combination, not in the words, for example "its own" and "our own", while "its" alone is neutral.

#### Categories

- **instrumentality**: treats something as a means to be used (use, tool, resource, object, user).
- **ownership**: implies possession (own, its own).
- **fungibility**: treats parts as replaceable without regard to their nature (interchangeable).
- **control and force**: domination or restriction (force, control, dominant, power, constrain).
- **coercion**: obligation imposed on the reader (need to, must).
- **harm and conflict**: violent or hostile imagery (target, attack, destroy).
- **programming jargon**: violent or hierarchical computing terms (kill, execute, abort, master, slave).
- **personal voice**: refers to the authors or addresses the reader (we, our own, you). The work is described impersonally.
- **imperative toward the reader**: commands the reader (choose). Instructions describe how things work.
- **dependence**: adds a nuance of dependence where a mechanism can be named (relies on a module, which is an import).
- **ambiguity**: has a second, unintended reading (lies in a subfolder).
- **technical term**, **reflexive pronoun**: categories of `cleared` words (embedded, itself).

### 9. Optional Detoxify run

1. [Detoxify](https://github.com/unitaryai/detoxify) (Apache 2.0) is an optional run. It can be started after the main checks of the filter when wanted.
2. Its results are always reviewed by hand afterwards, so that false positives on mathematical terms such as *dominant* are discarded.

Details are in [SOURCES.md](SOURCES.md).

## Words and expressions

An entry in [words.yaml](words.yaml) matches in one of two modes:

- `word` (default): the entry matches the word as a whole word.
- `pattern`: the entry matches the case-insensitive regular expressions listed in `patterns`, so that combinations are caught as well as the bare word, for example "the owner of", "X owns Y", "its own", "we show", "let us", "one object in three languages".

Ownership forms (ownership, owner, owned, owns, own) and personal voice (we, our, I, you), together with *object*, are matched in `pattern` mode. *I* is matched case-sensitively and not where it stands as a mathematical symbol, for example *I = 1*. Further entries move to `pattern` mode when a combination, not the bare word, carries the problem.

## Technical senses

Many listed words are also established terms in mathematics, physics or computing, for example *force* in mechanics or *power* in "power series". The optional `keep` field of a word lists the senses in which it stays unchanged. A review flags only the other senses, for example "force the user". Likewise, "numerical experiment" and "computer experiment" are established terms ([Computer experiment](https://en.wikipedia.org/wiki/Computer_experiment)).

## Stages

1. **Three decisions** before any run:
   - the open-weight models for contextual vectors (two or three, for example BERT and RoBERTa, with weights on Hugging Face under open licenses);
   - the neutral corpus of scientific prose (for example arXiv abstracts);
   - the subordination-and-control direction, defined externally through anchor words with high and low dominance scores from the NRC VAD Lexicon.
2. **Script** in this repository, run in GitHub Actions CI, so that every run is reproducible.
3. **Review** of the words above the threshold, then an update of [words.yaml](words.yaml).
4. **Fixes** in the reviewed repository, in a separate pull request.

The run itself is small: a few hundred thousand words take minutes, at most about an hour, on a CPU without a GPU. Most of the time goes to the decisions and the script.

## Licensing of sources

- Single words carry no copyright, so a word found in a lexicon can be listed here with a link to its source.
- Protected are the scores, the categories and the selection of each lexicon, and in the European Union also the database as a whole (sui generis database right): extracting a substantial part is not allowed, even though each word is free.
- Lexicons are therefore not copied into this repository. The NRC lexicons, for example, are free for non-commercial research only, while this repository is CC0.
- During a run, the script downloads the lexicons from their original sources and does not store them. The repository publishes only the derived results: which words are flagged and what was decided. Lexicon scores and tables are not published.
- WordNet carries a permissive license and may be included together with its license notice.
- This section reflects a general reading of copyright and database law, not legal advice.

## Files

- [words.yaml](words.yaml): the word list.
- [SOURCES.md](SOURCES.md): external sources and links.
- [LICENSE](LICENSE): CC0 1.0.
- [DHARMA.md](DHARMA.md): design notes of the filter, with the pass order and the canonical rules.
- [passes.yaml](passes.yaml): the filter passes in the order in which they run.
- [models.yaml](models.yaml): the registry of the models and the pass of each one.
- [rules.yaml](rules.yaml): cleanup rules.
- [verdicts.yaml](verdicts.yaml): verdicts of the verification pass.
- [stoplist.yaml](stoplist.yaml): Python keywords and standard library module names skipped by the lexicon filter.
- [VERSION](VERSION): the current version.
- [CHANGELOG.md](CHANGELOG.md): changes for each version.
- [TODO.txt](TODO.txt): open items.
- [filter/](filter/README.md): the filter code, tests and CI baselines.
- [environment/](environment/README.md): Conda environments for CPU, CUDA, and Metal, and the Docker images.

## Self-scan criteria

[criteria.yaml](criteria.yaml) is a draft proposal, pending agreement, for the
self-scan release criterion. It classifies hits into two buckets:
false_positive (false matches of the scanner) and violation (real findings
whose wording requires rewriting). The buckets follow the two verdict values,
false_positive and confirmed. Expected (intended mentions of flagged words) is
neither a bucket nor a verdict but an automatic statistical flag derived from
the dictionaries and the model statistics. The draft definition of clean
requires every hit to be in exactly one bucket and no violation to remain open.

## Self-scan rounds

[self-scan.yaml](self-scan.yaml) is a draft proposal, pending agreement, for
repeating the self-scan in rounds. A round is one complete self-scan that runs
all six passes of [passes.yaml](passes.yaml); the passes are the stages of a
single filter run, and a round is not a pass. In each round, an LLM review
assigns every hit to a bucket of [criteria.yaml](criteria.yaml) and records a
false_positive or confirmed verdict, or resolves a false match with an allow
rule. The text of every violation is then rewritten, and the next round scans
again. The rounds stop when, in the final round, no false_positive hit is left
without a verdict or an allow rule, and no violation is open.

## Versioning

This project follows [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html). [VERSION](VERSION) is the single source of the current version, and [CHANGELOG.md](CHANGELOG.md) records the changes for each version. A release is tagged `vX.Y.Z` on `main` after staging is merged into `main`. While the major version is 0, the interface may still change.

## Status

The lexicon filter and the dictionary scoring run in GitHub Actions CI on every push and pull request. The filter passes are defined in [passes.yaml](passes.yaml), and the model pass reads its models from [models.yaml](models.yaml). The contextual embedding method and the neutral corpus are the next stage. Words marked `candidate` are under discussion. Words marked `cleared` were reviewed and are not a problem; they are listed so that they are not reviewed again.
