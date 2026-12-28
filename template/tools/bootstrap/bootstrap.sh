#!/usr/bin/env bash
# StoryLens bootstrap: set up this machine, and optionally create a new team repo.
#
#   New team repo : ./bootstrap.sh from the StoryLens template folder (or --template <path or Git URL>)
#   Joining a team: clone the team repo and run tools/bootstrap/bootstrap.sh from it
#
# Asks where the team repo and the Python virtual environment should live, warns about cloud-synced
# folders, installs the StoryLens CLI and checks the machine. It never asks for database passwords.
#
# Options: --template SRC  --repo-path DIR  --venv-path DIR  --non-interactive  --initial-commit  --no-git
#          --deck-template FILE  --workbook-template FILE (your own PowerPoint / Excel template)
#          --copier-arg ARG (repeatable; passed to `copier copy`)
set -euo pipefail

TEMPLATE="" REPO_PATH="" VENV_PATH="" NON_INTERACTIVE=0 INITIAL_COMMIT=0 NO_GIT=0
DECK_TEMPLATE="" WORKBOOK_TEMPLATE=""
COPIER_ARGS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --template) TEMPLATE="$2"; shift 2 ;;
    --repo-path) REPO_PATH="$2"; shift 2 ;;
    --venv-path) VENV_PATH="$2"; shift 2 ;;
    --deck-template) DECK_TEMPLATE="$2"; shift 2 ;;
    --workbook-template) WORKBOOK_TEMPLATE="$2"; shift 2 ;;
    --non-interactive) NON_INTERACTIVE=1; shift ;;
    --initial-commit) INITIAL_COMMIT=1; shift ;;
    --no-git) NO_GIT=1; shift ;;
    --copier-arg) COPIER_ARGS+=("$2"); shift 2 ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

step() { printf '\n==> %s\n' "$1"; }
warn() { printf 'WARN  %s\n' "$1"; }

ask() {  # ask "Prompt" "default" -> echoes answer
  local prompt="$1" default="$2" answer=""
  if [[ $NON_INTERACTIVE -eq 1 ]]; then echo "$default"; return; fi
  read -r -p "$prompt${default:+ [$default]}: " answer </dev/tty || true
  echo "${answer:-$default}"
}

yes_no() {  # yes_no "Prompt" y|n -> exit status 0 for yes
  local prompt="$1" default="$2" answer=""
  if [[ $NON_INTERACTIVE -eq 1 ]]; then [[ $default == y ]]; return; fi
  read -r -p "$prompt $([[ $default == y ]] && echo '[Y/n]' || echo '[y/N]') " answer </dev/tty || true
  answer="${answer:-$default}"
  [[ "$(printf '%s' "$answer" | tr '[:upper:]' '[:lower:]')" == y* ]]
}

abspath() { python_cmd -c 'import os,sys; print(os.path.abspath(os.path.expanduser(sys.argv[1])))' "$1"; }

