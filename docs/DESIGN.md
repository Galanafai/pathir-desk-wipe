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

**Update 2026-12-13 (Johannis):** the robot may stand closer to the desk; the cloth stays 20 x 20 cm. So base_x
is a free parameter again and M1 re-runs this table closer in (-0.42 to -0.34). The -0.40 failure must be
diagnosed from video before trusting any closer setting. Moving closer helps the back corners and hurts the
front edge (the arm folds badly near its own base), so the answer may also need the cloth spawn and the front
row's approach adjusted.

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
   To do in M3: a `perception: str = "privileged"` field on `WipeParams`, used only in `ScriptedWiper.reset()`.
3. **Demos come from the privileged script over randomized rooms** (wider cloth spawn region, desk height range),
   so the policy sees varied rooms and has to infer the room from its cameras.

Expected outcome: privileged script best everywhere (it cheats), nominal script fails as soon as the cloth moves
or the desk drops a few cm (it grasps at the wrong place or height), and the learned policy somewhere in between.
Where the learned policy lands between those two is the result Johannis asked for.

Measured 2026-12-13, privileged script, seed 3, desk top height sweep: grasp and wipe work from 0.74 to 0.86 m,
but force in range falls from ~96% (0.80 to 0.86) to ~75% (0.74 and 0.77). Lower desks are harder even with
perfect knowledge.

### D11. Streak model (spec, to build in M2)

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

## What the learned policy can and cannot be expected to do

The scripted sweep ignores where the dirt is, and so will a policy imitating it. Nominal rooms: expect the
privileged script to win. Shifted rooms (D10): that's where the learned policy can beat the nominal script.
A "dirt-aware" expert (skip clean rows) remains an optional extra.
