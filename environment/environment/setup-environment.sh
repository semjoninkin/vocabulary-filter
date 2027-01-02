#!/usr/bin/env bash
# SPDX-License-Identifier: CC0-1.0
# Create or update one Conda environment declared under environment/.
# The environment is selected manually with --env. There is no automatic
# CUDA detection.
#
# Usage:
#   bash environment/environment/setup-environment.sh [options]
#
# Options:
#   --env <name>   Environment to set up. Accepted names:
#                  semantic-filter (default), semantic-filter-cuda,
#                  semantic-filter-metal, and the folder names
#                  environment, environment-cuda, environment-metal.
#   --recreate     Remove an existing environment with that name and create
#                  it again from its YAML file.
#   --skip-tests   Skip the test suite.
#   --dry-run      Print the planned steps without changing any environment.
#   -h, --help     Show this help message and exit.

set -euo pipefail

ENV_ARG="semantic-filter"
RECREATE=0
SKIP_TESTS=0
DRY_RUN=0

usage() {
  cat <<'USAGE'
Usage: environment/environment/setup-environment.sh [options]

Create or update one Conda environment declared under environment/.
The environment is selected manually with --env.

Options:
  --env <name>   semantic-filter (default), semantic-filter-cuda,
                 semantic-filter-metal, or the folder names environment,
                 environment-cuda, environment-metal
  --recreate     Remove the existing environment and create it from YAML
  --skip-tests   Skip the test suite
  --dry-run      Print planned steps without making changes
  -h, --help     Show this help message and exit

Environment variables:
  MAMBA_BIN      Optional path to mamba or micromamba
  CONDA_BIN      Optional path to conda
USAGE
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --env)
      if [ "$#" -lt 2 ]; then
        printf 'Error: --env requires an argument.\n' >&2
        exit 2
      fi
      ENV_ARG="$2"
      shift
      ;;
    --recreate) RECREATE=1 ;;
    --skip-tests) SKIP_TESTS=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      printf 'Error: unknown option: %s\n' "$1" >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

case "${ENV_ARG}" in
  semantic-filter|environment)
    FOLDER="environment"
    ENV_NAME="semantic-filter"
    ;;
  semantic-filter-cuda|environment-cuda)
    FOLDER="environment-cuda"
    ENV_NAME="semantic-filter-cuda"
    ;;
  semantic-filter-metal|environment-metal)
    FOLDER="environment-metal"
    ENV_NAME="semantic-filter-metal"
    ;;
  *)
    printf 'Error: unknown environment: %s\n' "${ENV_ARG}" >&2
    exit 2
    ;;
esac

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ENV_BASE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
YAML_FILE="${ENV_BASE_DIR}/${FOLDER}/environment.yml"

if [ ! -f "${YAML_FILE}" ]; then
  printf 'Error: environment YAML not found: %s\n' "${YAML_FILE}" >&2
  exit 1
fi

find_manager() {
  local candidate
  for candidate in "${MAMBA_BIN:-}" "${CONDA_BIN:-}"; do
    if [ -n "${candidate}" ] && [ -x "${candidate}" ]; then
      printf '%s\n' "${candidate}"
      return 0
    fi
  done
  for candidate in mamba micromamba conda; do
    if command -v "${candidate}" >/dev/null 2>&1; then
      command -v "${candidate}"
      return 0
    fi
  done
  for candidate in \
    "${HOME}/miniforge3/bin/mamba" \
    "${HOME}/miniforge3/bin/conda" \
    "${HOME}/micromamba/bin/micromamba" \
    "${HOME}/miniconda3/bin/conda"
  do
    if [ -x "${candidate}" ]; then
      printf '%s\n' "${candidate}"
      return 0
    fi
  done
  return 1
}

PKG_MGR="$(find_manager || true)"
if [ -z "${PKG_MGR}" ]; then
  printf 'Error: no mamba, micromamba, or conda executable found.\n' >&2
  exit 1
fi

