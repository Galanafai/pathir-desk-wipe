# Milestones

Work top to bottom. Each milestone has a goal, tasks, an acceptance check, and an expected time. Update the
status and the results log as you go. Times assume Claude Code does the typing and the owner reviews.

Status legend: DONE, NEXT, TODO, OPTIONAL.

---

## M0. Stack, env, scripted baseline. **DONE (2026-12-11)**

Delivered: pinned stack, `DeskWipe` env, `ScriptedWiper`, demo recorder, eval script, tests. Verified end to
end (VERIFIED_STACK section 6). Baseline: 95.6% dirt, 91.8% coverage, 95.6% force in range, ~40 s.

---

## M1. Close the coverage gap to 95%. **NEXT** (1 to 2 h)

Coverage is 91.8%. Missing area: a thin strip on the far +y side and the front edge near the robot base.

Tasks, in order of expected payoff. Stop as soon as acceptance passes.
1. Run `scripts/eval_policy.py --policy scripted --seeds 0-9 --video 2` and look at the videos and the
   coverage grid (add a small helper that prints or saves `env.grid_hit.reshape(60, 120)` as an image).
   Confirm where the misses are.
2. Asymmetric sweep bounds: the Panda reaches further to -y than +y. Measure the reachable y-limit per row
   with `control.goto` and clip each row to it, instead of using a symmetric rectangle.
3. Front edge: the arm folds badly when the eef is close to its own base. Try sweeping the front row at a
   slightly higher eef height with a small pad pitch (tilt within the 15 deg flat limit), or move the front
   row's y-range away from y = 0 and cover the centre front with the perimeter pass from a different approach
   direction.
4. Rotate the pad 90 deg at the +y end (yaw change while in contact) so the 20 cm side reaches further.
5. If still short: try base_x = -0.43 and -0.45 on 10 seeds (keep the decision table in DESIGN D5 current).

Also reduce peak force (47 to 99 N): the spikes happen at touchdown and row turns. Slow the touchdown
(lower max_step on the press-down reach) and ease into each row turn.

**Acceptance:** `make baseline SEEDS=0-19` gives mean coverage >= 0.95, mean dirt_removed >= 0.95, mean
force_in_range >= 0.95, peak force < 40 N on most seeds, time_s < 60 on every seed. `make test` passes.

---

## M2. Record demos. TODO (30 min of work, 1 to 6 h of compute)

Tasks:
1. Smoke: `make demos EPISODES=4`. Open `data/deskwipe/videos/.../file-000.mp4` and confirm the images are
   upright and show the cloth and dirt.
2. Full: 150 episodes. On RunPod use parallel shards and merge (VERIFIED_STACK section 5). Test the merge on
   two tiny shards first.
3. Check `data/deskwipe/record_log.jsonl`: kept fraction, mean dirt_removed of kept episodes.

**Acceptance:** >= 120 kept episodes; kept episodes average >= 0.93 dirt_removed; dataset loads with
`LeRobotDataset("local/deskwipe", root="data/deskwipe")` and `len(ds)` equals the sum of episode lengths.

---

## M3. Train ACT. TODO (15 min of work, ~1 to 2 h of GPU)

Tasks:
1. `make train-act` on RunPod. Starting point: chunk_size 50 (2.5 s), n_action_steps 25, batch 32, 40k steps.
   These are starting values, not tuned results.
2. Watch the L1 loss in the log. It should fall well below 0.1 (normalized) before 20k steps.
3. Quick closed-loop check at 20k steps: `make eval-act SEEDS=0-4` with the 20k checkpoint path.

**Acceptance:** final checkpoint exists under `outputs/train/act_deskwipe/checkpoints/last/`;
`make eval-act SEEDS=0-9` runs without error and the policy grasps the cloth in most episodes.
If it never grasps: check the processor files loaded (VERIFIED_STACK 3.10), then try `n_action_steps=10`.

---

## M4. Train Diffusion Policy. TODO (15 min of work, ~2 to 4 h of GPU)

Same dataset, `make train-dp`. Defaults: n_obs_steps 2, horizon 64, n_action_steps 32. 96x96 images are
cropped to 84x84 by default; leave it.

**Acceptance:** as M3 with `eval-dp`.

---

## M5. Evaluate and compare. TODO (1 h)

Follow `docs/EVAL.md` exactly.
1. Nominal: `make baseline eval-act eval-dp` on seeds 0 to 49, then `make compare`.
2. Robustness: the three variants in EVAL.md, each on seeds 0 to 19, all three policies.
3. Save 2 videos per policy (best and worst seed by dirt_removed).

**Acceptance:** `results/comparison.md` has the nominal table plus one table per robustness variant, every
number traceable to a `results/*/summary.json`.

---

## M6. Video and half-page write-up. TODO (1 h)

1. Video, 60 to 90 s: scripted run, ACT run, Diffusion run, side by side or sequential, with a caption of
   dirt/coverage/force/time per clip (ffmpeg drawtext or a matplotlib overlay).
2. Write-up from `docs/WRITEUP_TEMPLATE.md`. Plain language, numbers from results, no hype.

**Acceptance:** `results/final_video.mp4` and `docs/WRITEUP.md` exist; every number in the write-up appears
in `results/comparison.md`.

---

## Optional extensions (only if time is left; ranked)

- **O1. Dirt-aware expert.** Skip rows with no dirt left (use `env.dirt_alive`), re-record, retrain. This is the
  one change that gives the learned policy a reason to beat a fixed sweep on time.
- **S1. Lamp and phone (brief stretch).** Add two rigid objects on the desk. Script: pick each, park it on a
  free spot (or hold it), wipe its footprint, replace it at the recorded pose. Metric: position error after
  replace (< 1 cm) and "knocked over" = any object tilts > 30 deg.
- **S3. Smear model.** Cloth carries a dirt load; each wiped disc adds load; above a threshold, wiping
  redeposits dirt at a low rate. Makes "removed, not smeared" measurable and motivates S2.
- **S2. Turn to clean face.** When load passes a threshold, lift, release, regrasp the flipped pad (or switch a
  "face" counter if the flip itself is too fiddly), reset load.
- **Friction-grasp variant.** Rerun the nominal comparison with `weld_grasp=False` for the write-up.

---

## Results log

| Date | Commit | Milestone | Policy | Seeds | Dirt | Coverage | Force in range | Peak F | Time | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-11 | initial | M0 | scripted | 1-8 | 95.6% | 91.8% | 95.6% | 47-99 N | ~40 s | base -0.44, 20x20 pad, weld |
