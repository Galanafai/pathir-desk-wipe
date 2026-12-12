# Brief and scope

Source: "PATHIR MINI PROJECT: Wiping a hotel desk with a parallel gripper (in sim)", Johannis Clifford-Flower,
December 2026. The brief explicitly invites changes ("change anything you think is wrong"), and the owner asked
to take its wording and requirements lightly. This file records what we kept, changed, and dropped.

## Goal (as given)

In simulation, a single arm with a cheap parallel gripper holds a cloth and wipes a hotel desk clean the way a
5-star housekeeper would. Why: wiping is a big part of every room clean, most robot demos drag the cloth instead
of cleaning, and a parallel gripper keeps the robot cheap enough to pay back for hotels.

## Housekeeper standard vs. what we implement

| # | Housekeeper standard | Status | Notes |
|---|---|---|---|
| 1 | Fold cloth into quarters for a clean face | **Pre-folded** | Cloth starts folded (20x20 cm pad = 40x40 microfiber in quarters). Folding with one parallel gripper is its own research problem. |
| 2 | Lift items, wipe under, replace exactly | **Stretch (S1)** | Lamp and phone. Scripted lift, wipe, replace for rigid objects. |
| 3 | Overlapping S-shape, back to front | **Done** | Rows along the long axis, 25% overlap, back edge first. |
| 4 | Steady pressure, flat on surface | **Done** | Force loop targets 8 N; wiping only counts when the pad is within ~15 deg of flat. |
| 5 | Edges and corners last | **Done** | Perimeter pass after the S-sweep. |
| 6 | Turn cloth to a clean face when dirty | **Stretch (S2)** | Needs a dirt-load model (S3) to be meaningful. |

## Success criteria

| Brief | How we measure it | Where |
|---|---|---|
| 95%+ surface covered | `coverage`: fraction of 1 cm desk cells swept by the pad while pressing at >= 2 N and flat | `env.metrics()` |
| Dirt actually removed, not smeared | `dirt_removed`: fraction of dirt discs swept under a pressing, flat pad. Smearing is not modeled yet (S3) | `env.metrics()` |
| Contact force in a sensible range | `force_in_range`: fraction of in-contact steps with pad force in [2, 30] N. Also report `force_max` | `env.metrics()` |
| Under 60 s per desk | `time_s`; env horizon is 1200 steps at 20 Hz = 60 s | `env.metrics()` |
| Nothing knocked over (stretch) | Item displacement from start pose after replace | S1 |

**Success per episode** (used in eval): `dirt_removed >= 0.95` and `time_s <= 60`.

## Scope changes we made (and the one-line reason)

- **Rigid cloth, not deformable.** Grasped deformable cloth in MuJoCo is slow and unstable, and it adds nothing
  to the wiping result. (DESIGN D2)
- **Weld-on-grasp by default.** Friction grasp also works but drifts ~2 cm in the hand and gives noisier force.
  The brief is about wiping quality, not grasp robustness. (DESIGN D3)
- **Privileged force signal.** The force loop reads the simulated pad force. On hardware that is a wrist F/T
  sensor or motor current. (DESIGN D6)
- **Desk reach.** A fixed Panda cannot quite reach every corner of a 120 x 60 cm desk. We picked the best base
  position by measurement and report coverage honestly. (DESIGN D5)

## Timeline (from the brief, adjusted)

| When | Brief | Plan |
|---|---|---|
| Fri 11 Dec | Read, send questions, change what's wrong | Done: stack verified, baseline running. Questions drafted in `QUESTIONS_FOR_JOHANNIS.md` |
| Weekend 12 to 14 Dec | Scene + scripted baseline | Mostly done. Remaining: M1 coverage tuning, M2 record demos |
| Weekend 18 to 21 Dec | Learned policy, compare | M3 to M5 |
| After | Short video + half page | M6 |

## Out of scope (from the brief)

No hardware purchases, no bed making, no moving between rooms.
