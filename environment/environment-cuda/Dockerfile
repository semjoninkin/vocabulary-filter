# SPDX-License-Identifier: CC0-1.0
# CUDA environment built strictly from environment/environment-cuda/environment.yml
# (PyTorch 2.15.0 CUDA build cuda129 from conda-forge).
# Base image: official NVIDIA CUDA 12.9 runtime with cuDNN, matching the cuda129 build.
# Build from the repository root:
#   docker build -f environment/environment-cuda/Dockerfile -t semantic-filter-env-cuda .
# Run on an NVIDIA GPU host with the NVIDIA Container Toolkit:
#   docker run --rm --gpus all semantic-filter-env-cuda
# Not built or run by GitHub Actions CI (CPU-only runners); CI builds environment/environment/Dockerfile.
FROM nvidia/cuda:12.9.2-cudnn-runtime-ubuntu22.04

LABEL org.opencontainers.image.title="semantic-filter (environment-cuda)" \
      org.opencontainers.image.description="Reproducible NVIDIA CUDA environment for the semantic filter (Python 3.12.16, PyTorch 2.15.0 CUDA 12.9)" \
      org.opencontainers.image.licenses="CC0-1.0"

ENV DEBIAN_FRONTEND=noninteractive \
    MAMBA_ROOT_PREFIX=/opt/conda \
    ENV_NAME="semantic-filter-cuda" \
    CONDA_OVERRIDE_CUDA="12.9" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# 1. Install the native build toolchain and packages needed by micromamba
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
      gcc \
      g++ \
      clang \
      gfortran \
      cmake \
      make \
      pkg-config \
      ninja-build \
      bzip2 \
      ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# 2. Install micromamba 2.10.0 (same toolchain version as the CPU image) and a non-root user
COPY --from=mambaorg/micromamba:2.10.0-debian13-slim /bin/micromamba /usr/local/bin/micromamba
ARG CONTAINER_WORKDIR=/workspace
ENV CONTAINER_WORKDIR=${CONTAINER_WORKDIR}

RUN groupadd --gid 1000 mamba && \
    useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash mamba && \
    mkdir -p "${MAMBA_ROOT_PREFIX}" "${CONTAINER_WORKDIR}" && \
    chown -R mamba:mamba "${MAMBA_ROOT_PREFIX}" "${CONTAINER_WORKDIR}"

# 3. Create the semantic-filter-cuda Conda environment strictly from environment-cuda/environment.yml (cached build step)
USER mamba
ARG BUILD_ENV_FILE=/tmp/environment-cuda.yml
COPY --chown=mamba:mamba environment/environment-cuda/environment.yml ${BUILD_ENV_FILE}
RUN micromamba create -y -f ${BUILD_ENV_FILE} && \
    micromamba clean --all --yes && \
    rm -f ${BUILD_ENV_FILE}

# 4. Verify pinned runtime invariants inside the image (no GPU required at build time)
RUN micromamba run -n semantic-filter-cuda python -c "\
import sys, torch, transformers; \
assert sys.version.split()[0] == '3.12.16', sys.version; \
assert torch.__version__.split('+')[0] == '2.15.0', torch.__version__; \
assert torch.version.cuda is not None and torch.version.cuda.startswith('12.9'), torch.version.cuda; \
assert transformers.__version__ == '5.27.1', transformers.__version__; \
print('Verified container runtime:', sys.version.split()[0], 'torch', torch.__version__, 'cuda', torch.version.cuda)"

# 5. Copy repository workspace
WORKDIR ${CONTAINER_WORKDIR}
COPY --chown=mamba:mamba . ./

# 6. Container healthcheck: Python version and the CUDA build of torch (does not require a GPU)
HEALTHCHECK --interval=30s --timeout=20s --start-period=10s --retries=3 \
    CMD micromamba run -n semantic-filter-cuda python -c "import sys, torch; assert sys.version.split()[0] == '3.12.16'; assert torch.version.cuda.startswith('12.9')"

# Default command reports Python and PyTorch versions and CUDA availability
CMD ["micromamba", "run", "-n", "semantic-filter-cuda", "python", "-c", "import sys, torch; print('Python', sys.version.split()[0]); print('PyTorch', torch.__version__, '| CUDA build', torch.version.cuda, '| torch.cuda.is_available():', torch.cuda.is_available())"]
