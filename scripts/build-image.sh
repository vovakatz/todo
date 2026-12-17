#!/usr/bin/env bash
# Build the Family ToDo image for the NAS's CPU type and save it as a .tar
# that Container Manager can import (Image → Add → Add from file).
#   scripts/build-image.sh amd64   # Intel/AMD NAS (x86_64)
#   scripts/build-image.sh arm64   # ARM NAS (aarch64)
set -euo pipefail
arch="${1:-}"
if [[ "$arch" != "amd64" && "$arch" != "arm64" ]]; then
  echo "usage: $0 amd64|arm64" >&2
  exit 1
fi
cd "$(dirname "$0")/.."
docker buildx build --platform "linux/$arch" -t family-todo:latest \
  -o "type=docker,dest=family-todo-$arch.tar" .
echo "Wrote $(pwd)/family-todo-$arch.tar"
