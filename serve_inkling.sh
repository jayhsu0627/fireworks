#!/usr/bin/env bash
# Start the Inkling 2 Mini grading server on this GPU machine (127.0.0.1:8000 by default).
# Extra flags go to inkling_server.py, e.g. ./serve_inkling.sh --port 8001
# LD_LIBRARY_PATH is unset because ~/.bashrc's CUDA 12.9 path breaks bf16 matmuls in this env.
cd "$(dirname "$0")"
exec env -u LD_LIBRARY_PATH HF_HOME=/mnt/drive_b/hf_cache HF_HUB_OFFLINE=1 \
  /mnt/drive_b/loop/gpuenv/bin/python -u inkling_server.py "$@"
