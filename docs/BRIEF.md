# Brief and scope

Source: "PATHIR MINI PROJECT: Wiping a hotel desk with a parallel gripper (in sim)", Johannis Clifford-Flower,
December 2026. The brief explicitly invites changes ("change anything you think is wrong"), and the owner asked
to take its wording and requirements lightly. This file records what we kept, changed, and dropped.

## Answers from Johannis (2026-12-13)

All three proposed changes accepted (pre-folded rigid cloth, locked grasp, cloth-turning and lamp/phone moved
after the learned-policy comparison).

1. **Reach:** assume the robot stands closer to the desk, like a housekeeper does. **Keep the cloth the same size**
   (20 x 20 cm). So the base position is free to change; the pad is not.
2. **Force:** never measured. 8 N is a good start: steady and light, not a scrub. Keep 8 N target, 2 to 30 N band.
3. **Failure mode that matters:** **streaks left behind**, more than dirt dragged around. Model streaks next
   (DESIGN D11, milestone M2).
4. **Learned policy:** test **what the script can't handle**: cloth in a different spot, different desk height.
   "Every room is a bit different." This changes the comparison (DESIGN D10, EVAL.md).
5. Reference video: a phone video of the S-pattern was shared (notes below). He may send another.

### Notes from the reference video (9.3 s, first person, `S-pattern_desk_wipe.mp4`, not in the repo)
- Cloth: light blue microfiber folded into a square, held flat under an open palm. Pressure comes from the palm,
  spread over the whole folded pad.
- Pattern: three rows, back edge first, alternating direction (left to right, right to left, left to right).
- Rows are about one cloth width apart with little visible overlap. Each row takes roughly 2 to 4 s.
- No separate edge pass is visible in this clip; it may just be short.
- These are eyeball estimates from a phone video with no scale reference. Our script (0.30 m/s, 25% overlap,
  back to front, alternating) is consistent with it. Not worth tuning to the clip.

## Goal (as given)

In simulation, a single arm with a cheap parallel gripper holds a cloth and wipes a hotel desk clean the way a
5-star housekeeper would. Why: wiping is a big part of every room clean, most robot demos drag the cloth instead
of cleaning, and a parallel gripper keeps the robot cheap enough to pay back for hotels.

## Housekeeper standard vs. what we implement

| # | Housekeeper standard | Status | Notes |
|---|---|---|---|
| 1 | Fold cloth into quarters for a clean face | **Pre-folded** | Cloth starts folded (20x20 cm pad = 40x40 microfiber in quarters). Folding with one parallel gripper is its own research problem. |
| 2 | Lift items, wipe under, replace exactly | **Stretch (S1)** | Lamp and phone, after the learned-policy comparison (agreed). |
| 3 | Overlapping S-shape, back to front | **Done** | Rows along the long axis, 25% overlap, back edge first. |
| 4 | Steady pressure, flat on surface | **Done** | Force loop targets 8 N; wiping only counts when the pad is within ~15 deg of flat. |
| 5 | Edges and corners last | **Done** | Perimeter pass after the S-sweep. |
| 6 | Turn cloth to a clean face when dirty | **Stretch (S2)** | Needs a dirt-load model (S3) to be meaningful. |

## Success criteria

| Brief | How we measure it | Where |
|---|---|---|
| 95%+ surface covered | `coverage`: fraction of 1 cm desk cells swept by the pad while pressing at >= 2 N and flat | `env.metrics()` |
| Dirt actually removed, not smeared | `dirt_removed`, plus `streak_frac` once M2 lands: fraction of the desk left with streaks (DESIGN D11). Johannis: streaks are the failure that matters | `env.metrics()` |
| Contact force in a sensible range | `force_in_range`: fraction of in-contact steps with pad force in [2, 30] N. Also report `force_max` | `env.metrics()` |
| Under 60 s per desk | `time_s`; env horizon is 1200 steps at 20 Hz = 60 s | `env.metrics()` |
| Nothing knocked over (stretch) | Item displacement from start pose after replace | S1 |

**Success per episode** (used in eval): `dirt_removed >= 0.95`, 95% reached within 60 s (`t95_s`), and
`streak_frac <= 0.01` (added after Johannis's answers).

## Scope changes we made (and the one-line reason)

- **Rigid cloth, not deformable.** Grasped deformable cloth in MuJoCo is slow and unstable, and it adds nothing
  to the wiping result. (DESIGN D2)
- **Weld-on-grasp by default.** Friction grasp also works but drifts ~2 cm in the hand and gives noisier force.
  The brief is about wiping quality, not grasp robustness. (DESIGN D3)
- **Privileged force signal.** The force loop reads the simulated pad force. On hardware that is a wrist F/T
  sensor or motor current. (DESIGN D6)
- **Desk reach.** Johannis: the robot may stand closer to the desk; the cloth stays 20 x 20 cm. Tested: closer
  doesn't help the Panda (joint limits), so the base stayed put and the path was fixed instead. Coverage is now
  95.4%. (DESIGN D5, D12)
- **No ground truth for the learned policy.** It must find the cloth from cameras and the desk from contact.
  The scripted baseline is reported twice: with perfect knowledge, and with only the nominal room layout.
  (DESIGN D10)

## Timeline (from the brief, adjusted)

| When | Brief | Plan |
|---|---|---|
| Fri 11 Dec | Read, send questions, change what's wrong | Done. Answers received Sun 13 Dec (above) |
| Weekend 12 to 14 Dec | Scene + scripted baseline | Baseline done, M1 done (coverage 95.4%). Remaining: M2 (streaks), M3 (generalization setup) |
| Weekend 18 to 21 Dec | Learned policy, compare | M4 to M7 |
| After | Short video + half page | M6 |

## Out of scope (from the brief)

No hardware purchases, no bed making, no moving between rooms.
