#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

wait_ready() {
  local service="$1" port="$2"
  for _ in {1..60}; do
    if docker compose exec -T "$service" mongosh --quiet --host 127.0.0.1 --port "$port" \
      --eval 'db.adminCommand({ping:1}).ok' 2>/dev/null | grep -qx 1; then return; fi
    sleep 2
  done
  echo "Не запустился $service:$port" >&2
  exit 1
}

wait_primary() {
  local service="$1" port="$2" primary
  for _ in {1..60}; do
    primary=$(docker compose exec -T "$service" mongosh --quiet --host 127.0.0.1 --port "$port" \
      --eval 'print(db.hello().primary || "")' 2>/dev/null || true)
    if [[ "$primary" == *:* ]]; then echo "$primary"; return; fi
    sleep 2
  done
  echo "Нет primary в наборе $service" >&2
  exit 1
}

docker compose up -d conf0 conf1 conf2 a0 a1 a2 a3 b0 b1 b2 b3 c0 c1 c2 c3
for spec in conf0:30000 conf1:30001 conf2:30002 \
            a0:60000 a1:60001 a2:60002 a3:60003 \
            b0:50000 b1:50001 b2:50002 b3:50003 \
            c0:40000 c1:40001 c2:40002 c3:40003; do
  wait_ready "${spec%:*}" "${spec#*:}"
done

docker compose exec -T conf0 mongosh --quiet --port 30000 --eval \
  'rs.initiate({_id:"cfg",configsvr:true,members:[{_id:0,host:"conf0:30000"},{_id:1,host:"conf1:30001"},{_id:2,host:"conf2:30002"}]})'
docker compose exec -T a0 mongosh --quiet --port 60000 --eval \
  'rs.initiate({_id:"rsA",members:[{_id:0,host:"a0:60000"},{_id:1,host:"a1:60001"},{_id:2,host:"a2:60002"},{_id:3,host:"a3:60003"}]})'
docker compose exec -T b0 mongosh --quiet --port 50000 --eval \
  'rs.initiate({_id:"rsB",members:[{_id:0,host:"b0:50000"},{_id:1,host:"b1:50001"},{_id:2,host:"b2:50002"},{_id:3,host:"b3:50003"}]})'
docker compose exec -T c0 mongosh --quiet --port 40000 --eval \
  'rs.initiate({_id:"rsC",members:[{_id:0,host:"c0:40000"},{_id:1,host:"c1:40001"},{_id:2,host:"c2:40002"},{_id:3,host:"c3:40003"}]})'

echo "cfg primary: $(wait_primary conf0 30000)"
echo "A primary: $(wait_primary a0 60000)"
echo "B primary: $(wait_primary b0 50000)"
echo "C primary: $(wait_primary c0 40000)"

docker compose up -d mongos
wait_ready mongos 20000
docker compose exec -T mongos mongosh --quiet --port 20000 --eval \
  'sh.addShard("rsA/a0:60000,a1:60001,a2:60002,a3:60003"); sh.addShard("rsB/b0:50000,b1:50001,b2:50002,b3:50003"); sh.addShard("rsC/c0:40000,c1:40001,c2:40002,c3:40003")'
docker compose exec -T mongos mongosh --quiet --port 20000 --eval \
  'printjson(db.adminCommand({listShards:1}).shards.map(s=>({id:s._id,hosts:s.host})))'
