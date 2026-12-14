# Design

## System overview

```
                 +-------------------------------+
                 |  DeskWipe (robosuite env)     |
                 |  Panda + PandaGripper (OSC)   |
                 |  desk 0.6 x 1.2 m, top z=0.80 |
                 |  cloth pad (rigid, 20x20 cm)  |
                 |  dirt discs (visual only)     |
                 |  wipe rule + metrics          |
                 +---------------+---------------+
                                 | obs dict / 7-D action
             +-------------------+--------------------+
             |                                        |
   ScriptedWiper (expert)                   Learned policy (ACT / Diffusion)
   waypoints + force loop                   LeRobot checkpoint
             |                                        ^
             v                                        |
   record_demos.py --(lerobot_io)--> LeRobotDataset --> lerobot-train
             |                                        |
             +------------> eval_policy.py <----------+
                             seeds 0-49, metrics, mp4
                                     |
                               compare.py -> table
```

Everything runs headless (`MUJOCO_GL=egl`). The scripted policy needs no rendering. Rendering is only turned on
for recording demos, evaluating learned policies, and saving videos.

## Decisions

### D1. Custom robosuite env, not a subclass of robosuite `Wipe`

robosuite's `Wipe` is close to the brief (dirt markers that disappear, force penalties), but:
- its `__init__` asserts `gripper_types == "WipingGripper"`, so it cannot hold a cloth with a parallel gripper;
- its "wiped" test uses 4 corner geoms on that tool;
- its dirt is a narrow line, not spread over a desk;
- it rebuilds 100 marker bodies on every hard reset.

We copied the pattern instead: `DeskWipe(ManipulationEnv)` with a `TableArena`, a cloth object with 4
bottom-corner sites, visual-only dirt discs whose positions are re-sampled in place at reset (`hard_reset=False`,
fast), and the same "inside the tool footprint while pressing" rule. About 300 lines.

### D2. Rigid folded cloth with a fold ridge

The cloth is a rigid 20 x 20 x 1.2 cm pad (a 40 x 40 cm microfiber folded in quarters) with a 10 x 1.8 x 3 cm
ridge on top, standing in for the folded edge a person pinches. Pad friction 0.3 (slides under pressure),
ridge friction 2.0 (holds in the fingers).

Rejected: MuJoCo flex/composite cloth. A grasped deformable needs small timesteps and careful contact tuning,
and the brief scores wiping, not cloth dynamics. A rigid pad also makes the footprint, and therefore coverage,
exact.

### D3. Weld-on-grasp (default), friction grasp available

When the gripper command is positive and **both** fingers touch the ridge, a MuJoCo `weld` equality
constraint is activated with the current hand-to-cloth relative pose. A negative gripper command releases it.

Measured (seed 1, same script, before the pad grew to 20 cm):

| Grasp | Dirt removed | Force in range | Grip drift during wipe |
|---|---|---|---|
| Weld | 96.7% | 96.5% | 0.2 to 0.3 cm |
| Friction only | 97.3% | 94.5% | 1.7 to 2.4 cm |

Both work. The weld gives steadier force and a consistent expert, which matters for clean demos. Set
`task_config={"weld_grasp": False}` to show the friction-only result in the write-up if wanted.

Implementation notes: the weld's `eq_data` layout is `[anchor(3), relpos(3), relquat(4), torquescale]`. We set
anchor = 0, relpos = R_hand^T (p_cloth - p_hand), relquat = q_hand^-1 * q_cloth. Verified: the cloth does not
jump when the weld engages.

### D4. Action space: OSC_POSE deltas from robosuite's BASIC composite controller

7-D in [-1, 1]. Scales: 0.05 m and 0.5 rad per unit, in the robot base frame (axes equal world axes here).
`control.pose_action()` converts a world-frame target pose into this action with a proportional rule and
clipping. Kept stock so the learned policy and the expert share one action space, and so the controller's
impedance keeps contact compliant.

### D5. Robot base at x = -0.44

A fixed Panda cannot reach every point of a 1.2 m wide desk. Measured with the full scripted baseline,
2 seeds each, 20 x 20 cm pad:

