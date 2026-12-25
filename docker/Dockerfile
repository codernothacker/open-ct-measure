# The worker: our code plus one environment per model. Weights are mounted, not baked in.
# CPU only by default. For an NVIDIA GPU: --build-arg TORCH=cu128 and CTMEASURE_DEVICE=gpu.
FROM ghcr.io/astral-sh/uv:0.9-python3.12-bookworm-slim
ARG TORCH=cpu
ENV UV_COMPILE_BYTECODE=0 UV_LINK_MODE=copy UV_NO_CACHE=1 CTMEASURE_HOME=/app MPLCONFIGDIR=/tmp/mpl
RUN apt-get update && apt-get install -y --no-install-recommends git libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app

# Exact versions from the lock files, installed without looking for more. PyTorch's CPU build does
# not need the CUDA packages. vtk only draws TotalSegmentator's previews, which we don't use, and
# has no wheel for 64-bit ARM.
COPY envs/totalseg/pyproject.toml envs/totalseg/uv.lock envs/totalseg/
COPY envs/medsam/pyproject.toml envs/medsam/uv.lock envs/medsam/
RUN set -eu; \
    skip='^(vtk|fury)=='; [ "$TORCH" != cpu ] || skip='^(vtk|fury|triton|cuda-[a-z]+|nvidia-[a-z0-9-]+)=='; \
    for env in totalseg medsam; do \
        uv export -q --frozen --no-hashes --no-annotate --project envs/$env | grep -vE "$skip" > /tmp/$env.txt; \
        uv venv -q --python 3.12 envs/$env/.venv; \
        uv pip install -q --python envs/$env/.venv --no-deps --torch-backend $TORCH -r /tmp/$env.txt; \
    done

# Python 3.11 comes from uv. Its default place is root's home, which the worker can't read.
ENV UV_PYTHON_INSTALL_DIR=/opt/python
# On 64-bit ARM, TensorFlow 2.12 is an empty package that points to tensorflow-cpu-aws.
COPY envs/c2c/pyproject.toml envs/c2c/uv.lock envs/c2c/setup.sh envs/c2c/
RUN set -eu; ./envs/c2c/setup.sh; rm -rf envs/c2c/src/.git; \
    if [ "$(uname -m)" = aarch64 ]; then \
        uv pip install -q --python envs/c2c/.venv tensorflow-cpu-aws==2.12.0; fi

COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src src
RUN uv sync -q --frozen --no-default-groups
COPY envs/c2c/run.py envs/c2c/
COPY envs/medsam/run.py envs/medsam/
COPY envs/totalseg/run.py envs/totalseg/
COPY scripts scripts

RUN useradd --uid 1000 worker && mkdir -p weights reports boxes && chown worker weights reports boxes
USER worker
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
CMD ["python", "-m", "ctmeasure.service.worker"]
