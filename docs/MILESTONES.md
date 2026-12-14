# Milestones

Work top to bottom. Each milestone has a goal, tasks, an acceptance check, and an expected time. Update the
status and the results log as you go. Times assume Claude Code does the typing and the owner reviews.

Status legend: DONE, NEXT, TODO, OPTIONAL.

Re-planned 2026-12-13 after Johannis's answers (docs/BRIEF.md): robot may stand closer, cloth size fixed;
streaks are the failure to model; the learned policy is judged on rooms the script wasn't written for.

---

## M0. Stack, env, scripted baseline. **DONE (2026-12-11)**

Pinned stack, `DeskWipe` env, `ScriptedWiper`, demo recorder, eval script, tests, verified end to end
(VERIFIED_STACK section 6). Baseline: 95.6% dirt, 91.8% coverage, 95.6% force in range, ~40 s.

2026-12-13: cloth pose removed from `observation.state`; top-down camera fixed in the world (DESIGN D10).

---

## M1. Reach with the robot closer to the desk. **DONE, coverage met; peak force open (2026-12-13)**

Outcome (details and everything tried in DESIGN D5 and D12):
- Standing closer does not help this arm: joint-limit trap at -0.40, and lowering the robot is fragile.
  The base stays at -0.44.
- The real cause of the coverage gap: the eef lagged a median 16 cm behind the sweep target and cut corners.
  Fixed with corner gating, a 0.77 m reach limit (avoids the far-corner trap) and a 60 N force guard.
- Seeds 0 to 19: coverage 95.4% (met), dirt 97.3% (met on average, 16/20 seeds >= 95%), every run <= 48.8 s
  (met), force in range 92.7% (target 95%, not met), peak force median 85 N (target < 40 N, not met).

Open item **M1b (optional, only if M2 shows force transients cause streaks):** peak force at corners and row
turns. Ideas not yet tried: ease the target speed into and out of each corner instead of stop-and-go; lower OSC
stiffness (kp) in z only; ramp the force loop after each corner.

---

## M2. Streak model. **DONE (2026-12-13)**

Built DESIGN D11 as specified, plus `streak_frac` in metrics, the success rule and compare.py, and three tests
(light drag streaks and leaves dirt; good pass clears; saturated cloth streaks). Measured:
- Baseline seeds 0 to 19: 0.13% streaked. Cloth load 134 to 150 discs, under the 200 cap.
- Heavy dirt (300 discs): 41.7% streaked with 98.7% dirt removed. Video: `eval_policy.py --task-config
  '{"n_dirt": 300}' --video 1`.
- Light-contact streaks are rare: rigid-pad contact is close to on/off (D11). Softer contact would be the lever.

Also fixed: same seed now gives identical results (robosuite init noise used the global RNG; VERIFIED_STACK 18).
`eval_policy.py --wipe-params '{...}'` overrides the scripted policy's WipeParams.

Follow-on that now has a purpose: **S2 (turn to a clean face)** would fix the heavy-dirt case.

---

## M3. Generalization setup (DESIGN D10). **DONE (2026-12-13)**

- `WipeParams.perception = "privileged" | "nominal"` and `src/deskwipe/rooms.py` (random rooms + OOD variants),
  used by `record_demos.py --rooms random` (default) and `eval_policy.py --rooms ...`.
- Fairness checked: privileged script 93 to 97% dirt in every setting; nominal script 0 to 34% outside its room.
  Table in DESIGN D10.
- Fix needed on the way: the reach limit shrinks on lower desks (D12), or the privileged script trapped in some
  random rooms.
- Test: nominal script misses a cloth moved ~16 cm; privileged grasps it.

---

**M4 to M6 on the GPU box: `bash scripts/runpod_pipeline.sh` runs all three (docs/RUNPOD.md).** The sections below
say what each stage must achieve; the script implements them.

## M4. Record demos. **DONE (2026-12-14)**

Outcome: 160 attempts over random rooms (16 shards x 10), 148 kept, kept episodes average 97.7% dirt removed and
0.26% streaked. Dataset: 148 episodes, 138,258 frames (equals the sum of episode lengths). Images upright.
3.4 min on a 31-core RunPod pod.