| base_x | Dirt removed | Coverage | Force in range | Peak force | Notes |
|---|---|---|---|---|---|
| -0.46 (robosuite default) | 92% | 86% | 65% | 190 N | back corners at full extension, pad tilts and digs in |
| **-0.44** | **95%** | **92%** | **94%** | 81 N | chosen |
| -0.40 | 21% | 31% | n/a | | one of two seeds failed badly; cause NOT diagnosed (earlier docs guessed "grasp near the base"; unverified) |

Uncovered area is a thin strip at the far +y side and the front edge near the robot.

**Update 2026-12-13 (Johannis):** the robot may stand closer to the desk; the cloth stays 20 x 20 cm.

**M1 result: the base stays at -0.44.** Standing closer was tested and does not help this arm:
- At -0.40 the grasp is fine. The failure is a joint-limit trap on the first back row: shoulder (q2) at +1.76,
  elbow (q4) straight at -0.07, eef stuck ~30 cm off target for the rest of the episode. Close to its base the
  Panda (base 11 cm above the desk) cannot get the hand low enough without exceeding q2's limit.
- Lowering the whole robot 10 cm (`robot_base_dz = -0.10`) fixes that trap at -0.40 (97% dirt) but coverage
  falls to 86 to 89% because the front edge near the base gets worse, peaks reach 132 to 197 N, and the same
  lowering at -0.44 fails (33% coverage). Fragile in both directions.
- Moving the base was the wrong lever. The coverage gap was mostly a tracking problem; see D12.

Also found: robosuite's stock pedestal geometry already overlaps the desk front edge by 2 cm at -0.44 (6 cm at
-0.40). No physical effect (fixed bodies never collide in MuJoCo), but it is visible in renders. A real robot
standing this close would need its arm on a forward bracket. Treat the pedestal as a placeholder.

### D6. Pressure: a force loop on top of OSC, using simulated pad force

A fixed "press N mm below the surface" target gave 40 to 360 N spikes and pushed the cloth through the grip.
The scripted expert instead integrates `z_cmd += 0.0004 * (pad_force - 8.0)` each step during sweeping, clipped
to [touch - 3 cm, touch + 1 cm]. Result: median 8.2 N against an 8 N target.

`pad_force` is privileged (summed contact normal force from the sim). On hardware this would be a wrist F/T
sensor or motor current. It is also in the policy's observation (`observation.state[9]`, the last entry), which is fair for the
same reason.

### D7. Learned policy outputs pose deltas, never forces

The learned policy imitates the expert's 7-D action, including the z component the force loop produced. The
pad force is in its observation, so it can learn the correction. We do not ask the network to output force or
stiffness: that makes BC unstable and is not needed to meet the brief.

### D8. Demos: scripted expert with DART noise

`record_demos.py` executes `action + noise` on x and y for half of the episodes, but records the clean expert
action. The policy then sees off-nominal states labeled with recoveries. Noise on z was removed after it caused
160 N spikes. Episodes where the expert itself removes < 85% of dirt are dropped.

### D9. Observations

`observation.state` (10): eef pos (3), eef quat (4), gripper finger qpos (2), pad force (1).
No cloth pose and no desk height (removed 2026-12-13, see D10).
Images: `deskview` (top-down camera fixed in the world at z = 2.05, over the desk centre, fovy 55) and
`robot0_eye_in_hand`,
both 96 x 96. The top-down view is what lets the policy see remaining dirt. Without it, BC can only replay the
average sweep and the comparison means little.

Observed in recorded video: once the cloth is held, the wrist camera sees mostly the blue cloth. It may add
little. If training is slow, try dropping it (remove it from `CAMERAS` in lerobot_io.py and re-record) and
compare on 10 seeds before deciding.

### D10. Privileged vs. nominal script, and no ground truth for the learned policy (2026-12-13)

Johannis wants the learned policy tested on what a script can't handle: the cloth in a different spot, a
different desk height. The original setup made that test meaningless:
- `ScriptedWiper.reset()` reads the cloth pose (`env.cloth_grasp_pos()`, `env.cloth_yaw()`) straight from the
  sim, so it "handles" any cloth position for free.
- The learned policy's state included the cloth position (3 numbers of ground truth).

Changes:
1. **Learned policy: no ground truth.** `observation.state` no longer has cloth pose. The top-down camera is
   fixed in the world, not attached to the desk, so desk height shows up in the image (and in contact force).
   Done in code 2026-12-13.
