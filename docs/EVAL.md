# Evaluation protocol

## Metrics (all from `DeskWipe.metrics()`, computed per episode)

| Metric | Definition |
|---|---|
| `dirt_removed` | Fraction of dirt discs that were inside the pad's bottom footprint on some step where pad force >= 2 N and the pad normal was within ~15 deg of vertical (`flat_cos_min = 0.966`). |
| `coverage` | Same rule applied to every 1 cm cell of the 60 x 120 cm desk (7200 cells). |
| `force_in_range` | Among steps with pad force >= 2 N, the fraction with force in [2, 30] N. |
| `force_max` | Max pad force over the episode (N). Includes grasp and touchdown. |
| `time_s` | Control steps / 20 Hz. The episode horizon is 60 s. |
| `streak_frac` | Fraction of 1 cm desk cells left streaked at the end (DESIGN D11): marked under the pad's trailing edge during light/tilted contact or when the cloth load exceeds `load_cap`, cleared by a later good pass. |
| `cloth_load` | Dirt discs picked up by the cloth face (streaks once above `load_cap = 200`). |
| `success` | `dirt_removed >= 0.95`, `streak_frac <= 0.01` and `time_s <= 60`. |

Pad force = summed normal force of all contacts between geom `cloth_pad` and geom `table_collision`
(`mujoco.mj_contactForce`), updated every control step.

Since M2, dirt removal alone is not success: a saturated cloth removes dirt and leaves streaks (heavy-dirt seed 0:
98.7% dirt removed, 41.7% of the desk streaked).

Since 2026-12-13 a seed fixes everything, including robosuite's robot start-pose noise (which used NumPy's global
RNG and made reruns differ by up to 3 points of force-in-range). Re-running a seed gives identical metrics.

## Protocol

- **Seeds 0 to 49** for nominal eval. Recording uses seeds >= 1000, so eval scenes are held out. A seed fixes the
  dirt layout and the cloth start pose.
- Same seeds for every policy.
- Learned policies: use `checkpoints/last`. If you evaluate several checkpoints, pick the one to report using
  seeds 50 to 59 (a validation split), then report on 0 to 49. Do not choose checkpoints by their 0-49 score.
- Report the mean over episodes. Also report the success rate and the worst seed.

## Room variants: what the script can't handle (Johannis, 2026-12-13)

The comparison that matters is rooms the script was not written for. Policies compared (DESIGN D10):
**privileged script** (knows the true cloth pose and desk height, an upper bound), **nominal script** (written for
the default room only), **ACT** (cameras plus force, no ground truth), Diffusion if trained.

| Setting | How | Seeds | What it tests |
|---|---|---|---|
| Nominal room | default `task_config` | 0 to 49 | Sanity. Expect privileged script to win |
| Randomized room (in distribution) | same room ranges as the demos (MILESTONES M3) | 0 to 49 | New rooms of the kind seen in training |
| Cloth far away (out of distribution) | cloth spawn outside the demo range, e.g. robot's left side `y in [0.30, 0.40]` | 0 to 19 | Finding the cloth somewhere new |
| Desk low / high (out of distribution) | `desk_top_z` 0.74 and 0.86 (demos use 0.77 to 0.83) | 0 to 19 each | Height beyond what was seen |
| Heavy dirt (after M2) | `{"n_dirt": 300}` | 0 to 19 | Exceeds cloth load cap, so streaks if the face isn't turned |

Rules:
- A variant is only fair if the **privileged** script succeeds on it. Check that before running the others; if it
  fails, change or drop the variant (and say so).
- Measured 2026-12-13: the privileged script grasps and wipes at desk heights 0.74 to 0.86, but force in range is
  ~75% at 0.74 and 0.77 versus ~96% at 0.80. Lower desks are harder for everyone; report it.
- The top-down camera is fixed in the world (z = 2.05), so a different desk height looks different in the image.
- The randomized-room variants need room sampling in `eval_policy.py` (same sampler as `record_demos.py`,
  seeded by the episode seed). Part of M3.

## Commands

```bash
make baseline eval-act eval-dp              # nominal, seeds 0-49
# one robustness run (repeat per variant and per policy):
python scripts/eval_policy.py --policy scripted --seeds 0-19 \
    --task-config '{"desk_top_z": 0.74}' --out results/scripted_desk074
python scripts/compare.py results/scripted results/act results/diffusion
```

## Reading the results

- If a learned policy has high dirt_removed but low force_in_range, it is pressing too hard. Check force traces
  before claiming it cleans well.
- A learned policy that never grasps scores ~0 on everything. That's a pipeline bug, not a result.
  Check the processor files and the image flip first.
- Expect the privileged script to win everywhere. The result is where ACT lands between the nominal script and
  the privileged script on the shifted rooms.
