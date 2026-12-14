#!/usr/bin/env bash
# Re-run only the episodes shown in the final video (seed 0, 3 rooms, 3 policies) with a high-resolution video
# camera. Writes results/video_hd/<room>/<policy>/seed0_hd.mp4 (+ that run's metrics); main results are untouched.
# The ACT runs need the trained checkpoint (on the GPU box). Scripted-only: POLICIES="privileged nominal".
set -euo pipefail
cd "$(dirname "$0")/.."
export MUJOCO_GL=egl
SIZE=${SIZE:-540}
DEVICE=${DEVICE:-cuda}
POLICIES=${POLICIES:-"privileged nominal act"}
CKPT=${CKPT:-outputs/train/act_deskwipe/checkpoints/last/pretrained_model}
OUT=${OUT:-results/video_hd}          # v2: OUT=results/v2/video_hd
TE_ARG=${TE:+--temporal-ensemble $TE}  # v2: TE=0.01
for R in random random+cloth_left random+desk_074; do
  D=$OUT/$(echo "$R" | tr '+' '_')
  for P in $POLICIES; do
    if [ "$P" = act ]; then
      python scripts/eval_policy.py --policy "$CKPT" --device "$DEVICE" --rooms "$R" --seeds 0 --video 1 $TE_ARG \
        --video-size "$SIZE" --out "$D/act" > /dev/null 2>&1 &
    else
      python scripts/eval_policy.py --policy scripted --wipe-params "{\"perception\": \"$P\"}" --rooms "$R" \
        --seeds 0 --video 1 --video-size "$SIZE" --out "$D/$P" > /dev/null 2>&1 &
    fi
  done
  wait
done
for f in "$OUT"/*/*/episodes.jsonl; do echo "$f: $(cut -c1-60 "$f")"; done