2. **Scripted baseline reported twice:**
   - `privileged`: reads the true cloth pose and desk height. An upper bound, as if perception were perfect.
   - `nominal`: assumes the cloth is at the centre of the nominal spawn region with yaw 0 and the desk top at
     0.80. It still uses the force loop (touch sensing is legitimate). This is "a script written for one room".
   Built in M3: `WipeParams.perception = "privileged" | "nominal"`, used only in `ScriptedWiper.reset()`.
3. **Demos come from the privileged script over randomized rooms** (wider cloth spawn region, desk height range),
   so the policy sees varied rooms and has to infer the room from its cameras.

Expected outcome: privileged script best everywhere (it cheats), nominal script fails as soon as the cloth moves
or the desk drops a few cm (it grasps at the wrong place or height), and the learned policy somewhere in between.
Where the learned policy lands between those two is the result Johannis asked for.

**Measured in M3 (seeds 0 to 9, rooms from `deskwipe/rooms.py`):**

| Room | Privileged: dirt / success | Nominal: dirt / success |
|---|---|---|
| Nominal room | 97.1% / 70% | 97.1% / 80% |
| Random rooms (demo distribution) | 96.1% / 50% | 30.7% / 20% |
| Cloth on the robot's left (OOD) | 96.2% / 60% | 10.9% / 0% |
| Desk 0.74 m (OOD) | 93.3% / 50% | 0.0% / 0% |
| Desk 0.86 m (OOD) | 93.7% / 60% | 34.2% / 0% |

The nominal script works only when the room matches its assumptions; it grasps air when the cloth moves and never
reaches a desk 6 cm lower. The privileged script stays at 93 to 97% dirt everywhere, so every variant is fair.
Success rates are lower than dirt suggests because success needs >= 95% dirt AND <= 1% streaks on every episode.
Force in range falls on low desks for the privileged script too (76.7% at 0.74 m), so report it.

Making the privileged script hold up in random rooms needed one fix: the reach limit is desk-height aware (D12).

Earlier single-seed sweep (2026-12-13, before M1), privileged script, seed 3, desk top height sweep: grasp and wipe work from 0.74 to 0.86 m,
but force in range falls from ~96% (0.80 to 0.86) to ~75% (0.74 and 0.77). Lower desks are harder even with
perfect knowledge.

### D12. Sweep tracking: corner gating, reach limit, force guard (M1, 2026-12-13)

Measured on the original baseline (seed 1): the eef lagged a **median 16 cm** (max 39 cm) behind the moving
sweep target, because OSC in contact cannot follow a 0.30 m/s carrot. It cut every corner by up to 14 cm, which
is where most of the missing coverage was. When the lag is removed and the eef really reaches the back corner
on the robot's left (+y), it falls into the q2/q4 joint-limit trap from D5. The 92% baseline only worked
because the lag kept it out of that corner.

What fixed it (all in `WipeParams`):
1. **Corner gating** (`corner_tol = 0.05`, `corner_max_wait = 20`): the target runs ahead freely on straight
   lines but waits at each corner until the eef is within 5 cm, for at most 1 s.
2. **Reach limit** (`max_reach = 0.77`): sweep targets farther than 0.77 m (horizontal) from the base are pulled
   in radially. 0.80 still traps. 0.74 and 0.77 both work; 0.77 covers more.
3. **Force guard** (`force_guard = 60`): above 60 N during the sweep, stop pushing sideways for that step and lift
   1 cm. Releases jams at the front corner on the robot's right (pressing at ~100 N with the wrist near its
   q6 limit) without firing on ordinary bumps.

Tried and rejected (each measured on 2 to 3 seeds):
| Change | Result |
|---|---|
| Gate every point (wait whenever lag > 4 cm) | lag 4 cm, but too slow: 40% coverage at the 60 s limit |
| Corner gating with 3 cm tolerance | friction leaves a steady 3.5 cm offset, so it never passes: same as above |
| Slower sweep (0.20 m/s) or corner gating without a reach limit | 70% coverage: eef now reaches the far +y corner and traps |
| xy gain x2 while sweeping | drives the arm into the trap harder; eef ends 8 cm past the desk edge |
| Nullspace posture = folded wiping pose, or a mid-desk wiping pose (at -0.40) | no change to the trap |
| Hand yaw follows the arm's azimuth (pad is square) | front-right jam unchanged; force in range 89% |
| Nullspace anchor = centre-of-desk wiping posture (at -0.44) | force in range 79% |
| Force guard at 35 N | fires on ordinary bumps; force in range 89% |

