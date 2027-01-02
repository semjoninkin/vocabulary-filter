# Changelog

All notable changes to this project are recorded in this file. Versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html). The current
version is stored in [VERSION](./VERSION).

## 0.1.0 (unreleased)

First versioned state of the repository.

### Added

- Stage 1 word filter: tokenization, stemming, spaCy lemmatization, matching
  against `words.yaml`, and a JSON report.
- Stage 2 dictionary scoring with the General Inquirer, pinned by SHA-256.
- Filter passes defined in `passes.yaml`: lexical, dictionary, cleanup before
  and after the model passes, model, and verification.
- Model registry in `models.yaml` with openly licensed classifiers.
- Canonical filter design in `DHARMA.md`.
- Conda environments for CPU, CUDA and Metal, pinned from conda-forge.
- Docker images for CPU and CUDA, with a CI job that runs the test suite
  inside the container.
- Repository settings applied by `.github/repo-settings.sh`: protection for
  staging and main, required checks, and merge methods.
- Opt-in self-scan of the `filter/` directory (`--include-filter`) with a
  report-only self-scan in CI; the rules and verdicts check covers
  code, configuration, and `filter/`.
- Draft self-scan criteria in `criteria.yaml`: false_positive and violation
  buckets, and an automatic expected flag.
- Draft self-scan rounds in `self-scan.yaml`: the round and the stop condition.
- Self-scan round 1: initial allow rules in `rules.yaml`, LLM review verdicts in
  `verdicts.yaml`, and rewritten prose and configuration comments.
- Self-scan round 2: rewritten code identifiers, docstrings, comments, error
  messages, and shell scripts; pruned obsolete verdicts and rules.
