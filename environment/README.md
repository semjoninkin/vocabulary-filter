# SPDX-License-Identifier: CC0-1.0

# Environment

Canonical description of the development environment for the semantic filter. The layout follows three variants: a CPU base, an NVIDIA CUDA variant, and an Apple Silicon placeholder.

```text
environment/
├── README.md
├── sync-conda-environments.sh                 # shared; checks */environment.yml
├── environment/
│   ├── environment.yml                        # name: semantic-filter (CPU, installed in CI and Docker)
│   ├── Dockerfile
│   ├── setup-environment.sh
│   ├── install-toolchain.sh
│   └── tests/
├── environment-cuda/
│   ├── environment.yml                        # name: semantic-filter-cuda (NVIDIA CUDA, not installed in CI)
│   ├── Dockerfile                             # nvidia/cuda:12.9.2-cudnn-runtime-ubuntu22.04 + micromamba 2.10.0
│   ├── README.md
│   ├── install-gpu-tools.sh
│   └── tests/
└── environment-metal/
    ├── environment.yml                        # name: semantic-filter-metal (Apple Silicon placeholder)
    ├── README.md
    └── tests/
```

## Which environment fits

The CPU base environment [environment/](./environment/) is always required. The GPU variants are added **on top of** it; they never replace it.

| Hardware | Required folders | Conda environments |
| --- | --- | --- |
| CPU only | [environment/](./environment/) | `semantic-filter` |
| NVIDIA CUDA GPU (Linux) | [environment/](./environment/) **plus** [environment-cuda/](./environment-cuda/) | `semantic-filter`, `semantic-filter-cuda` |
| Apple Silicon / Metal GPU (macOS) | [environment/](./environment/) **plus** [environment-metal/](./environment-metal/) | `semantic-filter`, `semantic-filter-metal` (placeholder) |

The CUDA variant is selected manually with `--env semantic-filter-cuda`. There is no automatic CUDA detection.

The names `semantic-filter`, `semantic-filter-cuda`, and `semantic-filter-metal` differ from the embeddings environments (`environment`, `environment-cuda`, `environment-metal`), so both projects can keep their environments on the same machine.

## Dependencies

Every dependency is pinned with an exact version directly in its `environment.yml`, and `pytorch` is also pinned with a build string. The channels are `conda-forge` and `nodefaults`. There is no pip section and there are no requirements files.

| Package | `semantic-filter` (CPU) | `semantic-filter-cuda` |
| --- | --- | --- |
| `python` | `3.12.16` | `3.12.16` |
| `pyyaml` | `6.0.5` | `6.0.5` |
| `pytest` | `9.2.0` | `9.2.0` |
| `nltk` | `3.10.4` | `3.10.4` |
| `spacy` | `3.8.21` | `3.8.21` |
| `spacy-model-en_core_web_sm` | `3.8.0` | `3.8.0` |
| `pytorch` | `2.15.0=cpu_generic_py312_he39f7a4_6` | `2.15.0=cuda129_generic_py312_hb604262_206` (CUDA 12.9) |
| `transformers` | `5.27.1` | `5.27.1` |

The CUDA build of `pytorch` comes from conda-forge, not from the `pytorch` and `nvidia` channels that embeddings specifies, because the `pytorch` channel stops at 2.5.1 while conda-forge has 2.15.0. Both variants therefore install the same PyTorch version.

[environment-metal/environment.yml](./environment-metal/environment.yml) is a placeholder for native Conda on Apple Silicon Macs. Its dependency list is empty (`dependencies: []`), as in embeddings.

## Setup

Preview the steps without changing anything:

```bash
bash environment/environment/setup-environment.sh --dry-run
bash environment/environment/setup-environment.sh --env semantic-filter-cuda --dry-run
```

Create or update the environments:

```bash
bash environment/environment/setup-environment.sh --env semantic-filter
bash environment/environment/setup-environment.sh --env semantic-filter-cuda   # NVIDIA CUDA GPU only
```

Options: `--env <name>` (default `semantic-filter`), `--recreate`, `--skip-tests`, `--dry-run`.

The shared script [sync-conda-environments.sh](./sync-conda-environments.sh) checks local Conda environments against every `environment/*/environment.yml` and makes no changes. A missing CPU base environment fails the check; absent CUDA and Metal environments are reported as skipped.

```bash
bash environment/sync-conda-environments.sh
```

## CI

The workflows [.github/workflows/validation-lexicon-filter.yml](../.github/workflows/validation-lexicon-filter.yml) and [.github/workflows/validate.yml](../.github/workflows/validate.yml) install the CPU environment from [environment/environment.yml](./environment/environment.yml) with `mamba-org/setup-micromamba@f457c30a868e4760d3a6fcea5f25dc655b8edf39` (v3.2.1) and micromamba `2.10.0-1`. Environment caching is enabled, with a separate cache key for each job.

| Job | Environment checks |
| --- | --- |
| Semantic Filter Tests and Dry Run | Runs the filter, the test suite, and the baseline comparisons in `semantic-filter` |
| Stage 2 Dictionary Scoring | Scores dictionaries in `semantic-filter` |
| validate | Checks `words.yaml` in `semantic-filter` |
| Conda CPU Environment | Runs the test suite in `semantic-filter`, runs `sync-conda-environments.sh`, and runs the setup dry run for `semantic-filter-cuda` |
| Docker Image Build & Test (environment) | Builds the CPU image from [environment/Dockerfile](./environment/Dockerfile), runs the filter test suite inside the container, and scans the image for verified secrets |