1. Smoke: `make demos EPISODES=4`. Open a video under `data/deskwipe/videos/` and confirm upright images with
   cloth and dirt visible.
2. Full: 150 episodes over randomized rooms (M3). Use parallel shards on a multi-core machine
   (VERIFIED_STACK section 5); test the merge on two tiny shards first.
3. Check `record_log.jsonl`: kept fraction, mean dirt and streak of kept episodes.

**Acceptance:** >= 120 kept episodes; kept episodes average >= 0.93 dirt_removed; the dataset loads and
`len(ds)` equals the sum of episode lengths.

---

## M5. Train ACT. **DONE (2026-12-14)**

Outcome: 40k steps with the starting values below, 57 min on an RTX 3090. The 20k-step closed-loop check was not
run; the only closed-loop eval is the final one. In the nominal room it presses the cloth to the desk in 19 of 20
episodes (there is no grasp flag, so this is inferred from force) but reaches success in only 35%.

`make train-act`. Starting values (not tuned): chunk_size 50, n_action_steps 25, batch 32, 40k steps.
Quick closed-loop check at 20k steps on 5 seeds. If it never grasps: check processor files loaded
(VERIFIED_STACK 3.10) and the image flip, then try n_action_steps 10.

**Acceptance:** `checkpoints/last` exists; `make eval-act SEEDS=0-9` runs and grasps in most episodes.

Diffusion Policy is optional now (owner wants few hours). Same steps with `make train-dp` if there is time.

---

## M6. Evaluate and compare. **DONE (2026-12-14)**

Ran on the RunPod pod via `scripts/runpod_pipeline.sh` (6 min for all 300 eval episodes). Tables in
`results/comparison_rooms.md`. Key result (dirt removed, new rooms like the demos): perfect-knowledge script 95.6%,
one-room script 21.3%, ACT 59.6%. ACT fails on the cloth's unseen side (0.6%) and partly outside the demo desk
heights (25.2% at 0.74 m, 38.8% at 0.86 m).

Failure modes seen in the videos: on the unseen side it reaches toward the cloth but never grasps; in seen rooms it
often stops partway through the sweep and returns near the pickup spot (rows look alike, no sense of progress).
The loss curve was lost to a log filter bug (fixed in the pipeline afterwards).

---

## M7. Video and half-page write-up. **DONE (2026-12-14)**

