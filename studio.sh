#!/bin/sh
set -eu
CDPATH=
cd -P "$(dirname "$0")"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
if [ -z "${COLORS_MATCHED_DATA:-}${COLORS_DATA:-}" ]; then
  for folder in data ../data; do
    if [ -f "$folder/matched-index.json" ]; then
      export COLORS_MATCHED_DATA="$PWD/$folder"
      break
    fi
  done
fi
exec sh ./setup.sh --run studio --open "$@"
