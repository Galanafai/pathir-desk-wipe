#!/usr/bin/env bash
# ACT v2 on the GPU box (docs/RUNPOD.md section 6, DESIGN D13). Changes vs v1, each backed by a finding:
#   - progress inputs in the state (elapsed time, pressed fraction overall and in 8 regions): v1 lost its place
#   - demos with the cloth anywhere left to right ("wide" rooms): v1 never saw the cloth on the robot's left
#   - demos keep recording after the script finishes, holding still: v1 had no idea what to do after ~47 s
#   - 300 demos, 120k steps (v1: 148 demos, 40k steps, ~9 passes over the data)
#   - checkpoint picked on validation seeds 50-59 (random rooms), never on the 0-19 test seeds
#   - temporal ensembling at eval (coefficient 0.01, as in the ACT paper); one ablation without it
# Eval rooms and seeds are identical to v1, so the v1 and v2 numbers compare like for like.
# Outputs: data/deskwipe_v2, outputs/train/act_v2, results/v2/ (committed). Re-runnable: finished stages are skipped.
# Smoke test on CPU (2026-12-14): SKIP_GPU_CHECK=1 DEVICE=cpu BACKBONE=null EPISODES=2 SHARDS=2 STEPS=4 \
#   ROOM_SEEDS=0 VAL_SEEDS=50 MAX_STEPS=40 PUSH=0 bash scripts/runpod_v2.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export MUJOCO_GL=egl

EPISODES=${EPISODES:-300}
STEPS=${STEPS:-120000}
ROOM_SEEDS=${ROOM_SEEDS:-0-19}
VAL_SEEDS=${VAL_SEEDS:-50-59}
TE=${TE:-0.01}
DEVICE=${DEVICE:-cuda}
BACKBONE=${BACKBONE:-ResNet18_Weights.IMAGENET1K_V1}
PUSH=${PUSH:-1}
CORES=$(nproc)
RAM_GB=$(awk '/MemAvailable/ {print int($2/1048576)}' /proc/meminfo)
# nproc can be wrong in containers (VERIFIED_STACK 3.20): set SHARDS and MAX_JOBS explicitly on the pod.
MAX_JOBS=${MAX_JOBS:-$(( RAM_GB * 10 / 25 < CORES ? RAM_GB * 10 / 25 : CORES ))}
[ "$MAX_JOBS" -lt 1 ] && MAX_JOBS=1
SHARDS=${SHARDS:-$MAX_JOBS}
MAX_STEPS_ARG=${MAX_STEPS:+--max-steps $MAX_STEPS}
ROOMS="nominal random random+cloth_left random+desk_074 random+desk_086"
RES=results/v2
DATA=data/deskwipe_v2
RUN=outputs/train/act_v2
mkdir -p $RES/logs

log() { echo "[$(date +%H:%M:%S)] $*" | tee -a $RES/logs/pipeline.log; }
FAILED=0
throttle() { while [ "$(jobs -rp | wc -l)" -ge "$MAX_JOBS" ]; do wait -n || FAILED=$((FAILED + 1)); done; }
drain() { while [ "$(jobs -rp | wc -l)" -gt 0 ]; do wait -n || FAILED=$((FAILED + 1)); done; }

# ---------------------------------------------------------------- 0. preflight + tests
log "v2 preflight: ${RAM_GB} GB RAM, max_jobs=$MAX_JOBS, shards=$SHARDS, episodes=$EPISODES, steps=$STEPS, TE=$TE"
if [ "${SKIP_GPU_CHECK:-0}" != "1" ]; then
  python -c "import torch, sys; ok = torch.cuda.is_available(); print('cuda available:', ok); sys.exit(0 if ok else 1)" \
    || { log "STOP: torch cannot see the GPU (docs/RUNPOD.md troubleshooting)"; exit 1; }
fi
python -m pytest -q -p no:cacheprovider 2>&1 | tail -1 | tee -a $RES/logs/pipeline.log