- `results/final_video.mp4` (78 s): the three policies side by side on the same desk (seed 0) in three rooms, 3x
  speed, with dirt-removed scores. Rebuild with `python scripts/make_video.py results results/final_video.mp4`
  (the end card's numbers are typed in; update them if results change).
- `docs/WRITEUP.md`: the half page (what was hard, what next) plus a results summary. Every number checked
  against `results/comparison_rooms.md`.

---

## M8. ACT v2. **DONE** (2026-12-14, 91499fc)

`scripts/runpod_v2.sh` (docs/RUNPOD.md section 6, DESIGN D13). Smoke-tested end to end on CPU on 2026-12-14.

**Acceptance:** `results/v2/comparison_rooms.md` with ACT v1 and ACT v2 columns for all 5 room settings (same rooms
and seeds), the no-ensembling ablation on random rooms, the validation scores per checkpoint in
`results/v2/logs/pipeline.log`, and `results/v2/final_video.mp4` with HD clips. Then update docs/WRITEUP.md with
the v2 row, whatever it shows.

**Result:** 277 of 304 demos kept, 120k steps, checkpoint 80k chosen (71% dirt on validation seeds 50-59, 57% on the
random test seeds). Dirt removed rose with the cloth on the left (1% to 41%) and on the 0.86 m desk (39% to 66%). The
other three rooms moved by less than the desk-to-desk noise, and success fell in default, random and desk 0.74.

---

## Optional extensions (only if time is left; ranked)

- **S2. Turn to clean face.** Resets cloth load. Now has a purpose once M2 lands (heavy-dirt rooms exceed
  `load_cap`). A "face counter" with a scripted regrasp motion is acceptable.
- **S1. Lamp and phone.** Pick, park, wipe the footprint, replace at the recorded pose. Metric: replace error
  < 1 cm, "knocked over" = tilt > 30 deg.
- **Diffusion Policy** (see M5).
- **O1. Dirt-aware expert.** Skip rows with no dirt; re-record; retrain.
- **Friction-grasp variant** (`weld_grasp=False`) for the write-up.

---

## Results log

| Date | Commit | Milestone | Policy | Seeds | Dirt | Coverage | Force in range | Peak F | Time | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-11 | 29c56f2 | M0 | scripted (privileged) | 1-8 | 95.6% | 91.8% | 95.6% | 47-99 N | ~40 s | base -0.44, 20x20 pad, weld |
| 2026-12-13 | 241527b | M3 prep | scripted (privileged) | 3 | 89-91% | 89-92% | 75% at z 0.74/0.77, 94-97% at 0.80-0.86 | 59-100 N | 37-40 s | desk top height sweep 0.74 to 0.86, all grasped |
| 2026-12-13 | e77f1a7 | M1 | scripted (privileged) | 0-19 | 97.3% | 95.4% | 92.7% | median 85 N | 46.5 s | corner gating, max_reach 0.77, force guard 60 N; success 16/20 |
| 2026-12-13 | c7301c2 | M2 | scripted (privileged) | 0-19 | 97.7% | 95.6% | 94.7% | ~77 N | 46.4 s | reproducible seeds; streaked 0.13%; success 16/20 |
| 2026-12-13 | c7301c2 | M2 | scripted, heavy dirt 300 | 0 | 98.7% | 95.3% | 89.2% | 88 N | 47.0 s | streaked 41.7%, cloth load 296 > cap 200 |
| 2026-12-13 | 8786c23 | M3 | privileged vs nominal script | 0-9 | see DESIGN D10 table | | | | | random rooms: 96.1% vs 30.7% dirt; desk 0.74: 93.3% vs 0% |
| 2026-12-14 | 0a4138b | M5 | ACT 40k, room nominal | 0-19 | 64.8% | 62.1% | 75.5% | 100 N | t95 29.2 s | success 35% (privileged 80%, nominal script 80%) |
| 2026-12-14 | 0a4138b | M5 | ACT 40k, room random | 0-19 | 59.6% | 56.8% | 78.6% | 71 N | t95 26.0 s | success 25% (privileged 60%, nominal script 10%) |
| 2026-12-14 | 0a4138b | M5 | ACT 40k, room random+cloth_left | 0-19 | 0.6% | 0.5% | 5.0% | 2 N | t95 n/a | success 0% (privileged 55%, nominal script 0%) |
| 2026-12-14 | 0a4138b | M5 | ACT 40k, room random+desk_074 | 0-19 | 25.2% | 23.5% | 53.9% | 56 N | t95 35.9 s | success 10% (privileged 50%, nominal script 0%) |
| 2026-12-14 | 0a4138b | M5 | ACT 40k, room random+desk_086 | 0-19 | 38.8% | 38.5% | 70.7% | 88 N | t95 36.6 s | success 5% (privileged 65%, nominal script 0%) |
| 2026-12-14 | 91499fc | M8 | ACT v2 80k, room nominal | 0-19 | 55.8% | 54.5% | 62.8% | 80 N | t95 31.1 s | success 5% (v1 35%); streaked 2.45% |
| 2026-12-14 | 91499fc | M8 | ACT v2 80k, room random | 0-19 | 56.7% | 55.1% | 75.5% | 89 N | t95 29.1 s | success 5% (v1 25%); streaked 5.06%. No ensembling: 59.4% dirt, 30% success, 1.56% streaked |
| 2026-12-14 | 91499fc | M8 | ACT v2 80k, room random+cloth_left | 0-19 | 40.9% | 44.6% | 84.9% | 75 N | t95 26.8 s | success 5% (v1 0%); streaked 8.07%; inside v2's demo range |
| 2026-12-14 | 91499fc | M8 | ACT v2 80k, room random+desk_074 | 0-19 | 15.4% | 13.8% | 57.3% | 122 N | t95 28.4 s | success 0% (v1 10%); streaked 3.63% |
| 2026-12-14 | 91499fc | M8 | ACT v2 80k, room random+desk_086 | 0-19 | 66.4% | 66.7% | 90.9% | 88 N | t95 26.5 s | success 10% (v1 5%); streaked 3.14% |