cloud_provider() {
  local p; p="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  case "$p" in
    *onedrive*) echo "OneDrive" ;;
    */dropbox|*/dropbox/*|*"/dropbox ("*) echo "Dropbox" ;;
    *"/mobile documents/"*|*"/icloud drive"*|*iclouddrive*) echo "iCloud Drive" ;;
    *"/google drive"*|*"/my drive"*|*googledrive*) echo "Google Drive" ;;
    */library/cloudstorage/*) echo "a cloud storage provider" ;;
    */box|*/box/*|*"/box sync"*) echo "Box" ;;
    *) echo "" ;;
  esac
}

location_ok() {  # location_ok PATH WHAT
  local provider; provider="$(cloud_provider "$1")"
  [[ -z $provider ]] && return 0
  warn "$2 is inside $provider ($1)."
  warn "Cloud sync can lock or corrupt Git folders and virtual environments; a local folder is recommended."
  [[ $NON_INTERACTIVE -eq 1 ]] && return 0
  yes_no "Use this location anyway?" n
}

PYTHON=()
find_python() {
  local check='import sys; print("%d.%d" % sys.version_info[:2]); sys.exit(0 if sys.version_info >= (3, 10) else 1)'
  for candidate in python3 python "py -3"; do
    # shellcheck disable=SC2086
    if command -v ${candidate%% *} >/dev/null 2>&1 && version=$($candidate -c "$check" 2>/dev/null); then
      read -r -a PYTHON <<< "$candidate"; PYTHON_VERSION="$version"; return 0
    fi
  done
  return 1
}
python_cmd() { "${PYTHON[@]}" "$@"; }

venv_python() {
  for rel in bin/python Scripts/python.exe; do
    [[ -x "$1/$rel" || -f "$1/$rel" ]] && { echo "$1/$rel"; return 0; }
  done
  return 1
}

select_template() {  # select_template KIND LABEL TYPES GIVEN
  local kind="$1" label="$2" types="$3" path="$4"
  # Only offered when the team makes this kind of deliverable (scaffold created brand/<kind>.*).
  compgen -G "brand/$kind.*" >/dev/null || return 0
  [[ -z $path ]] && path="$(ask "Path to your own $label template ($types), or press Enter to keep the neutral one" "")"
  while [[ -n $path ]]; do
    "$VPY" -m storylens brand use "--$kind" "$path" && return 0
    if [[ $NON_INTERACTIVE -eq 1 ]]; then echo "Could not use the $label template $path." >&2; exit 1; fi
    path="$(ask "Try another path, or press Enter to keep the neutral one" "")"
  done
  echo "Keeping the neutral $label template. You can change it later: storylens brand use --$kind <file>"
}

echo "StoryLens — from trusted data to executive stories."

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXISTING_REPO=""
if [[ -z $TEMPLATE && -f "$script_dir/../../storylens.yaml" ]]; then
  EXISTING_REPO="$(cd "$script_dir/../.." && pwd)"
fi
if [[ -z $TEMPLATE && -z $EXISTING_REPO ]]; then
  echo "Run bootstrap.sh from the StoryLens template folder (or pass --template), or from inside a team repo." >&2
  exit 1
fi

step "Checking Python"
if ! find_python; then
  echo "Python 3.10 or newer was not found. Install it (https://www.python.org/downloads/, or your package manager), then run this again." >&2
  exit 1
fi
echo "Found Python $PYTHON_VERSION (${PYTHON[*]})"

step "Choosing locations on this machine"
if [[ -n $EXISTING_REPO ]]; then
  REPO_PATH="$EXISTING_REPO"
  echo "Team repo: $REPO_PATH"
else
  while true; do
    REPO_PATH="$(abspath "$(ask "Where should the new team repo be created? (folder path)" "${REPO_PATH:-$PWD/team-storylens}")")"
    if [[ -d $REPO_PATH && -n "$(ls -A "$REPO_PATH" 2>/dev/null)" ]]; then
      warn "$REPO_PATH already exists and is not empty. Choose a new or empty folder."
      [[ $NON_INTERACTIVE -eq 1 ]] && exit 1
      REPO_PATH=""; continue
    fi
    location_ok "$REPO_PATH" "The team repo" && break
    REPO_PATH=""
  done
fi

while true; do
  VENV_PATH="$(abspath "$(ask "Where should the Python virtual environment live? (folder path)" "${VENV_PATH:-$HOME/.venvs/$(basename "$REPO_PATH")}")")"
  location_ok "$VENV_PATH" "The virtual environment" && break
  VENV_PATH=""
done

step "Preparing the virtual environment in $VENV_PATH"
if ! VPY="$(venv_python "$VENV_PATH")"; then
  python_cmd -m venv "$VENV_PATH"
  VPY="$(venv_python "$VENV_PATH")"
fi
"$VPY" -m pip install --quiet --upgrade pip
"$VPY" -m pip install --quiet "copier>=9.4"

if [[ -z $EXISTING_REPO ]]; then
  step "Creating the team repo (answer the team questions)"
  "$VPY" -m copier copy ${COPIER_ARGS[@]+"${COPIER_ARGS[@]}"} "$TEMPLATE" "$REPO_PATH"
fi

step "Installing the StoryLens command-line tool"
tool_path="$REPO_PATH/tools/storylens"
# Decks and workbooks need python-pptx and openpyxl, unless the team switched both off at setup.
office="$("$VPY" -c 'import sys, yaml; a = yaml.safe_load(open(sys.argv[1])) or {}; print(int(bool(a.get("output_powerpoint", True) or a.get("output_excel", True))))' "$REPO_PATH/.copier-answers.yml" 2>/dev/null || echo 1)"
[[ $office != 0 ]] && tool_path="$tool_path[office]"
"$VPY" -m pip install --quiet -e "$tool_path"
# Database drivers for the team's platforms; a driver that fails to install is reported, not fatal.
drivers="$("$VPY" -c 'import sys, yaml; a = yaml.safe_load(open(sys.argv[1])) or {}; p = a.get("db_platforms") or ""; p = p if isinstance(p, list) else str(p).split(","); known = ("sqlserver", "snowflake", "databricks", "postgres", "redshift", "bigquery", "oracle"); print(",".join(s.strip().lower() for s in p if s.strip().lower() in known))' "$REPO_PATH/.copier-answers.yml" 2>/dev/null || true)"
if [[ -n $drivers ]]; then
  "$VPY" -m pip install --quiet -e "$REPO_PATH/tools/storylens[$drivers]" || warn "Some database drivers didn't install ($drivers). storylens doctor shows what's missing."
fi

cd "$REPO_PATH"
"$VPY" -m storylens register-machine --venv "$VENV_PATH"
"$VPY" -m storylens scaffold
if [[ -z $EXISTING_REPO && -d brand ]]; then
  step "Deliverable templates (PowerPoint and Excel)"
  echo "Agents build decks and workbooks from the templates in the brand folder. It starts with neutral"
  echo "StoryLens templates (no company name or logo). You can use your company's own templates instead."
  select_template deck PowerPoint ".potx or .pptx" "$DECK_TEMPLATE"
  select_template workbook Excel ".xlsx or .xltx" "$WORKBOOK_TEMPLATE"
fi
"$VPY" -m storylens build

if [[ -z $EXISTING_REPO ]] && command -v git >/dev/null 2>&1 && [[ ! -e .git ]]; then
  step "Version control (Git)"
  echo "Git keeps the history of this team folder. It is needed to share the folder with teammates"
  echo "(through GitHub, Azure DevOps or GitLab) and to receive StoryLens updates. Everything stays on"
  echo "this computer until you choose to upload it."
  use_git=1
  [[ $NO_GIT -eq 1 ]] && use_git=0
  if [[ $use_git -eq 1 && $INITIAL_COMMIT -eq 0 ]]; then
    yes_no "Track this team folder with Git and save a first version now?" y || use_git=0
  fi
  if [[ $use_git -eq 1 ]]; then
    branch="$("$VPY" -c "import yaml; print(yaml.safe_load(open('.copier-answers.yml')).get('default_branch') or 'main')" 2>/dev/null || true)"
    branch="${branch:-main}"
    git init --quiet --initial-branch="$branch"
    git add -A
    if git commit --quiet -m "chore: create team repo from StoryLens template"; then
      echo "Git is set up and the first version is saved (branch: $branch)."
    else
      warn "Git is set up, but the first version could not be saved (is your Git name/email set?)."
      warn "Run later in the team folder: git add -A, then git commit -m \"first version\""
    fi
  else
    echo "Skipped. To set it up later, run in the team folder: git init, git add -A, git commit -m \"first version\""
  fi
fi

step "Checking this machine"
"$VPY" -m storylens doctor || true

activate="$VENV_PATH/bin/activate"; [[ -f $activate ]] || activate="$VENV_PATH/Scripts/activate"
printf '\nDone. Next steps:\n'
printf '  1. Activate the environment:   source "%s"\n' "$activate"
printf '  2. Open the repo:              code "%s"\n' "$REPO_PATH"
printf '  3. Describe your team in knowledge/team.md and add connections to storylens.yaml.\n'
