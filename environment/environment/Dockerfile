# SPDX-License-Identifier: CC0-1.0
# CPU environment built strictly from environment/environment/environment.yml
# (conda-forge and nodefaults, no pip). Base image and micromamba 2.10.0 match
# the embeddings CPU image and the micromamba version installed in CI.
FROM mambaorg/micromamba:2.10.0-debian13-slim

LABEL org.opencontainers.image.title="semantic-filter (environment)" \
      org.opencontainers.image.description="Reproducible CPU environment for the semantic filter (Python 3.12.16, PyTorch 2.15.0 CPU, transformers 5.27.1)" \
      org.opencontainers.image.licenses="CC0-1.0"

ENV DEBIAN_FRONTEND=noninteractive \
    ENV_NAME="semantic-filter" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# 1. Install the same native C/C++/Fortran/CMake/Ninja build toolchain as install-toolchain.sh
USER root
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
      git \
      ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# 2. Rename the default micromamba account to a neutral name
#    (supported method from the micromamba-docker documentation; user and group ids unchanged)
ARG NEW_MAMBA_USER=mamba
RUN usermod "--login=${NEW_MAMBA_USER}" "--home=/home/${NEW_MAMBA_USER}" --move-home "${MAMBA_USER}" && \
    groupmod "--new-name=${NEW_MAMBA_USER}" "${MAMBA_USER}" && \
    echo "${NEW_MAMBA_USER}" > /etc/arg_mamba_user
ENV MAMBA_USER=${NEW_MAMBA_USER}

# 3. Create the Conda environment strictly from environment/environment.yml (cached build step)
USER $MAMBA_USER
ARG BUILD_ENV_FILE=/tmp/environment.yml
COPY --chown=$MAMBA_USER:$MAMBA_USER environment/environment/environment.yml ${BUILD_ENV_FILE}
RUN micromamba create -y -f ${BUILD_ENV_FILE} && \
    micromamba clean --all --yes && \
    rm -f ${BUILD_ENV_FILE}

# 4. Verify pinned runtime invariants inside the image
RUN micromamba run -n semantic-filter python -c "\
import sys, torch, transformers, spacy, nltk, yaml, pytest; \
assert sys.version.split()[0] == '3.12.16', sys.version; \
assert torch.__version__.split('+')[0] == '2.15.0', torch.__version__; \
assert torch.version.cuda is None, torch.version.cuda; \
assert transformers.__version__ == '5.27.1', transformers.__version__; \
assert spacy.__version__ == '3.8.21', spacy.__version__; \
spacy.load('en_core_web_sm'); \
print('Verified container runtime:', sys.version.split()[0], 'torch', torch.__version__, 'transformers', transformers.__version__, 'spacy', spacy.__version__)"

# 5. Copy repository workspace
ARG CONTAINER_WORKDIR=/workspace
ENV CONTAINER_WORKDIR=${CONTAINER_WORKDIR}

WORKDIR ${CONTAINER_WORKDIR}
COPY --chown=$MAMBA_USER:$MAMBA_USER . ./

# 6. Container healthcheck (foundation for blue-green rollout)
HEALTHCHECK --interval=30s --timeout=20s --start-period=10s --retries=3 \
    CMD micromamba run -n semantic-filter python -c "import sys, torch; assert sys.version.split()[0] == '3.12.16'; assert torch.version.cuda is None"

# Default command runs the filter test suite
CMD ["python", "-m", "pytest", "-v", "-W", "error", "-p", "no:cacheprovider", "filter/tests", "--ignore=filter/fixtures/code"]
