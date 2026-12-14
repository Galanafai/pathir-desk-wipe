#!/usr/bin/env bash
# End-to-end run for the GPU box (docs/RUNPOD.md): preflight -> tests -> demos (parallel shards) -> merge
# -> train ACT -> room evals (parallel) -> comparison tables -> commit small results to git.
#
# Each stage is skipped if its output already exists, so the script can be re-run after a failure.
# Knobs (env vars): EPISODES, SHARDS, STEPS, ROOM_SEEDS, DEVICE, BACKBONE, PUSH, and smoke-test-only
# MAX_STEPS / SKIP_GPU_CHECK. Smoke test on CPU (verified 2026-12-13):
#   SKIP_GPU_CHECK=1 DEVICE=cpu BACKBONE=null EPISODES=2 SHARDS=2 STEPS=5 ROOM_SEEDS=0 MAX_STEPS=40 PUSH=0 \
#     bash scripts/runpod_pipeline.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export MUJOCO_GL=egl

EPISODES=${EPISODES:-150}
CORES=$(nproc)
RAM_GB=$(awk '/MemAvailable/ {print int($2/1048576)}' /proc/meminfo)
# Parallel jobs are capped by cores and by RAM: measured peak ~1 GB per scripted sim process and ~2 GB per ACT
# eval process (2026-12-13). 15 at once on a 7 GB box got OOM-killed. Budget 2.5 GB per job.
MAX_JOBS=${MAX_JOBS:-$(( RAM_GB * 10 / 25 < CORES ? RAM_GB * 10 / 25 : CORES ))}
[ "$MAX_JOBS" -lt 1 ] && MAX_JOBS=1
DEFAULT_SHARDS=$(( CORES - 1 < 16 ? CORES - 1 : 16 ))
[ "$DEFAULT_SHARDS" -gt "$MAX_JOBS" ] && DEFAULT_SHARDS=$MAX_JOBS
[ "$DEFAULT_SHARDS" -lt 1 ] && DEFAULT_SHARDS=1
SHARDS=${SHARDS:-$DEFAULT_SHARDS}
STEPS=${STEPS:-40000}
ROOM_SEEDS=${ROOM_SEEDS:-0-19}
DEVICE=${DEVICE:-cuda}
BACKBONE=${BACKBONE:-ResNet18_Weights.IMAGENET1K_V1}
PUSH=${PUSH:-1}
MAX_STEPS_ARG=${MAX_STEPS:+--max-steps $MAX_STEPS}
ROOMS="nominal random random+cloth_left random+desk_074 random+desk_086"
CKPT=outputs/train/act_deskwipe/checkpoints/last/pretrained_model
mkdir -p results/logs results/demos

log() { echo "[$(date +%H:%M:%S)] $*" | tee -a results/logs/pipeline.log; }

# Simple job pool: run "$@" in the background, keeping at most MAX_JOBS running. Failures are counted.
FAILED=0
throttle() { while [ "$(jobs -rp | wc -l)" -ge "$MAX_JOBS" ]; do wait -n || FAILED=$((FAILED + 1)); done; }
drain() { while [ "$(jobs -rp | wc -l)" -gt 0 ]; do wait -n || FAILED=$((FAILED + 1)); done; }

# ---------------------------------------------------------------- 0. preflight
log "preflight: $CORES cores, ${RAM_GB} GB RAM free, max_jobs=$MAX_JOBS, shards=$SHARDS, episodes=$EPISODES, steps=$STEPS, device=$DEVICE"
if [ "${SKIP_GPU_CHECK:-0}" != "1" ]; then
  nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader | tee -a results/logs/pipeline.log
  python - <<'EOF' 2>&1 | tee -a results/logs/pipeline.log
import sys, torch
ok = torch.cuda.is_available()
print(f"torch {torch.__version__}, built for CUDA {torch.version.cuda}, cuda available: {ok}")
if not ok:
    print("STOP: torch cannot see the GPU. The default wheel is a CUDA 13.x build and needs NVIDIA driver >= 580.\n"
          "Fix: start a pod on a host with CUDA 13.x (pod picker CUDA filter), or reinstall torch/torchvision for\n"
          "the host's CUDA version from download.pytorch.org (unverified). See docs/RUNPOD.md.")
    sys.exit(1)
EOF
fi

# ---------------------------------------------------------------- 1. tests
log "tests"
python -m pytest -q -p no:cacheprovider 2>&1 | tail -3 | tee -a results/logs/pipeline.log

