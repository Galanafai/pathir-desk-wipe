# pathir-desk-wipe

Wiping a hotel desk with a parallel-gripper arm, in simulation. Pathir mini project, December 2026.

A Panda arm picks up a folded cloth and wipes a 120 x 60 cm desk the way a housekeeper does: an overlapping
S-sweep from back to front, steady pressure, edges and corners last. A scripted baseline generates demos, and
ACT (via LeRobot) is trained on them and compared with the script in rooms it was and was not written for.

**Status (2026-12-14): complete.** Video: `results/final_video.mp4`. Write-up: `docs/WRITEUP.md`.

Dirt removed, 20 desks per row (same desks for every policy):

| Room | Script, perfect knowledge | Script, one room | ACT (cameras + touch) |
|---|---|---|---|
| Default room | 98% | 93% | 65% |
| New rooms like the demos | 96% | 21% | 60% |
| Desk 6 cm higher (outside demos) | 94% | 24% | 39% |
| Desk 6 cm lower (outside demos) | 92% | 0% | 25% |
| Cloth on the robot's left (never in demos) | 94% | 9% | 1% |

The learned policy handles new rooms far better than a one-room script, without being told where anything is,
but it does not extrapolate and often stops partway through the sweep. Details in `docs/WRITEUP.md`.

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
