# pathir-desk-wipe

Wiping a hotel desk with a parallel-gripper arm, in simulation. Pathir mini project, December 2026.

A Panda arm picks up a folded cloth and wipes a 120 x 60 cm desk the way a housekeeper does: an overlapping
S-sweep from back to front, steady pressure, edges and corners last. A scripted baseline generates demos, and
ACT and Diffusion Policy (via LeRobot) are trained on them and compared with it.

**Status:** stack verified end to end, scripted baseline working. Plan updated 2026-12-13 with Johannis's
answers (robot closer to the desk, model streaks, test the learned policy on rooms the script wasn't written
for). Learned policies not trained yet. See `docs/MILESTONES.md`.

| Scripted baseline (seeds 0 to 19) | |
|---|---|
| Dirt removed | 97.7% |
| Surface coverage | 95.6% (target 95%) |
| Desk left streaked | 0.13% (41.7% on a heavy-dirt desk: the cloth saturates) |
| Time with force in 2 to 30 N | 94.7% (target 95%) |
| Time per desk | 46.4 s (limit 60 s) |

## Quick start

```bash
make install && source .venv/bin/activate
make test                      # ~10 s
make baseline SEEDS=0-4        # scripted policy, writes results/scripted/ (metrics + mp4)
```

Headless by default (`MUJOCO_GL=egl`). Python 3.12. Pins in `pyproject.toml` are deliberate, see
`docs/VERIFIED_STACK.md`.

## Pipeline

```
make demos       # scripted expert + DART noise -> data/deskwipe (LeRobotDataset v3)
make train-act   # GPU
make train-dp    # GPU
make eval-act eval-dp baseline
make compare     # results/comparison.md
```

## Docs

- `CLAUDE.md`: working instructions for Claude Code (start here if you are an agent)
- `docs/BRIEF.md`: the brief, what we changed, success criteria
- `docs/DESIGN.md`: architecture and decisions
- `docs/VERIFIED_STACK.md`: versions, gotchas, measured numbers
- `docs/MILESTONES.md`: task list and results log
- `docs/EVAL.md`: metrics and comparison protocol
- `docs/QUESTIONS_FOR_JOHANNIS.md`: open questions on the brief

## Stack

robosuite 1.5.1, MuJoCo 3.3.7, LeRobot 0.7.1 (ACT, Diffusion Policy), PyTorch 2.15.
