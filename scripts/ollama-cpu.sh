#!/usr/bin/env bash
# Start Ollama in CPU mode.
#
# This machine's CUDA is broken (llama-server crashes with
# "device kernel image is invalid"), which makes every model call 500 and
# silently fall back to canned replies. Forcing CPU mode avoids the GPU path.
#
# Usage: scripts/ollama-cpu.sh   (run this instead of `ollama serve`)
set -euo pipefail

pkill -f "ollama serve" 2>/dev/null || true
sleep 1

echo "Starting Ollama in CPU mode (CUDA disabled)…"
CUDA_VISIBLE_DEVICES="" exec "${OLLAMA_BIN:-$HOME/.local/bin/ollama}" serve
