#!/usr/bin/env bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
cd "$repo"
if [ ! -d .deps/agora-sdk/go_sdk ]; then
  echo 'Run scripts/prepare_sdk.sh first.' >&2
  exit 1
fi
mkdir -p .build
export GOMAXPROCS=1
export LD_LIBRARY_PATH="$repo/.deps/agora-sdk/agora_sdk${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cd transport/agora
go test -p 1 ./...
go build -p 1 -o ../../.build/agora-bridge .