CI never installs `semantic-filter-cuda` or `semantic-filter-metal`. The CUDA variant appears in CI only as a dry run of the setup script.

The conda-forge Python package omits most of the CPython regression suite. The interpreter check `filter/validate_interpreter.sh` downloads the matching CPython source archive from python.org to run those regression tests.

## Docker images

The Docker layout follows embeddings. The repository root also contains [`.dockerignore`](../.dockerignore).

### CPU Docker image

[`environment/Dockerfile`](./environment/Dockerfile) builds the CPU container image from `mambaorg/micromamba:2.10.0-debian13-slim` and [`environment/environment.yml`](./environment/environment.yml). It installs the same native build software as [`install-toolchain.sh`](./environment/install-toolchain.sh), verifies Python `3.12.16`, the CPU build of PyTorch `2.15.0`, transformers `5.27.1`, and spaCy `3.8.21` with `en_core_web_sm`, and defines a healthcheck. Its default command runs the filter test suite:

```bash
docker build -f environment/environment/Dockerfile -t semantic-filter-env .
docker run --rm semantic-filter-env
# Override the default command, for example to open a shell:
docker run --rm -it semantic-filter-env micromamba run -n semantic-filter bash
```

GitHub Actions CI builds this image as `semantic-filter-env:ci`, runs the same default command inside the container, scans the built image for verified secrets with TruffleHog, and on `push` publishes it to the GitHub Container Registry under the repository name with the commit SHA as its tag. Only a push to `main` also publishes the image with the `latest` tag and with the version tag read from [VERSION](../VERSION). A pushed Git tag `vX.Y.Z` that matches VERSION publishes the image with the version tag and the `stable` tag; a tag that does not match VERSION fails the job.

### CUDA Docker image

[`environment-cuda/Dockerfile`](./environment-cuda/Dockerfile) builds a GPU container image from `nvidia/cuda:12.9.2-cudnn-runtime-ubuntu22.04` and [`environment-cuda/environment.yml`](./environment-cuda/environment.yml). The CUDA 12.9 base matches the conda-forge `pytorch` build `cuda129_generic_py312_hb604262_206`. the embeddings CUDA image is based on `nvidia/cuda:12.4.1-cudnn-runtime-ubuntu22.04`, because its CUDA environment pins `pytorch-cuda=12.4`. micromamba `2.10.0` is copied from the CPU base image, and the environment is created with `CONDA_OVERRIDE_CUDA="12.9"`. The build checks Python `3.12.16`, PyTorch `2.15.0`, and a CUDA build version starting with `12.9`. The default command prints the Python and PyTorch versions and CUDA availability. The CUDA image is not built or run by CI, because the GitHub-hosted runners are CPU-only.

```bash
docker build -f environment/environment-cuda/Dockerfile -t semantic-filter-env-cuda .
docker run --rm --gpus all semantic-filter-env-cuda
```

Running with GPU access requires an NVIDIA GPU host and the NVIDIA Container Toolkit. The build itself does not require a GPU.

### Apple Silicon / Metal

Linux containers cannot access the Apple Metal GPU, so [environment-metal/](./environment-metal/) has no Dockerfile, as in embeddings.

### System and GPU programs

[`environment/install-toolchain.sh`](./environment/install-toolchain.sh) installs the native build packages (`gcc`, `g++`, `clang`, `gfortran`, `cmake`, `make`, `pkg-config`, `ninja-build`) on Debian with `apt` and then checks each program with `--version`. [`environment-cuda/install-gpu-tools.sh`](./environment-cuda/install-gpu-tools.sh) optionally installs `nvidia-smi` on a Debian host that has an NVIDIA GPU, and exits `0` when no NVIDIA GPU is detected. Both scripts support `--dry-run`. Unlike embeddings, CI does not run `install-gpu-tools.sh`; the Conda CPU Environment job keeps the checks it already had.

```bash
bash environment/environment/install-toolchain.sh --dry-run
bash environment/environment-cuda/install-gpu-tools.sh --dry-run
```

### Differences from embeddings

- Paths are under `environment/` instead of `bootstrap/environment/`, and the Conda environment names are `semantic-filter` and `semantic-filter-cuda`.
- The runtime checks inside the images assert the packages pinned here. embeddings checks mpmath, Pillow, and SageMath, which this repository does not include.
- The CPU image also installs `git`, which embeddings does not. Two tests in `filter/tests` create temporary Git repositories with `git init`, and the filter asks Git which untracked files are ignored.
- The default command of the CPU image runs `python -m pytest -v -W error -p no:cacheprovider filter/tests --ignore=filter/fixtures/code`, the same suite CI runs.
- The CUDA image is built on the CUDA 12.9 base image, as described above.
- The Docker actions in CI are pinned by commit SHA, matching the micromamba action in the other jobs. embeddings pins them by version tag.
- Base images are pinned by tag, as in embeddings, not by digest.
- embeddings moves the `latest` image tag on a push to any branch. Here only a push to `main` moves it, so `latest` always points to an image built from `main`.
