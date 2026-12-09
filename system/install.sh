#!/usr/bin/env bash
# Render the arcgis-hub user systemd units into ~/.config/systemd/user and enable the timers.
# Adapted from accu-tracker/system/install.sh.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SYSTEMCTL="${SYSTEMCTL:-systemctl}"
ENV_PREFIX="$HOME/micromamba/envs/arcgis-hub"
DATA_ROOT="/mnt/data/arcgis-hub"
REPO_DIR="$HOME/projects/arcgis-hub"
DRY_RUN=0
TARGET_DIR="$HOME/.config/systemd/user"
LOG_DIR="$HOME/logs/arcgis-hub"
PATH_PATTERN='^/[A-Za-z0-9._/+-]+$'
FEEDS=(accu bushfire)
FEED_TEMPLATE=arcgis-hub-feed.service.in
STATIC_UNITS=(arcgis-hub-alert@.service arcgis-hub-accu.timer arcgis-hub-bushfire.timer)
TIMERS=(arcgis-hub-accu.timer arcgis-hub-bushfire.timer)

usage() {
    cat <<'USAGE'
Usage: system/install.sh [--dry-run] [--env-prefix DIR] [--data-root DIR] [--repo-dir DIR] [-h|--help]

Writes the arcgis-hub units to ~/.config/systemd/user, then runs systemctl --user
daemon-reload and enable --now for both timers.

  --dry-run          print the actions without writing or running anything
  --env-prefix DIR   conda/micromamba env prefix (default: $HOME/micromamba/envs/arcgis-hub)
  --data-root DIR    data root (default: /mnt/data/arcgis-hub)
  --repo-dir DIR     repo checkout holding .env.tpl (default: $HOME/projects/arcgis-hub)
USAGE
}

fail_usage() {
    echo "install.sh: $1" >&2
    usage >&2
    exit 2
}

while [ $# -gt 0 ]; do
    case "$1" in
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        --env-prefix | --data-root | --repo-dir)
            [ $# -ge 2 ] || fail_usage "$1 needs a value"
            case "$1" in
                --env-prefix) ENV_PREFIX="$2" ;;
                --data-root) DATA_ROOT="$2" ;;
                --repo-dir) REPO_DIR="$2" ;;
            esac
            shift 2
            ;;
        -h | --help)
            usage
            exit 0
            ;;
        *)
            fail_usage "unknown option: $1"
            ;;
    esac
done

for pair in "env prefix:$ENV_PREFIX" "data root:$DATA_ROOT" "repo dir:$REPO_DIR"; do
    if ! [[ ${pair#*:} =~ $PATH_PATTERN ]]; then
        echo "install.sh: ${pair%%:*} must be an absolute path of [A-Za-z0-9._/+-]: ${pair#*:}" >&2
        exit 2
    fi
done

# render TEMPLATE [FEED]: print the template with every placeholder replaced.
render() {
    local content
    [ -f "$1" ] || { echo "install.sh: missing template $1" >&2; exit 1; }
    content="$(cat "$1")"
    content=${content//@ENV_PREFIX@/$ENV_PREFIX}
    content=${content//@DATA_ROOT@/$DATA_ROOT}
    content=${content//@REPO_DIR@/$REPO_DIR}
    content=${content//@FEED@/${2:-}}
    if [[ $content =~ @[A-Z_]+@ ]]; then
        echo "install.sh: unresolved placeholder ${BASH_REMATCH[0]} in $1" >&2
        exit 1
    fi
    printf '%s\n' "$content"
}

# Render everything before writing anything, so a bad template leaves the old units in place.
UNITS=()
RENDERED=()
for feed in "${FEEDS[@]}"; do
    UNITS+=("arcgis-hub-$feed.service")
    RENDERED+=("$(render "$SCRIPT_DIR/$FEED_TEMPLATE" "$feed")")
done
for unit in "${STATIC_UNITS[@]}"; do
    UNITS+=("$unit")
    RENDERED+=("$(render "$SCRIPT_DIR/$unit")")
done

if [ "$DRY_RUN" -eq 1 ]; then
    echo "would mkdir -p $TARGET_DIR $LOG_DIR"
    for unit in "${UNITS[@]}"; do
        echo "would write $TARGET_DIR/$unit (env prefix $ENV_PREFIX, data root $DATA_ROOT, repo $REPO_DIR)"
    done
    echo "would run $SYSTEMCTL --user daemon-reload"
    echo "would run $SYSTEMCTL --user enable --now ${TIMERS[*]}"
    exit 0
fi

mkdir -p "$TARGET_DIR" "$LOG_DIR"
i=0
for unit in "${UNITS[@]}"; do
    printf '%s\n' "${RENDERED[$i]}" >"$TARGET_DIR/$unit"
    chmod 0644 "$TARGET_DIR/$unit"
    echo "wrote $TARGET_DIR/$unit"
    i=$((i + 1))
done

if [ ! -x "$ENV_PREFIX/bin/hub" ]; then
    echo "warning: $ENV_PREFIX/bin/hub is not executable; install the package before the first run" >&2
fi

"$SYSTEMCTL" --user daemon-reload
"$SYSTEMCTL" --user enable --now "${TIMERS[@]}"
