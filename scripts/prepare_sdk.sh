#!/usr/bin/env bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
cd "$repo"
revision=ea69d5d53c0487842a74ba56bc70f26be0364b82
if [ ! -d .deps/agora-sdk/.git ]; then
  mkdir -p .deps
  git clone https://github.com/AgoraIO-Extensions/Agora-Golang-Server-SDK.git .deps/agora-sdk
fi
if [ "$(git -C .deps/agora-sdk rev-parse HEAD)" != "$revision" ]; then
  git -C .deps/agora-sdk checkout "$revision"
fi
if git -C .deps/agora-sdk apply --unidiff-zero --check "$repo/scripts/agora-callback-signature.patch" 2>/dev/null; then
  git -C .deps/agora-sdk apply --unidiff-zero "$repo/scripts/agora-callback-signature.patch"
elif ! git -C .deps/agora-sdk apply --unidiff-zero --reverse --check "$repo/scripts/agora-callback-signature.patch" 2>/dev/null; then
  echo 'Unexpected Agora wrapper state; patch could not be verified.' >&2
  exit 1
fi
if [ ! -f .deps/agora-sdk/agora_sdk/libagora_rtc_sdk.so ]; then
  # Downloads the native SDK selected by the pinned wrapper revision, not media fixtures.
  (cd .deps/agora-sdk && bash scripts/install_agora_sdk.sh)
fi
