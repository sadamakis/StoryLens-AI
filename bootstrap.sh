#!/usr/bin/env bash
# Create a new StoryLens team repo from this template and set up this machine.
# Same options as template/tools/bootstrap/bootstrap.sh (run it with --help).
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$here/template/tools/bootstrap/bootstrap.sh" --template "$here" "$@"
