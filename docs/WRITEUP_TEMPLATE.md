# Write-up template (half a page)

Fill from `results/comparison.md`. Every number must come from there. Plain sentences, no hype, no em dashes.

---

**Desk wiping with a parallel gripper (sim): results**

**Setup.** Panda arm with its stock parallel gripper in robosuite/MuJoCo. 120 x 60 cm desk, a folded cloth
modeled as a rigid 20 x 20 cm pad with a fold ridge the fingers pinch. Dirt is [N] discs per desk. A spot counts
as cleaned when the pad passes over it pressing at >= 2 N and flat. [One sentence on the weld grasp.]

**Policies.** (1) Scripted: back-to-front overlapping S-sweep, edges last, with a force loop holding ~8 N.
(2) ACT and (3) Diffusion Policy, trained on [K] demos from the scripted policy with noise injection, from a
top-down camera, a wrist camera, and robot state including contact force.

**Results (50 held-out desks).**

| | Scripted | ACT | Diffusion |
|---|---|---|---|
| Dirt removed | | | |
| Coverage | | | |
| Force in range | | | |
| Time per desk | | | |
| Success | | | |

[Two sentences: who won, by how much, and the robustness result.]

**What was hard.** [2 to 4 bullets. Candidates: reach of a fixed arm over a 1.2 m desk; keeping force steady
(fixed press depth gave 40 to 360 N spikes, a force loop fixed it); cloth slipping in a parallel grip under
lateral drag; whatever went wrong with training.]

**What I'd do next.** [2 to 4 bullets. Candidates: dirt-aware sweep; smear model and clean-face turning;
lifting the lamp and phone; deformable cloth only once the wiping logic is settled; a mobile base or rail for
full-desk reach; real F/T sensing.]

**Limitations.** Rigid cloth, idealized grasp, no smearing model, simulated force signal.
