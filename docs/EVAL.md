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
| `t95_s` | Seconds until 95% of the dirt was first gone (None if never). The fair time metric: a learned policy has no "done" and always runs the full 60 s, so `time_s` is always 60 for it. Summaries report the median over episodes that got there, plus `reached_95`. |
| `success` | `dirt_removed >= 0.95`, `t95_s <= 60` and `streak_frac <= 0.01`. |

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

| Setting | `--rooms` | Seeds | What it tests |
|---|---|---|---|
| Nominal room | `nominal` | 0 to 49 | Sanity. Expect both scripts to do well |
| Random rooms (in distribution) | `random` | 0 to 49 | Cloth x [-0.20, -0.02], y [-0.45, -0.20], yaw +/-0.3; desk top 0.77 to 0.83 m (same as demos) |
| Cloth on the robot's left (OOD) | `random+cloth_left` | 0 to 19 | Cloth y in [0.30, 0.40]: a side the demos never show |
| Desk low / high (OOD) | `random+desk_074`, `random+desk_086` | 0 to 19 each | Height beyond the 0.77 to 0.83 demo range |
| Heavy dirt | `random+heavy_dirt` | 0 to 19 | 300 discs: exceeds the cloth load cap, so streaks unless the face is turned |

Policies per setting: `--wipe-params '{"perception": "privileged"}'`, `--wipe-params '{"perception": "nominal"}'`,
and the learned checkpoint(s). Rooms are drawn from the seed with their own RNG stream, so every policy sees the
same room for the same seed.

Fairness check (M3, seeds 0 to 9): the privileged script removes 93 to 97% of dirt in every setting above
(heavy dirt not yet run with random rooms). Results table in DESIGN D10.

Rules:
- A variant is only fair if the **privileged** script succeeds on it. Check that before running the others; if it
  fails, change or drop the variant (and say so).
- Measured 2026-12-13: the privileged script grasps and wipes at desk heights 0.74 to 0.86, but force in range is
  ~75% at 0.74 and 0.77 versus ~96% at 0.80. Lower desks are harder for everyone; report it.
- The top-down camera is fixed in the world (z = 2.05), so a different desk height looks different in the image.
- Room sampling lives in `src/deskwipe/rooms.py`, shared by `record_demos.py` (default `--rooms random`) and
  `eval_policy.py` (default `--rooms nominal`).

## Commands

```bash
make baseline eval-act eval-dp              # nominal, seeds 0-49
# one room setting x one policy (repeat per setting and per policy):
python scripts/eval_policy.py --policy scripted --wipe-params '{"perception": "nominal"}' \
    --rooms random+desk_074 --seeds 0-19 --out results/nominal_desk074
python scripts/eval_policy.py --policy outputs/train/act_deskwipe/checkpoints/last/pretrained_model \
    --rooms random+desk_074 --seeds 0-19 --out results/act_desk074
python scripts/compare.py results/scripted results/act results/diffusion
```

## Reading the results

- If a learned policy has high dirt_removed but low force_in_range, it is pressing too hard. Check force traces
  before claiming it cleans well.
- A learned policy that never grasps scores ~0 on everything. That's a pipeline bug, not a result.
  Check the processor files and the image flip first.
- Expect the privileged script to win everywhere. The result is where ACT lands between the nominal script and
  the privileged script on the shifted rooms.
