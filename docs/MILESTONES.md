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

## M2. Streak model. **NEXT** (1 to 2 h)

Build DESIGN D11 exactly (load, two streak sources, trailing edge, clearing rule, `streak_frac`, visual pool).

1. Add the state and rules to `env.py`, plus `streak_frac` in `metrics()` and the `success` rule in
   `scripts/eval_policy.py` (`streak_frac <= 0.01`) and `scripts/compare.py`.
2. Tests (fast, no full episode): drag the held pad across the desk at ~1 N and check streaks appear and dirt
   stays; repeat the pass at ~8 N and check they clear; set `load_cap` tiny and check a good pass now streaks.
3. Run the scripted baseline on seeds 0 to 9 and record `streak_frac`. If the baseline itself streaks badly,
   the likely causes are touchdown and row turns (force dips). Fix those in the script, not by loosening D11.
4. One video showing streaks appearing (e.g. a deliberately light pass) for the write-up.

**Acceptance:** tests pass; baseline `streak_frac` reported on 10 seeds in the results log; D11 parameters noted.

---

## M3. Generalization setup (DESIGN D10). TODO (1 h)

1. `WipeParams.perception`: `"privileged"` (current behavior) or `"nominal"` (cloth at the centre of the default
   spawn region, yaw 0, desk top 0.80). Only `ScriptedWiper.reset()` changes. Force loop stays in both.
2. Room randomization for demos, as a dict in `record_demos.py` sampled per episode into `task_config`:
   cloth x in [-0.24, -0.04], y in [-0.46, -0.20], yaw in [-0.3, 0.3]; desk_top_z in [0.77, 0.83].
   Check each range end with the privileged script on 2 seeds before recording (reach changes with base_x from M1).
3. Eval variants in `docs/EVAL.md` (in-distribution randomized rooms, and two out-of-distribution ones).
   Check that the privileged script still succeeds on each variant. If it can't, the variant is unfair: drop it.

**Acceptance:** a measured table in the results log: privileged vs. nominal script on the nominal room and on
each variant, seeds 0 to 9. Expected: nominal fails when the cloth moves or the desk drops; privileged doesn't.

---

## M4. Record demos. TODO (30 min of work, compute varies)

1. Smoke: `make demos EPISODES=4`. Open a video under `data/deskwipe/videos/` and confirm upright images with
   cloth and dirt visible.
2. Full: 150 episodes over randomized rooms (M3). Use parallel shards on a multi-core machine
   (VERIFIED_STACK section 5); test the merge on two tiny shards first.
3. Check `record_log.jsonl`: kept fraction, mean dirt and streak of kept episodes.

**Acceptance:** >= 120 kept episodes; kept episodes average >= 0.93 dirt_removed; the dataset loads and
`len(ds)` equals the sum of episode lengths.

---

## M5. Train ACT. TODO (15 min of work, ~1 to 2 h GPU)

`make train-act`. Starting values (not tuned): chunk_size 50, n_action_steps 25, batch 32, 40k steps.
Quick closed-loop check at 20k steps on 5 seeds. If it never grasps: check processor files loaded
(VERIFIED_STACK 3.10) and the image flip, then try n_action_steps 10.

**Acceptance:** `checkpoints/last` exists; `make eval-act SEEDS=0-9` runs and grasps in most episodes.

Diffusion Policy is optional now (owner wants few hours). Same steps with `make train-dp` if there is time.

---

## M6. Evaluate and compare. TODO (1 h)

Follow `docs/EVAL.md`. Three columns: privileged script, nominal script, ACT (plus Diffusion if trained).
Nominal room and each variant. Save best and worst videos per policy.

**Acceptance:** `results/comparison.md` with one table per room setting, every number from a `summary.json`.

---

## M7. Video and half-page write-up. TODO (1 h)

60 to 90 s video (privileged script, nominal script failing on a shifted room, ACT on the same room), with
metrics captions. Write-up from `docs/WRITEUP_TEMPLATE.md`.

**Acceptance:** `results/final_video.mp4` and `docs/WRITEUP.md`; every number traceable to `results/`.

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
| 2026-12-13 | (M1 commit) | M1 | scripted (privileged) | 0-19 | 97.3% | 95.4% | 92.7% | median 85 N | 46.5 s | corner gating, max_reach 0.77, force guard 60 N; success 16/20 |
