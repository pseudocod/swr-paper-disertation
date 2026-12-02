#!/usr/bin/env bash
# Runs the full benchmark: each API x each endpoint x each concurrency level x REPS repetitions.
# Only one API runs at a time. The database is recreated fresh for each API.
#
# Usage (from the bench/ folder):
#   ./load/run.sh                         # full run (~45 min)
#   DURATION=5s REPS=1 CONC="16" ./load/run.sh   # quick smoke test
set -euo pipefail
cd "$(dirname "$0")/.."

APIS=${APIS:-"go-api fastapi-api spring-api"}
ENDPOINTS=${ENDPOINTS:-"json payload cpu db-read db-write"}
CONC=${CONC:-"16 64 256"}
REPS=${REPS:-3}
DURATION=${DURATION:-20s}
WARMUP=${WARMUP:-20s}
LOADGEN_CPUS=${LOADGEN_CPUS:-4}
OHA_IMAGE=${OHA_IMAGE:-ghcr.io/hatoo/oha:latest}
OUT=${OUT:-results/$(date +%Y%m%d-%H%M%S)}
mkdir -p "$OUT"

now() { python3 -c 'import time; print(time.time())'; }

path_of() {   # endpoint name -> "METHOD PATH"
  case $1 in
    json)     echo "GET /json" ;;
    payload)  echo "GET /payload" ;;
    cpu)      echo "GET /cpu" ;;
    db-read)  echo "GET /db/read" ;;
    db-write) echo "POST /db/write" ;;
  esac
}

host_port() {
  case $1 in go-api) echo 8081 ;; fastapi-api) echo 8082 ;; spring-api) echo 8083 ;; esac
}

oha() {   # oha <api> <method> <path> <concurrency> <duration> <outfile>
  docker run --rm --network bench_default --cpus "$LOADGEN_CPUS" "$OHA_IMAGE" \
    --no-tui --output-format json -z "$5" -c "$4" -m "$2" "http://$1:8080$3" > "$6"
}

echo "Building images..."
docker compose build --quiet
docker pull -q "$OHA_IMAGE" >/dev/null

# Host and setup info for the paper's methodology section.
{
  echo "date: $(date -u +%FT%TZ)"
  echo "host: $(sysctl -n machdep.cpu.brand_string 2>/dev/null || uname -m), $(sysctl -n hw.ncpu 2>/dev/null) cores"
  echo "docker: $(docker version --format '{{.Server.Version}}')"
  echo "duration: $DURATION  warmup: $WARMUP  reps: $REPS  concurrency: $CONC  loadgen_cpus: $LOADGEN_CPUS"
} > "$OUT/meta.txt"

echo "api,startup_s,idle_mem,image_size_mb" > "$OUT/startup.csv"

for api in $APIS; do
  echo "=== $api ==="
  docker compose down --remove-orphans >/dev/null 2>&1 || true
  docker compose up -d --wait postgres >/dev/null 2>&1

  # Startup time: from `up` until the first successful HTTP response.
  t0=$(now)
  docker compose up -d --no-deps "$api" >/dev/null 2>&1
  until curl -sf "http://localhost:$(host_port "$api")/json" >/dev/null; do sleep 0.05; done
  t1=$(now)
  startup=$(python3 -c "print(round($t1 - $t0, 2))")
  sleep 3
  idle_mem=$(docker stats --no-stream --format '{{.MemUsage}}' "bench-$api-1" | cut -d/ -f1 | tr -d ' ')
  size=$(docker image inspect "bench-$api" --format '{{.Size}}' | awk '{printf "%.0f", $1/1024/1024}')
  echo "$api,$startup,$idle_mem,$size" >> "$OUT/startup.csv"
  echo "  startup ${startup}s, idle memory $idle_mem, image ${size} MB"

  for ep in $ENDPOINTS; do
    read -r method path <<< "$(path_of "$ep")"
    echo "  $ep: warm-up $WARMUP"
    oha "$api" "$method" "$path" 64 "$WARMUP" /dev/null

    for c in $CONC; do
      for r in $(seq 1 "$REPS"); do
        base="$OUT/${api}__${ep}__c${c}__r${r}"
        # Sample the API container's CPU and memory while the test runs.
        ( while :; do
            docker stats --no-stream --format '{{.CPUPerc}},{{.MemUsage}}' "bench-$api-1" 2>/dev/null
          done > "$base.stats" ) &
        sampler=$!
        oha "$api" "$method" "$path" "$c" "$DURATION" "$base.json"
        kill "$sampler" 2>/dev/null; wait "$sampler" 2>/dev/null || true
        rps=$(python3 -c "import json; print(round(json.load(open('$base.json'))['summary']['requestsPerSec']))")
        echo "    c=$c rep=$r: $rps req/s"
      done
    done
  done
  docker compose stop "$api" >/dev/null 2>&1
done

docker compose down >/dev/null 2>&1
echo "Done. Results in $OUT"
