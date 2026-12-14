# CLAUDE.md

Instructions for Claude Code working in this repo. Read this file fully before doing anything, then read the
doc for the milestone you are working on. Keep this file current: if you learn something that contradicts it,
fix it here in the same change.

## What this project is

Pathir mini project (brief from Johannis Clifford-Flower, Dec 2026): in simulation, a single arm with a parallel
gripper holds a folded cloth and wipes a ~120 x 60 cm hotel desk the way a 5-star housekeeper would. Deliverables:
a scripted baseline, a learned policy (ACT and/or Diffusion) trained on demos from that baseline, a comparison,
a short video, and half a page on what was hard and what to do next.

The owner (Galanafai) wants this done in **few hours**. Prefer the smallest change that meets the milestone's
acceptance criteria. Do not add frameworks, abstractions, or features that no milestone asks for.

## Read next

| Doc | When |
|---|---|
| `docs/BRIEF.md` | What was asked, what we changed and why, success criteria |
| `docs/DESIGN.md` | Architecture and the design decisions (D1 to D13). Read before changing env or policy code |
| `docs/VERIFIED_STACK.md` | Exact versions, install, every gotcha found while verifying, measured numbers |
| `docs/MILESTONES.md` | The task list with acceptance criteria. Work top to bottom |
| `docs/EVAL.md` | Metric definitions and the comparison protocol |
| `docs/WRITEUP_TEMPLATE.md` | Final half-page structure |
| `docs/RUNPOD.md` | Running the GPU part (demos, training, evals) on a RunPod pod with `scripts/runpod_pipeline.sh` |
| `docs/WRITEUP.md` | The deliverable half page plus results summary (2026-12-14 run) |

## Golden rules

1. **Never change pinned versions** in `pyproject.toml` without re-running the full verification in
   `docs/VERIFIED_STACK.md` section 6. Three of the pins exist because the newer version breaks something.
2. **`src/deskwipe/lerobot_io.py` is the single source of truth** for observation and action layout. Recording
   and evaluation both import it. If you change it, the existing dataset is invalid: re-record.
3. **Measure, don't assume.** Anything about physics, axes, or reach gets checked in sim with a printed number
   before you rely on it. Several "obvious" assumptions in this project were wrong (see VERIFIED_STACK section 3).
4. **Run `make test` before and after every change** to env, control, scripted, or lerobot_io code.
5. **Report results honestly.** If the learned policy is worse than the scripted one, that is the finding. Never
   tune eval seeds, thresholds, or metric definitions to make a number look better. Eval seeds are 0 to 49;
   recording seeds start at 1000. Keep them disjoint.
6. Headless always: set `MUJOCO_GL=egl` (the Makefile does). OSMesa is not installed in typical containers.
7. Writing style for docs and the write-up: plain, direct, no em dashes or double hyphens in prose, no hype.

## Commands

```bash
make install            # uv venv (Python 3.12) + editable install with pinned deps
make test               # 13 invariant tests, ~20 s on CPU (includes one full scripted episode)
make baseline           # scripted policy on eval seeds 0-49 -> results/scripted/
make demos              # 150 scripted demos with DART noise -> data/deskwipe/ (LeRobotDataset v3)
make train-act          # ACT on data/deskwipe (GPU)
make train-dp           # Diffusion Policy on data/deskwipe (GPU)
make eval-act eval-dp   # closed-loop eval of the last checkpoints on seeds 0-49
make compare            # markdown comparison table -> results/comparison.md
make eval-rooms         # Johannis's comparison: privileged/nominal script + ACT in every room setting (DESIGN D10)
make compare-rooms      # one table per room setting -> results/comparison_rooms.md
bash scripts/runpod_pipeline.sh   # v1: the whole GPU part end to end (docs/RUNPOD.md)
bash scripts/runpod_v2.sh         # ACT v2: wide demos, progress inputs, longer training, TE (docs/RUNPOD.md section 6)
```

Override with variables, e.g. `make demos EPISODES=20`, `make eval-act SEEDS=0-9 DEVICE=cpu`.
If `download.pytorch.org` is blocked, add `BACKBONE=null` to train targets (Diffusion also needs
`--policy.use_group_norm=true` then; see VERIFIED_STACK 3.8).

## File map

```
src/deskwipe/
  env.py          DeskWipe robosuite env: desk, dirt, cloth, wipe rule, metrics, weld grasp
  control.py      world-frame pose targets -> OSC_POSE delta actions; down_rot() orientation helper
  scripted.py     ScriptedWiper: waypoint state machine + force loop (the baseline and the demo expert)
  lerobot_io.py   features(), env_kwargs(), obs_to_frame(): the dataset/runtime contract
  rooms.py        room sampler: nominal, random (demo distribution), random+<ood> variants
  assets/cloth.xml  rigid folded-cloth pad (20x20 cm) with a fold ridge the fingers pinch
scripts/
  record_demos.py demos -> LeRobotDataset, with DART noise (noise executed, clean action recorded)
  eval_policy.py  scripted or learned policy on fixed seeds -> episodes.jsonl, summary.json, mp4s
  compare.py      results/*/summary.json -> markdown table
  runpod_pipeline.sh  preflight -> tests -> demo shards -> merge -> ACT -> room evals -> tables -> push results
  make_video.py   results dir -> final_video.mp4 (3 policies side by side, 3 rooms; HD clips if present)
  make_video_v1v2.py  results dir -> results/v2/v1_vs_v2.mp4 (ACT v1 vs v2, same desks, 20-desk averages on screen)
  render_hd.sh    re-run the 9 video episodes with a 540 px camera (needs the ACT checkpoint: GPU box)
  runpod_v2.sh    ACT v2 end to end -> results/v2/
tests/test_smoke.py  invariants that were measured (versions, axes, force readout, end-to-end baseline)
```

