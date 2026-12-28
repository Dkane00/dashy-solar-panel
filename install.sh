#!/usr/bin/env bash
# Installs, updates or removes the solar data panel on a Dashy dashboard.
#   ./install.sh               install or update (shows a plan and asks first)
#   ./install.sh --uninstall   remove it again
#   ./install.sh --help        all options
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HELPER="$HERE/setup_helper.py"
CODE_FILES=(fetch_solar.py luf.py)          # run every hour on the server
WEB_FILES=(card.js card.css)                # drawn by the browser
DATA_FILES=(solar.json red.jpg gold.jpg visible.jpg)
CONTAINER="" CODE="$HOME/dashy-solar" YES=0 REMOVE=0

say()  { printf '%s\n' "$*"; }
warn() { printf 'NOTE: %s\n' "$*"; }
die()  { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }
ask()  { [ "$YES" = 1 ] && return 0; local a; read -r -p "$1 [y/N] " a || a=""; [[ $a =~ ^[Yy] ]]; }

usage() { cat <<'U'
Usage: ./install.sh [options]
  --container NAME   which Dashy container to use (needed only if you run more than one)
  --code-dir DIR     where the hourly script goes (default: ~/dashy-solar)
  --uninstall        remove the panel, its hourly job and its data
  --yes              do not ask any questions
  --help             show this text
U
}
while [ $# -gt 0 ]; do case $1 in
  --container) CONTAINER=${2:?--container needs a name}; shift 2;;
  --code-dir)  CODE=${2:?--code-dir needs a folder}; shift 2;;
  --uninstall) REMOVE=1; shift;;
  --yes)       YES=1; shift;;
  --help|-h)   usage; exit 0;;
  *) usage; die "I don't know the option $1";;
esac; done

# ---------- 1. What this computer needs ----------
[ "$(id -u)" != 0 ] || die "Run this as your normal user, not with sudo. It asks for your password only if a program is missing."
for f in "$HELPER" "${CODE_FILES[@]/#/$HERE/files/}" "${WEB_FILES[@]/#/$HERE/files/}"; do
  [ -f "$f" ] || die "$f is missing. Copy the whole solar-panel folder, not just install.sh."