# ---------------------------------------------------------------- 1. demos (wide rooms, hold after done)
if [ ! -f $DATA/meta/info.json ]; then
  EP=$(( (EPISODES + SHARDS - 1) / SHARDS ))
  log "recording $SHARDS shards x $EP episodes (wide rooms, hold after done)"
  mkdir -p data
  for i in $(seq 0 $((SHARDS - 1))); do
    throttle
    python scripts/record_demos.py --n-episodes "$EP" --seed0 $((100000 + i * 1000)) --rooms wide --hold-after-done \
      $MAX_STEPS_ARG ${MAX_STEPS:+--min-dirt 0} --out "data/v2_shard$i" --repo-id "local/deskwipe_v2_shard$i" \
      > "data/v2_shard$i.log" 2>&1 &
  done
  drain
  [ "$FAILED" -gt 0 ] && { log "STOP: $FAILED shard(s) failed; see data/v2_shard*.log"; exit 1; }
  grep -h "^kept" data/v2_shard*.log | tee -a $RES/logs/pipeline.log
  mkdir -p $RES/demos && cat data/v2_shard*/record_log.jsonl > $RES/demos/record_log.jsonl
  IDS=$(python -c "print(','.join(f'\"local/deskwipe_v2_shard{i}\"' for i in range($SHARDS)))")
  ROOTS=$(python -c "print(','.join(f'\"data/v2_shard{i}\"' for i in range($SHARDS)))")
  lerobot-edit-dataset --operation.type=merge --operation.repo_ids="[$IDS]" --operation.roots="[$ROOTS]" \
    --new_repo_id=local/deskwipe_v2 --new_root=$DATA 2>&1 | grep -E "Episodes|Error" | tee -a $RES/logs/pipeline.log
fi

# ---------------------------------------------------------------- 2. train
if [ ! -d $RUN/checkpoints/last ]; then
  log "training ACT v2 ($STEPS steps)"
  lerobot-train --dataset.repo_id=local/deskwipe_v2 --dataset.root=$DATA \
    --policy.type=act --policy.device="$DEVICE" --policy.push_to_hub=false \
    --policy.pretrained_backbone_weights="$BACKBONE" --policy.chunk_size=50 --policy.n_action_steps=25 \
    --batch_size=32 --steps="$STEPS" --save_freq=$(( STEPS / 6 > 1 ? STEPS / 6 : 1 )) --log_freq=500 \
    --num_workers=4 --output_dir=$RUN --job_name=act_v2 2>&1 \
    | tr '\r' '\n' | grep -vE "it/s\]|step/s\]|s/step\]|^\s*$" > $RES/logs/train_act_v2.log
  grep -E "End of training" $RES/logs/train_act_v2.log | tee -a $RES/logs/pipeline.log
fi

# ---------------------------------------------------------------- 3. pick checkpoint on validation seeds
if [ ! -f $RES/best_checkpoint.txt ]; then
  log "validation: every checkpoint on random rooms, seeds $VAL_SEEDS, TE=$TE"
  for C in $RUN/checkpoints/[0-9]*; do
    throttle
    python scripts/eval_policy.py --policy "$C/pretrained_model" --device "$DEVICE" --temporal-ensemble "$TE" \
      --rooms random --seeds "$VAL_SEEDS" --video 0 $MAX_STEPS_ARG --out "$RES/val/$(basename "$C")" \
      > "$RES/val_$(basename "$C").log" 2>&1 &
  done
  drain
  python - "$RES" "$RUN" <<'EOF' | tee -a $RES/logs/pipeline.log
import json, sys, pathlib
res, run = sys.argv[1], sys.argv[2]
scores = {p.parent.name: json.loads(p.read_text())["dirt_removed"] for p in pathlib.Path(res, "val").glob("*/summary.json")}
for k in sorted(scores): print(f"  val {k}: dirt removed {scores[k]:.3f}")
best = max(scores, key=scores.get)  # ties -> first max; fine
pathlib.Path(res, "best_checkpoint.txt").write_text(f"{run}/checkpoints/{best}/pretrained_model\n")
print("best checkpoint:", best)
EOF
fi
CKPT=$(cat $RES/best_checkpoint.txt)

