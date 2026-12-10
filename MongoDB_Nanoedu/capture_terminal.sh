#!/usr/bin/env bash
set -euo pipefail

result_file="$1"
image_file="$2"
export DISPLAY=:99

Xvfb :99 -screen 0 1600x900x24 >/tmp/nanoedu_xvfb.log 2>&1 &
xvfb_pid=$!
trap 'kill "$xvfb_pid" "${term_pid:-}" 2>/dev/null || true' EXIT
sleep 1

xterm -T 'MongoDB nanoedu — результат запроса' \
  -geometry 145x42+15+15 -fa 'DejaVu Sans Mono' -fs 12 \
  -bg '#1e1e1e' -fg '#e8e8e8' -hold \
  -e bash -c '
    printf "mongosh> db.mytable.find({ \"fo.name\": \"Центральный\" },\n"
    printf "         { _id: 0, \"region.name\": 1, \"city.name\": 1 })\n"
    printf "         .sort({ \"region.name\": 1, \"city.name\": 1 })\n\n"
    sed -n "1,32p" "$1"
    printf "\n... полный список: MongoDB_Nanoedu/central_cities.txt\n"
    touch /tmp/nanoedu_terminal_ready
    sleep 30
  ' _ "$result_file" &
term_pid=$!

timeout 20 bash -c 'until test -f /tmp/nanoedu_terminal_ready; do sleep 0.2; done'
sleep 1
scrot "$image_file"
test -s "$image_file"