done
missing=()
command -v python3 >/dev/null || missing+=(python3)
command -v crontab >/dev/null || missing+=(cron)
command -v flock   >/dev/null || missing+=(util-linux)
[ -d /etc/ssl/certs ]         || missing+=(ca-certificates)
if [ ${#missing[@]} -gt 0 ]; then
  command -v apt-get >/dev/null || die "Please install these first: ${missing[*]}"
  ask "These programs are missing: ${missing[*]}. Install them with apt?" || die "They are needed. Nothing was changed."
  sudo apt-get update && sudo apt-get install -y "${missing[@]}"
fi
python3 -c 'import sys; sys.exit(sys.version_info < (3, 7))' || die "Python 3.7 or newer is needed."
command -v docker >/dev/null || die "Docker was not found. This panel is an add-on for a Dashy that already runs in Docker."
docker ps >/dev/null 2>&1 || die "Your user can't use Docker. Try: sudo usermod -aG docker $USER   then log out and in."
pgrep -x 'cron|crond' >/dev/null || warn "the cron service doesn't seem to be running. The hourly update needs it."

# ---------- 2. Find Dashy ----------
if [ -z "$CONTAINER" ]; then
  mapfile -t found < <(docker ps --format '{{.Names}} {{.Image}}' | awk '$2 ~ /(^|\/)dashy(:|@|$)/ {print $1}')
  [ ${#found[@]} -gt 0 ] || die "No running Dashy container was found. Start Dashy, or name it with --container."
  [ ${#found[@]} -eq 1 ] || die "More than one Dashy is running: ${found[*]}. Pick one, for example: ./install.sh --container ${found[0]}"
  CONTAINER=${found[0]}
fi
[ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null)" = true ] || die "Container $CONTAINER is not running."
{ read -r CONF; read -r OUT; } < <(python3 "$HELPER" mounts "$CONTAINER")
[ "$CONF" != - ] || die "Dashy's settings file (conf.yml) is not a file on this computer, so it can't be edited safely."
[ -w "$CONF" ] || die "You can't write to $CONF. Check who owns it."
NEW_MOUNT=0
if [ "$OUT" = - ]; then OUT="$(dirname "$CONF")/solar"; NEW_MOUNT=1; fi

# ---------- 3. Find an earlier install ----------
if ! CRON=$(LC_ALL=C crontab -l 2>&1); then
  [[ $CRON == *"no crontab"* ]] || die "Could not read your scheduled jobs: $CRON"
  CRON=""
fi
solar_jobs=$(grep -v '^[[:space:]]*#' <<<"$CRON" | grep -F 'fetch_solar.py' || true)
job=$(awk -v out="$OUT" '{for (i = 1; i <= NF; i++) if ($i == out) {print; next}}' <<<"$solar_jobs")
others=$(awk -v out="$OUT" 'NF {for (i = 1; i <= NF; i++) if ($i == out) next; print}' <<<"$solar_jobs")
[ -z "$job" ] || CODE=$(grep -oE '/[^ ]*/fetch_solar\.py' <<<"$job" | head -1 | xargs dirname)
case $CODE in /*) ;; *) CODE="$PWD/$CODE";; esac
[[ "$CODE$OUT" =~ ^[A-Za-z0-9_./-]+$ ]] || die "Folder names with spaces or special characters don't work here: $CODE, $OUT"
LINE="7 * * * * flock -n /tmp/dashy-solar.lock python3 $CODE/fetch_solar.py $OUT 2>> $CODE/fetch.log"
has_card=0; if grep -q '/solar/card\.js' "$CONF"; then has_card=1; fi

# Settings can hold private keys, so backups are readable by you only. They never hold solar data.
BACKUP="$CODE/backups/$(date +%Y-%m-%d-%H%M%S)"
keep() { mkdir -p "$BACKUP"; chmod 700 "$CODE/backups"; if [ -e "$1" ]; then cp -p "$1" "$BACKUP/$2"; fi; }
set_cron() { keep /nothing none; printf '%s\n' "$CRON" > "$BACKUP/crontab.txt"; sed '/./,$!d' <<<"$1" | crontab -; }

# ---------- Remove ----------
if [ "$REMOVE" = 1 ]; then
  say "This removes the solar panel from \"$CONTAINER\":"
  say "  - the Solar card in $CONF"
  say "  - its hourly job, its scripts in $CODE and its data in $OUT"
  say "Copies of your settings stay in $CODE/backups."
  ask "Go ahead?" || { say "Nothing was changed."; exit 0; }
  if [ $has_card = 1 ]; then keep "$CONF" conf.yml; python3 "$HELPER" remove-card "$CONTAINER" "$CONF"; fi
  if [ -n "$job" ]; then set_cron "$(grep -vxF -- "$job" <<<"$CRON" || true)"; fi
  # Only files this script made, by name. ":?" stops everything if a folder name were ever blank.
  for f in "${CODE_FILES[@]}" fetch.log; do rm -f -- "${CODE:?}/${f:?}"; done
  for f in "${WEB_FILES[@]}" "${DATA_FILES[@]}"; do rm -f -- "${OUT:?}/${f:?}"; done
  for f in "${CODE:?}"/__pycache__/luf.*.pyc; do rm -f -- "${f:?}"; done
  if [ -d "$CODE/__pycache__" ]; then rmdir "$CODE/__pycache__" 2>/dev/null || true; fi
  say "Done. Refresh Dashy and the Solar card is gone."
  if docker inspect -f '{{range .Mounts}}{{println .Destination}}{{end}}' "$CONTAINER" | grep -qx /app/user-data/solar; then
    say "Dashy's compose file still has a line for $OUT. It does no harm, so I left it."
  fi
  exit 0
fi

# ---------- 4. Show the plan ----------
if [ $NEW_MOUNT = 1 ]; then
  label() { docker inspect -f "{{index .Config.Labels \"com.docker.compose.$1\"}}" "$CONTAINER"; }
  COMPOSE=$(label project.config_files); PROJECT=$(label project); SERVICE=$(label service); WORKDIR=$(label project.working_dir)
  [[ -n $COMPOSE && $COMPOSE != *,* && -w $COMPOSE ]] || die "Dashy needs one more folder, and I couldn't find a single compose file to add it to.
Start Dashy with this extra volume, then run install.sh again:  $OUT:/app/user-data/solar:ro"
fi
say "Solar panel for the Dashy container \"$CONTAINER\":"
say "  Hourly script   $CODE"
say "  Panel and data  $OUT"
if [ -n "$job" ]; then say "  Hourly job      already there"; else say "  Hourly job      new, 7 minutes past each hour, in your own crontab"; fi
if [ $has_card = 1 ]; then say "  Dashboard card  already there"; else say "  Dashboard card  new Solar card at the end of the page, in $CONF"; fi
if [ $NEW_MOUNT = 1 ]; then say "  Compose file    one new volume line in $COMPOSE. DASHY RESTARTS."; fi
if [ -n "$others" ]; then warn "a solar job for another folder already runs. The data site asks for one download an hour, so don't keep both."; fi
ask "Go ahead?" || { say "Nothing was changed."; exit 0; }

# ---------- 5. Install ----------
mkdir -p "$CODE" "$OUT"
[ -w "$OUT" ] || die "You can't write to $OUT. Check who owns it."
put() {  # put FILE FOLDER MODE: copies only what changed, and keeps the old one
  if cmp -s "$HERE/files/$1" "$2/$1"; then return 0; fi
  if [ -e "$2/$1" ]; then keep "$2/$1" "$1"; fi
  install -m "$3" "$HERE/files/$1" "$2/$1"; say "  installed $2/$1"
}
for f in "${CODE_FILES[@]}"; do put "$f" "$CODE" 755; done
for f in "${WEB_FILES[@]}"; do put "$f" "$OUT" 644; done

# The site with the numbers asks for at most one download an hour, so don't repeat a recent one.
if python3 - "$OUT/solar.json" 2>/dev/null <<'P'
import json, sys
from datetime import datetime, timedelta, timezone
got = json.load(open(sys.argv[1]))["got"]
old = datetime.now(timezone.utc) - timedelta(minutes=50)
sys.exit(not ("numbers" in got and datetime.fromisoformat(got["numbers"]) > old))
P
then say "  the solar data is less than an hour old, so no download this time"
else
  say "  downloading the first solar data..."
  flock -w 60 /tmp/dashy-solar.lock python3 "$CODE/fetch_solar.py" "$OUT" \
    || warn "part of the data did not arrive (see above). The hourly job will try again."
fi

if [ $NEW_MOUNT = 1 ]; then
  keep "$COMPOSE" compose.yml
  dc() { docker compose -p "$PROJECT" --project-directory "$WORKDIR" -f "$COMPOSE" "$@"; }
  python3 "$HELPER" add-mount "$COMPOSE" "$OUT"
  if ! dc config -q || ! dc up -d "$SERVICE"; then
    cat "$BACKUP/compose.yml" > "$COMPOSE"; dc up -d "$SERVICE" || true
    die "Dashy did not accept the new volume line, so I put the old compose file back."
  fi
  say "  added the volume line and restarted Dashy"
fi
if [ $has_card = 0 ]; then
  keep "$CONF" conf.yml; python3 "$HELPER" add-card "$CONTAINER" "$CONF"; say "  added the Solar card"
fi
if [ -z "$job" ]; then
  set_cron "$CRON"$'\n'"$LINE"; say "  added the hourly job"
fi

# ---------- 6. Check it ----------
probe='Promise.all(["card.js","card.css","solar.json"].map(f=>fetch("http://localhost:"+(process.env.PORT||8080)+"/solar/"+f).then(async r=>{const t=await r.text();if(!r.ok||t.startsWith("<!"))throw 1}))).then(()=>process.exit(0),()=>process.exit(1))'
ok=0
for _ in $(seq 30); do
  if docker exec "$CONTAINER" node -e "$probe" </dev/null 2>/dev/null; then ok=1; break; fi
  sleep 2
done
[ $ok = 1 ] || die "Everything is in place, but Dashy isn't serving the panel yet. Look at: docker logs $CONTAINER"
crontab -l | grep -qF "$CODE/fetch_solar.py" || die "The hourly job did not get saved."
say ""
say "Done. Refresh Dashy (Ctrl+Shift+R) to see the Solar card."
if [ -d "$BACKUP" ]; then say "Your files from before this are in $BACKUP"; fi
