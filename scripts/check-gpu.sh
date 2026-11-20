
#!/usr/bin/env bash
# Fail if the model loaded in Ollama is not fully on the GPU.
# Ollama decides GPU offload when the model is loaded and keeps that decision until it is unloaded,
# so a model loaded while VRAM was busy stays on the CPU even after the memory is freed.
set -euo pipefail
 
cd "$(dirname "$0")/.."
 
loaded=$(docker compose exec -T ollama ollama ps | tail -n +2)
 
if [ -z "$loaded" ]; then
  echo "No model loaded (it loads on the first request)."
  exit 0
fi
 
if grep -q '100% GPU' <<< "$loaded"; then
  echo "OK: model fully on GPU"
  exit 0
fi
 
echo "!!! model is not fully on GPU:"
echo "$loaded"
echo "Free the VRAM (close GPU-heavy apps), then run: docker compose restart ollama"
exit 1
 