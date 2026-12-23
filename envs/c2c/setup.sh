#!/bin/sh
# Create the Comp2Comp environment: dependencies from uv.lock plus a pinned source checkout.
# Comp2Comp cannot be installed as a package: comp2comp/models has no __init__.py, so its
# setup.py leaves that folder out. run.py imports it from envs/c2c/src instead.
set -eu
cd "$(dirname "$0")"
COMMIT=fa617e2d0d2d02f59c7d8322e4ffc5375213eb7b
REPO=${COMP2COMP_REPO:-https://github.com/StanfordMIMI/Comp2Comp}
uv sync --project .
if [ ! -d src ]; then
    git init -q src
    git -C src fetch -q --depth 1 "$REPO" "$COMMIT"
fi
git -C src checkout -q --detach "$COMMIT"
git -C src rev-parse HEAD