**Result (seeds 0 to 19, `make baseline SEEDS=0-19`):** coverage 95.4% (worst 94.7%), dirt 97.3% (worst 86.7%),
force in range 92.7% (worst 88.1%), time 46.5 s (max 48.8 s), success 16/20. Before: coverage 91.8%, force in
range 95.6%, ~40 s (8 seeds). So coverage was bought with ~3 points of force-in-range and ~6 s.

**Desk-height-aware reach (M3):** `max_reach = 0.77` was measured on a 0.80 m desk. On a 0.778 m desk the arm
trapped again (seed 3, 39% dirt). The limit now shrinks with a constant shoulder-to-hand distance:
`r3 = hypot(0.77, shoulder_z - ref_touch_z)`, `r_h = min(0.77, sqrt(r3^2 - (shoulder_z - touch_z)^2))`, giving
0.735 m at a 0.74 desk. Letting it grow above 0.77 on higher desks trapped (0.86 m desk: 58.6% dirt), hence the min.
Only the privileged script knows the real desk height; the nominal script keeps 0.77.

**Still open:** peak force. Median per-episode peak is 85 N, and no seed stays under 40 N. The peaks are short
transients at corners and row turns (one or a few steps), plus the front-right jam, now capped by the guard.
Streaks (D11) will show whether these matter; light contact is the streak cause, not brief high force.

### D11. Streak model (built in M2, 2026-12-13)

Johannis: the failure that matters is **streaks left behind**, more than dirt being dragged. Today dirt simply
vanishes under a pressing, flat pad, so there is no way to fail cleanly. Minimal model:

- **Cloth load.** The active pad face has a dirt load `L`, starting at 0. Each dirt disc wiped adds 1.
- **Streak sources** (checked every control step while the pad touches the desk, force > 0.5 N):
  1. *Light or uneven contact:* 0.5 N <= force < `wipe_force_min` (2 N), or pad tilted past the flat limit.
     Dirt under the pad is not removed, and the cells under the pad's trailing edge become streaked.
  2. *Saturated cloth:* `L > load_cap`. Wiping still removes dirt, but the trailing-edge cells become streaked.
- **Removing streaks.** A later pass with good contact (force >= 2 N, flat, `L <= load_cap`) clears streaked cells
  under the pad. Same rule as dirt.
- **Trailing edge** = the strip of the footprint along the edge opposite the pad's velocity, about 2 cm wide.
- **Metric:** `streak_frac` = streaked cells / all cells at episode end. Proposed success add-on:
  `streak_frac <= 0.01`.
- **Rendering for video:** a fixed pool of thin, low-alpha visual boxes (for example 300) placed on streaked cells,
  recycled. Visual only, no collision. Same pattern as the dirt discs.
- **Parameters to start:** `load_cap = 200` (above the 150-disc nominal dirt, so the clean-face turn (S2) stays
  optional on nominal desks; the heavy-dirt variant then exceeds it, which is a fair stress test), trailing strip
  2 cm, light-contact floor 0.5 N.

This makes the force loop matter for a second reason (light contact leaves streaks) and gives clean-face turning
(S2) a real purpose later. Keep it simple: no fluid model, no partial dirt transfer.

**Implemented as specified** (`env._update_wipe`, `_update_streaks`, config keys `streaks`, `streak_contact_min`,
`load_cap`, `trailing_width`, `streak_min_speed`, `n_streak_vis`). Pad velocity comes from the footprint centre
between control steps; under 1 mm per step counts as not moving (no streak). Rendering spreads the 300 markers
evenly over all streaked cells, so the picture shows where streaks are even when thousands of cells are streaked.

**Measured:**
- Nominal desks (150 discs): the cloth picks up 134 to 150 discs, under the 200 cap. Baseline `streak_frac` is
  0.13% on seeds 0 to 19 (0 on most seeds).
