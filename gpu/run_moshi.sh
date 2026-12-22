#!/usr/bin/env bash
# Run the stock Kyutai Moshi server on a JarvisLabs GPU container.
# Listens on port 6006 (the first JarvisLabs HTTPS endpoint port).
set -euo pipefail

pip install moshi

exec moshi-server-py --host 0.0.0.0 --port "${PORT:-6006}" --static none
