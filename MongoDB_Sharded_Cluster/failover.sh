#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

for shard in A B C; do
  case "$shard" in
    A) prefix=a; base=60000 ;;
    B) prefix=b; base=50000 ;;
    C) prefix=c; base=40000 ;;
  esac
  old_primary=$(docker compose exec -T "${prefix}0" mongosh --quiet --port "$base" \
    --eval 'print(db.hello().primary)' | tr -d '\r')
  old_service="${old_primary%%:*}"
  if [[ "$old_service" == "${prefix}0" ]]; then
    survivor="${prefix}1"; survivor_port=$((base + 1))
  else
    survivor="${prefix}0"; survivor_port="$base"
  fi

  echo "Сегмент $shard: остановлен primary $old_primary"
  docker compose stop "$old_service" >/dev/null
  new_primary=""
  for _ in {1..60}; do
    new_primary=$(docker compose exec -T "$survivor" mongosh --quiet --port "$survivor_port" \
      --eval 'print(db.hello().primary || "")' 2>/dev/null | tr -d '\r' || true)
    if [[ "$new_primary" == "${prefix}"*:* && "$new_primary" != "$old_primary" ]]; then break; fi
    sleep 2
  done
  if [[ -z "$new_primary" || "$new_primary" == "$old_primary" ]]; then
    echo "Выборы primary в $shard не завершились" >&2; exit 1
  fi
  echo "Сегмент $shard: новый primary $new_primary"
  docker compose exec -T "$survivor" mongosh --quiet --port "$survivor_port" --eval \
    'const s=rs.status(); printjson({term:s.term,votes:rs.conf().members.map(m=>({host:m.host,votes:m.votes})),members:s.members.map(m=>({host:m.name,state:m.stateStr,health:m.health}))})'

  write_ok=0
  for _ in {1..30}; do
    if result=$(docker compose exec -T mongos mongosh --quiet --port 20000 --eval \
      "db.getSiblingDB('school').records.insertOne({_id:'after-$shard',segment:'$shard',text:'После выбора primary'}, {writeConcern:{w:'majority'}})" 2>&1); then
      echo "Запись через mongos после отказа $shard: $result"; write_ok=1; break
    fi
    sleep 2
  done
  if [[ "$write_ok" != 1 ]]; then echo "Запись после отказа $shard не выполнена" >&2; exit 1; fi
  docker compose exec -T mongos mongosh --quiet --port 20000 --eval \
    "printjson(db.getSiblingDB('school').records.findOne({_id:'after-$shard'}))"
  docker compose start "$old_service" >/dev/null
done