- Heavy dirt (300 discs, seed 0): load 296, **41.7% of the desk streaked**, while dirt removed is still 98.7%. The
  dirt metric alone would call this a success. This is the case Johannis described.
- Light-contact streaks are rare in practice. The rigid pad's contact is close to on/off: even at the 8 N target,
  at least 10% of sweep steps have no contact and 10% are above 22 N. With a 1.5 N target the pad mostly hovers
  (median 0 N), so it almost never sits in the 0.5 to 2 N light band. Missing contact shows up as dirt left
  behind instead. If light-contact streaks matter for the write-up, a softer pad contact (solref/solimp) is the lever.

## What the learned policy can and cannot be expected to do

The scripted sweep ignores where the dirt is, and so will a policy imitating it. Nominal rooms: expect the
privileged script to win. Shifted rooms (D10): that's where the learned policy can beat the nominal script.
A "dirt-aware" expert (skip clean rows) remains an optional extra.

**What actually happened (2026-12-14, docs/WRITEUP.md):** ACT landed about halfway between the two scripts in new
rooms like the demos (60% dirt vs 21% and 96%), failed completely on the cloth's unseen side, and degraded outside
the demo desk heights. Its main in-distribution failure is losing its place in the sweep, which points to giving it
progress information or splitting the task into skills.

### D13. ACT v2: what changes and why (2026-12-14)

v1 results (docs/WRITEUP.md): 60% dirt in new rooms vs 21% for the one-room script and 96% for the
perfect-knowledge script; 1% with the cloth on the unseen side; in seen rooms many runs stop partway. Each v2
change targets one observed failure and is backed by a source or by the code:

| Change | Failure it targets | Evidence |
|---|---|---|
| Progress inputs in the state: elapsed time, pressed fraction overall and in 8 regions (10 numbers; state 10 -> 20) | Loses its place in the long, repetitive sweep; stops partway | Long-horizon imitation work names this "visual aliasing": policies without history lose track of progress and stop early; stage/progress conditioning fixes it (StageACT arXiv 2509.13200, DSSP arXiv 2605.14598, PALM arXiv 2601.07060) |
| Demos with the cloth anywhere left to right (`rooms.py` "wide"; spawns >= 28 cm from the base, where the expert can grasp) | Never grasps a cloth on the unseen side | LeRobot's SmolVLA guide: have enough demonstrations per variation (huggingface.co/docs/lerobot/smolvla). Measured: expert fails at 24 cm from the base, works at 28 cm |
| Demos keep recording after the script finishes, holding still | v1 ran 60 s but demos ended at ~47 s; behaviour after that was undefined | v1 videos |
| 300 demos, 120k steps (v1: 148 demos, 40k steps, ~9 passes) | Pauses mid-episode, rough motion | ACT repo: "if your ACT policy is jerky or pauses in the middle of an episode, just train for longer" (github.com/tonyzhao/act README) |
| Temporal ensembling at eval, coefficient 0.01 (n_action_steps 1) | Rough, inconsistent motion; streaks | ACT paper (arXiv 2304.13705); CogACT ablation (arXiv 2411.19650): average success 50.7 -> 58.9 with temporal ensembling. LeRobot 0.7.1 supports it at load time (checked) |
| Checkpoint picked on validation seeds 50-59 | v1 used the last checkpoint unchecked | EVAL.md protocol |

Why the progress inputs are fair (D10 still holds): they come from the robot's own clock, its own kinematics and
its force sensor (where it has pressed so far), which a real robot has. They contain no dirt, no cloth pose and no
desk height. They are coarse on purpose: LeRobot normalizes state as (x - mean) / (std + 1e-8), so a feature that
never varies in the demos would explode at eval; every region gets pressed in every demo, so their std is healthy.

Not chosen: SmolVLA (450M, ~4 h per 20k steps on an A100 per LeRobot docs, slower on a 3090, and still no progress
signal); Diffusion Policy (no progress signal either; more compute); image augmentation (no evidence it targets
these failures).

What stays the same so v1 and v2 compare like for like: eval rooms, eval seeds, metrics, scripted columns.
"cloth_left" is out of distribution for v1 but inside v2's demo range; tables and video say so.