## Key facts you will otherwise get wrong

These were measured on 2026-12-11. Details and evidence in `docs/VERIFIED_STACK.md`.

- World frame: +x away from the robot (desk back edge), +y robot's left, +z up. Desk top at z = 0.80.
- Robot base at x = -0.44 (not robosuite's default -0.46). Standing closer was tested and doesn't help
  this arm (DESIGN D5). The stock pedestal overlaps the desk edge by 2 cm visually; that's expected.
- The sweep needs corner gating, `max_reach = 0.77` and a 60 N force guard (DESIGN D12). Without them the
  eef either cuts corners (lags a median 16 cm) or falls into a joint-limit trap at the far corners.
- Fixed bodies never collide in MuJoCo, so "no contacts" proves nothing about overlap. Use `mj_geomDistance`.
- A seed is fully reproducible only because `DeskWipe._reset_internal` re-seeds NumPy's global RNG (robosuite's
  robot init noise uses it). Don't remove that, and don't call `np.random.seed` elsewhere.
- Success = dirt >= 95% at the end, reached within 60 s (`t95_s`), streaked <= 1%. Learned policies have no
  "done" and always run 60 s, so compare `t95_s`, not `time_s`. Streaks mostly come from a saturated cloth (load > 200
  discs); light-contact streaks are rare because rigid-pad contact is close to on/off (DESIGN D11).
- Action (BASIC composite controller, Panda): 7-D `[dx, dy, dz, dax, day, daz, grip]`, each in [-1, 1].
  Position scale 0.05 m per unit, rotation 0.5 rad per unit, deltas in the robot base frame. grip: -1 open, +1 close.
- Gripper "down" orientation: `down_rot(yaw)`. The Panda's default start is `yaw = pi/2`.
  **Fingers close along the tool x axis**, i.e. along world y at the default yaw.
- The cloth ridge runs along the cloth's local x. Grasp yaw = cloth yaw + pi/2.
- `env.pad_force` is the summed normal force between the pad geom and the desk geom, computed with
  `mj_contactForce`. A resting cloth reads its own weight (1.57 N), which is tested.
- robosuite squeezes 1-element observables to 0-d arrays. Use `np.atleast_1d` (already done in lerobot_io).
- robosuite images come out upside down. `obs_to_frame` flips them; anything else that saves images must too.
- `horizon = 1200` steps at 20 Hz = the brief's 60 s limit. Episodes that need more steps have failed the brief.
- The weld grasp (`weld_grasp=True`, default) locks the cloth to the hand once both fingers touch the ridge and
  the gripper command is positive. It releases on a negative command. See DESIGN D3.
- `observation.state` is **20-D** since ACT v2 (DESIGN D13): arm state (10) + progress (10: elapsed time, pressed
  fraction overall and in 8 regions). **No cloth pose and no desk height**, and the `deskview` camera is fixed in
  the world at z = 2.05 (DESIGN D10). Never add ground truth back into policy inputs.
- Trained checkpoints are not in git. They are in the GitHub release `models-2026-12-14` (act_v1.tar.gz, act_v2_080000.tar.gz).
- The v1 ACT checkpoint expects the old 10-D state. To run it (e.g. `render_hd.sh` for the v1 video), check out
  commit `149d5bb` first.
- The scripted policy has two modes (`WipeParams.perception`). `privileged` reads the true cloth pose and desk
  height (upper bound). `nominal` assumes the default room (a script written for one room). Learned policies are
  compared against both, over the rooms in `rooms.py` (DESIGN D10, EVAL.md).
- The reach limit shrinks on desks lower than 0.80 m and never grows above 0.77 (DESIGN D12).

## Decisions from Johannis (2026-12-13, full text in docs/BRIEF.md)

- Robot may stand closer to the desk; cloth stays 20 x 20 cm.
- 8 N target force is fine (steady, light, not a scrub).
- Streaks left behind are the failure that matters: model them (DESIGN D11, M2).
- Test the learned policy on rooms the script can't handle: moved cloth, different desk height.

## How to work a milestone

1. Read its section in `docs/MILESTONES.md`. Restate the acceptance criteria to yourself.
2. Make the change. Keep diffs small and local.
3. Run `make test`, then the milestone's own check command.
4. Update `docs/MILESTONES.md` status and the "Results log" table with the numbers you got, the date, and the
   git commit. If you discovered a new gotcha, add it to `docs/VERIFIED_STACK.md` section 3 and, if it is the
   kind of thing that will bite again, to "Key facts" above.
5. Commit with a message that says what changed and the measured effect.

## Don'ts

- Don't simulate deformable cloth (MuJoCo flex/composite). Decided against in DESIGN D2.
- Don't subclass robosuite's `Wipe` env. It hard-asserts its own wiping tool; see DESIGN D1.
- Don't let a learned policy output forces or joint torques. It outputs OSC pose deltas; pressure comes from the
  controller plus the scripted force loop in demos. See DESIGN D7.
- Don't push models or datasets to the Hugging Face Hub (`--policy.push_to_hub=false` is set everywhere).
- Don't commit `data/` or `outputs/` (large, git-ignored). `results/` IS committed: that's how runs on the GPU
  box get back to the owner and to Claude in claude.ai.
- Don't start long training runs on CPU. Training belongs on the GPU box (RunPod, headless).