# ---------------------------------------------------------------- 4. room evals (same rooms and seeds as v1)
log "room evals with $CKPT"
for R in $ROOMS; do
  D=$RES/rooms/$(echo "$R" | tr '+' '_')
  mkdir -p "$D"
  for P in privileged nominal; do  # scripted columns: copy v1's (identical rooms, seeds and script code)
    [ -d "results/rooms/$(basename "$D")/$P" ] && [ ! -d "$D/$P" ] && cp -r "results/rooms/$(basename "$D")/$P" "$D/$P"
  done
  if [ ! -f "$D/act/summary.json" ]; then
    throttle
    python scripts/eval_policy.py --policy "$CKPT" --device "$DEVICE" --temporal-ensemble "$TE" --rooms "$R" \
      --seeds "$ROOM_SEEDS" --video 2 $MAX_STEPS_ARG --out "$D/act" > "$D/act.log" 2>&1 &
  fi
done
D=$RES/rooms/random
if [ ! -f "$D/act_noTE/summary.json" ]; then  # ablation: same checkpoint, no temporal ensembling
  throttle
  python scripts/eval_policy.py --policy "$CKPT" --device "$DEVICE" --rooms random --seeds "$ROOM_SEEDS" --video 0 \
    $MAX_STEPS_ARG --out "$D/act_noTE" > "$D/act_noTE.log" 2>&1 &
fi
drain
[ "$FAILED" -gt 0 ] && log "WARNING: $FAILED job(s) failed; re-run to retry the missing ones"

# ---------------------------------------------------------------- 5. tables
for D in $RES/rooms/*/; do
  n=$(basename "$D")
  echo "### $n"
  args=()
  for P in privileged nominal; do [ -f "$D/$P/summary.json" ] && args+=("$D/$P"); done
  [ -f "results/rooms/$n/act/summary.json" ] && args+=("ACT v1=results/rooms/$n/act")
  [ -f "$D/act/summary.json" ] && args+=("ACT v2=$D/act")
  [ -f "$D/act_noTE/summary.json" ] && args+=("ACT v2 no ensembling=$D/act_noTE")
  python scripts/compare.py "${args[@]}"
  echo
done > $RES/comparison_rooms.md
cat $RES/comparison_rooms.md | tee -a $RES/logs/pipeline.log

# ---------------------------------------------------------------- 6. HD clips + video (scripted clips copied from v1)
if [ ! -f $RES/final_video.mp4 ]; then
  for R in random random_cloth_left random_desk_074; do
    for P in privileged nominal; do
      [ -d "results/video_hd/$R/$P" ] && mkdir -p "$RES/video_hd/$R" && cp -rn "results/video_hd/$R/$P" "$RES/video_hd/$R/"
    done
  done
  POLICIES="act" OUT=$RES/video_hd CKPT="$CKPT" TE="$TE" DEVICE="$DEVICE" SIZE=${HD_SIZE:-540} bash scripts/render_hd.sh \
    | tee -a $RES/logs/pipeline.log
  CLOTH_LEFT_TITLE="Cloth on the robot's left (in v2's demo range)" python scripts/make_video.py $RES $RES/final_video.mp4
fi

# ---------------------------------------------------------------- 7. commit
if [ "$PUSH" = "1" ]; then
  git add $RES results/video_hd 2>/dev/null || git add $RES
  git -c user.name="${GIT_NAME:-Galanafai Windross}" -c user.email="${GIT_EMAIL:-noreply@users.noreply.github.com}" \
    commit -q -m "ACT v2 results from RunPod: $EPISODES wide-room demos, $STEPS steps, TE=$TE, rooms $ROOM_SEEDS" || true
  git push origin HEAD
fi
log "done"