env_exists() {
  "${PKG_MGR}" env list | awk -v env_name="${ENV_NAME}" '
    /^[[:space:]]*#/ || /^[[:space:]]*$/ { next }
    $1 == env_name { found = 1 }
    END { exit(found ? 0 : 1) }
  '
}

printf '=== Setup Environment (%s) ===\n' "$([ "${DRY_RUN}" -eq 1 ] && printf 'DRY-RUN' || printf 'APPLY')"
printf 'Repository root: %s\n' "${REPO_ROOT}"
printf 'Environment:     %s\n' "${ENV_NAME}"
printf 'YAML file:       %s\n' "${YAML_FILE#"${REPO_ROOT}/"}"
printf 'Package manager: %s\n' "${PKG_MGR}"
printf 'Recreate mode:   %s\n' "$([ "${RECREATE}" -eq 1 ] && printf 'yes' || printf 'no')"
printf 'Run tests:       %s\n\n' "$([ "${SKIP_TESTS}" -eq 1 ] && printf 'no' || printf 'yes')"

if [ "${FOLDER}" = "environment-metal" ]; then
  printf 'The Metal environment is a placeholder with no dependencies yet.\n'
fi

if [ "${DRY_RUN}" -eq 1 ]; then
  step=1
  if [ "${RECREATE}" -eq 1 ]; then
    printf '[PLAN] %d. Remove existing environment if present: %s env remove -n %s -y\n' "${step}" "${PKG_MGR}" "${ENV_NAME}"
    step=$((step + 1))
    printf '[PLAN] %d. Create fresh environment from YAML: %s env create -f %s -y\n' "${step}" "${PKG_MGR}" "${YAML_FILE#"${REPO_ROOT}/"}"
  else
    printf '[PLAN] %d. Create or update environment from YAML: %s env create/update -n %s -f %s\n' "${step}" "${PKG_MGR}" "${ENV_NAME}" "${YAML_FILE#"${REPO_ROOT}/"}"
  fi
  step=$((step + 1))
  printf '[PLAN] %d. Run sync-conda-environments.sh (read-only check)\n' "${step}"
  if [ "${SKIP_TESTS}" -eq 0 ] && [ "${FOLDER}" = "environment" ]; then
    step=$((step + 1))
    printf '[PLAN] %d. Run pytest -v -W error filter/tests\n' "${step}"
  fi
  printf '\nDry-run complete. No changes were made.\n'
  exit 0
fi

if [ "${FOLDER}" = "environment-metal" ]; then
  printf 'Refusing to create the Metal placeholder until its dependencies are defined.\n' >&2
  exit 1
fi

if [ "${RECREATE}" -eq 1 ]; then
  if env_exists; then
    printf '=== Removing existing environment %s ===\n' "${ENV_NAME}"
    "${PKG_MGR}" env remove -n "${ENV_NAME}" -y
  fi
  printf '=== Creating %s from YAML ===\n' "${ENV_NAME}"
  "${PKG_MGR}" env create -f "${YAML_FILE}" -y
elif env_exists; then
  printf '=== Updating existing %s from YAML ===\n' "${ENV_NAME}"
  "${PKG_MGR}" env update -n "${ENV_NAME}" -f "${YAML_FILE}" --prune -y
else
  printf '=== Creating %s from YAML ===\n' "${ENV_NAME}"
  "${PKG_MGR}" env create -f "${YAML_FILE}" -y
fi

printf '\n=== Checking environment names ===\n'
bash "${ENV_BASE_DIR}/sync-conda-environments.sh"

if [ "${SKIP_TESTS}" -eq 0 ] && [ "${FOLDER}" = "environment" ]; then
  printf '\n=== Running tests in %s ===\n' "${ENV_NAME}"
  (
    cd "${REPO_ROOT}"
    "${PKG_MGR}" run -n "${ENV_NAME}" python -m pytest -v -W error -p no:cacheprovider filter/tests --ignore=filter/fixtures/code
  )
fi

printf '\nSetup completed for %s.\n' "${ENV_NAME}"