# ---------------------------------------------------------------- 2. demos (parallel shards)
if [ ! -f data/deskwipe/meta/info.json ]; then
  EP=$(( (EPISODES + SHARDS - 1) / SHARDS ))
  log "recording $SHARDS shards x $EP episodes"
  mkdir -p data
  for i in $(seq 0 $((SHARDS - 1))); do
    throttle
    python scripts/record_demos.py --n-episodes "$EP" --seed0 $((1000 + i * 1000)) $MAX_STEPS_ARG \
      ${MAX_STEPS:+--min-dirt 0} --out "data/shard$i" --repo-id "local/deskwipe_shard$i" > "data/shard$i.log" 2>&1 &
  done
  drain
  [ "$FAILED" -gt 0 ] && { log "STOP: $FAILED recording shard(s) failed; see data/shard*.log"; exit 1; }
  grep -h "^kept" data/shard*.log | tee -a results/logs/pipeline.log
  cat data/shard*/record_log.jsonl > results/demos/record_log.jsonl
  log "merging shards"
  IDS=$(python -c "print(','.join(f'\"local/deskwipe_shard{i}\"' for i in range($SHARDS)))")
  ROOTS=$(python -c "print(','.join(f'\"data/shard{i}\"' for i in range($SHARDS)))")
  lerobot-edit-dataset --operation.type=merge --operation.repo_ids="[$IDS]" --operation.roots="[$ROOTS]" \
    --new_repo_id=local/deskwipe --new_root=data/deskwipe 2>&1 | grep -E "Episodes|Error" | tee -a results/logs/pipeline.log
else
  log "demos exist, skipping"
fi

# ---------------------------------------------------------------- 3. train ACT
if [ ! -d "$CKPT" ]; then
  log "training ACT ($STEPS steps)"
  lerobot-train --dataset.repo_id=local/deskwipe --dataset.root=data/deskwipe \
    --policy.type=act --policy.device="$DEVICE" --policy.push_to_hub=false \
    --policy.pretrained_backbone_weights="$BACKBONE" --policy.chunk_size=50 --policy.n_action_steps=25 \
    --batch_size=32 --steps="$STEPS" --save_freq=$(( STEPS / 4 > 1 ? STEPS / 4 : 1 )) --log_freq=200 \
    --num_workers=4 --output_dir=outputs/train/act_deskwipe --job_name=act_deskwipe 2>&1 \
    | tr '\r' '\n' | grep -vE "it/s\]|step/s\]|s/step\]|^\s*$" > results/logs/train_act.log
  # (lerobot prints each loss line on the same terminal line as the tqdm bar, separated by \r; splitting on \r
  #  first keeps the loss lines. The 2026-12-14 run lost its loss curve to the old filter.)
  grep -E "step:|End of training" results/logs/train_act.log | tail -3 | tee -a results/logs/pipeline.log
else
  log "checkpoint exists, skipping training"
fi

# ---------------------------------------------------------------- 4. room evals (parallel)
log "room evals: $ROOMS, seeds $ROOM_SEEDS"
for R in $ROOMS; do
  D=results/rooms/$(echo "$R" | tr '+' '_')
  mkdir -p "$D"
  for P in privileged nominal; do
    [ -f "$D/$P/summary.json" ] && continue
    throttle
    python scripts/eval_policy.py --policy scripted --wipe-params "{\"perception\": \"$P\"}" --rooms "$R" \
      --seeds "$ROOM_SEEDS" --video 1 $MAX_STEPS_ARG --out "$D/$P" > "$D/$P.log" 2>&1 &
  done
  if [ ! -f "$D/act/summary.json" ]; then
    throttle
    python scripts/eval_policy.py --policy "$CKPT" --rooms "$R" --seeds "$ROOM_SEEDS" --video 2 \
      --device "$DEVICE" $MAX_STEPS_ARG --out "$D/act" > "$D/act.log" 2>&1 &
  fi
done
drain
[ "$FAILED" -gt 0 ] && log "WARNING: $FAILED eval job(s) failed; re-run this script to retry only the missing ones. Logs: results/rooms/*/*.log"

# ---------------------------------------------------------------- 5. tables
log "comparison tables"
for D in results/rooms/*/; do
  echo "### $(basename "$D")"
  python scripts/compare.py $(for P in privileged nominal act; do [ -f "$D/$P/summary.json" ] && echo "$D/$P"; done)
  echo
done > results/comparison_rooms.md
cat results/comparison_rooms.md | tee -a results/logs/pipeline.log

# ---------------------------------------------------------------- 6. commit results
if [ "$PUSH" = "1" ]; then
  log "committing results"
  git add results
  git -c user.name="${GIT_NAME:-Galanafai Windross}" -c user.email="${GIT_EMAIL:-noreply@users.noreply.github.com}" \
    commit -q -m "Results from RunPod run: demos, ACT ($STEPS steps), room evals ($ROOM_SEEDS)" || true
  git push origin HEAD
fi
log "done"
