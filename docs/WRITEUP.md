# Desk wiping with a parallel gripper (sim)

Galanafai Windross, December 2026. Video: `results/final_video.mp4` (78 s; second model: `results/v2/final_video.mp4`; the two models side by side: `results/v2/v1_vs_v2.mp4`). Numbers:
`results/comparison_rooms.md`, `results/v2/comparison_rooms.md`.

## What was hard, and what I'd do next (the half page)

**Reach and pressure.** A fixed arm barely covers a 1.2 m desk: it cut corners and got stuck at joint limits in the
far ones. Corner waits, a reach limit and a force guard took coverage from 92% to 96%. Pressing to a fixed depth gave
40 to 360 N spikes; a force loop holds about 8 N, with brief corner peaks near 75 N.

**An honest comparison.** With the true cloth position hidden from it, the first learned policy (ACT, cameras and touch
only) removes about three times as much dirt in new rooms as a script written for one room (60% vs 21%), but far less
than a script with perfect knowledge (96%). With the cloth on a side it never saw, it reaches toward it and never
grasps it. Even in the default room most runs fall short, mostly by stopping partway: the rows look alike and one
camera frame doesn't show how far along it is.

**What a second run showed.** v2 added a sense of progress, demos with the cloth anywhere, twice the demos and
three times the training. It now picks up a cloth on the left (41% of the dirt
removed there, 1% before). Elsewhere it is not better: in new rooms it reaches 95% clean about as often as v1 (30% vs
35% of runs) but leaves more streaks, so success fell from 25% to 5%. Turning off temporal ensembling on the same
model cut streaks from 5.1% to 1.6% and raised success to 30%. The other changes went in together, so their effects are mixed.

**Next.** Change one thing at a time, starting with ensembling off. Pick checkpoints on more than 10 validation
desks (the chosen one scored 30% there and 5% on the test desks). Demos at desk heights 0.72 to 0.88 m. Add the
clean-face turn, since a heavily soiled desk saturated the cloth and left 42% of it streaked. Then the lamp and phone.

## Results summary

A Panda with its stock parallel gripper (robosuite/MuJoCo) wipes a 120 x 60 cm desk with 150 dirt spots, using a
rigid 20 x 20 cm folded-cloth pad with a locked grasp. Success: 95% of the dirt removed within 60 s and at most 1% of
the desk streaked. ACT was trained on 148 demos from the perfect-knowledge script in randomized rooms (cloth position
and angle, desk 0.77 to 0.83 m), with noise during recording so it saw recoveries.

Dirt removed / success rate, 20 desks per row, same desks for every policy:

| Room | Script, perfect knowledge | Script, one room | ACT v1 | ACT v2 |
|---|---|---|---|---|
| Default room | 98% / 80% | 93% / 80% | 65% / 35% | 56% / 5% |
| New rooms like the demos | 96% / 60% | 21% / 10% | 60% / 25% | 57% / 5% |
| Desk 6 cm higher (outside demos) | 94% / 65% | 24% / 0% | 39% / 5% | 66% / 10% |
| Desk 6 cm lower (outside demos) | 92% / 50% | 0% / 0% | 25% / 10% | 15% / 0% |
| Cloth on the robot's left (in v2's demos only) | 94% / 55% | 9% / 0% | 1% / 0% | 41% / 5% |

ACT v2 adds progress inputs (elapsed time and how much of each desk region has been pressed), 277 demos with the
cloth anywhere left to right, 120k steps (v1: 40k) and temporal ensembling. The checkpoint was chosen on separate
validation desks. In new rooms without ensembling, v2 gives 59% / 30% and streaks 1.6% (5.1% with it).

ACT v1 also streaks more (1.7 to 3.5% of the desk where it wipes, versus under 0.6% for the perfect-knowledge script).
When v1 reaches 95% clean in the default and demo-like rooms, it is as fast as the script (about 26 to 29 s).

**Limitations.** Rigid cloth, locked grasp, simulated force sensing, dirt as discs, a simple streak model, one
untuned training run per model, 20 desks per cell (a few points is noise). The v1 and v2 training loss curves were not captured.
