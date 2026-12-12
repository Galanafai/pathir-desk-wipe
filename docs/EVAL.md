# Evaluation protocol

## Metrics (all from `DeskWipe.metrics()`, computed per episode)

| Metric | Definition |
|---|---|
| `dirt_removed` | Fraction of dirt discs that were inside the pad's bottom footprint on some step where pad force >= 2 N and the pad normal was within ~15 deg of vertical (`flat_cos_min = 0.966`). |
| `coverage` | Same rule applied to every 1 cm cell of the 60 x 120 cm desk (7200 cells). |
| `force_in_range` | Among steps with pad force >= 2 N, the fraction with force in [2, 30] N. |
| `force_max` | Max pad force over the episode (N). Includes grasp and touchdown. |
| `time_s` | Control steps / 20 Hz. The episode horizon is 60 s. |
| `success` | `dirt_removed >= 0.95` and `time_s <= 60`. |

Pad force = summed normal force of all contacts between geom `cloth_pad` and geom `table_collision`
(`mujoco.mj_contactForce`), updated every control step.

Known limitation: dirt is removed instantly when swept under pressure. There is no smearing (see optional S3).
Say so in the write-up.

## Protocol

- **Seeds 0 to 49** for nominal eval. Recording uses seeds >= 1000, so eval scenes are held out. A seed fixes the
  dirt layout and the cloth start pose.
- Same seeds for every policy.
- Learned policies: use `checkpoints/last`. If you evaluate several checkpoints, pick the one to report using
  seeds 50 to 59 (a validation split), then report on 0 to 49. Do not choose checkpoints by their 0-49 score.
- Report the mean over episodes. Also report the success rate and the worst seed.

## Robustness variants (seeds 0 to 19)

Pass with `--task-config`:

| Variant | JSON | What it tests |
|---|---|---|
| Lower desk | `{"desk_top_z": 0.78}` | 2 cm height change. The scripted policy reads the cloth height so it adapts; a learned policy has to |
| Heavy dirt | `{"n_dirt": 300}` | More, denser dirt |
| Cloth moved | `{"cloth_x_range": [-0.12, -0.06], "cloth_y_range": [-0.30, -0.24]}` | Cloth outside the demo spawn region |

Note: `desk_top_z` also moves the top-down camera with the desk (it is placed relative to the desk). That's
intended.

## Commands

```bash
make baseline eval-act eval-dp              # nominal, seeds 0-49
# one robustness run (repeat per variant and per policy):
python scripts/eval_policy.py --policy scripted --seeds 0-19 \
    --task-config '{"desk_top_z": 0.78}' --out results/scripted_lowdesk
python scripts/compare.py results/scripted results/act results/diffusion
```

## Reading the results

- If a learned policy has high dirt_removed but low force_in_range, it is pressing too hard. Check force traces
  before claiming it cleans well.
- A learned policy that never grasps scores ~0 on everything. That's a pipeline bug, not a result.
  Check the processor files and the image flip first.
- Expect the scripted policy to win nominally. The interesting rows are the robustness ones.
