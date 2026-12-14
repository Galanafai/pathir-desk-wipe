# Desk wiping with a parallel gripper (sim)

Galanafai Windross, December 2026. Video: `results/final_video.mp4` (78 s; second model: `results/v2/final_video.mp4`). Numbers:
`results/comparison_rooms.md`, `results/v2/comparison_rooms.md`.

## What was hard, and what I'd do next (the half page)

**Reach.** A fixed arm barely covers a 1.2 m desk. The arm lagged 16 cm behind its target and cut every corner, and
when it did reach the far corners it got stuck at its joint limits. Standing closer did not help this arm. Corner
waits, a reach limit that shrinks on lower desks, and a force guard took coverage from 92% to 96%.

**Steady pressure.** Pressing to a fixed depth gave 40 to 360 N spikes. A force loop holds about 8 to 9 N, but
brief peaks around 75 N remain at corners.

**An honest comparison.** At first both the script and the learned policy read the cloth position straight from
the simulator, so "handles a moved cloth" meant nothing. Without that, the learned policy (ACT, cameras and touch
only) removes about three times as much dirt as a script written for one room (60% vs 21% in new rooms), but stays
well below a script with perfect knowledge (96%). It does not extrapolate: with the cloth on the side it never saw,
it reaches toward it and never grasps it. And half its runs fall short even in the default room, mostly by stopping
partway, because the rows look alike and one camera frame doesn't show how far along it is.

**What a second run showed.** I gave the policy a sense of progress, demos with the cloth anywhere left to right,
twice as many demos and three times the training steps. It now picks up a cloth on the left and removes 41% of the
dirt there (1% before), but it is not better overall: in new rooms it removes 57% (60% before), succeeds less often
and streaks more. Several things changed at once, so I can't say which one hurt.

**Next.** Change one thing at a time, starting with temporal ensembling (without it, success in new rooms was 30% vs
5%). Demos at desk heights 0.72 to 0.88 m. Add the clean-face turn, since a heavily soiled desk saturated the cloth
and left 42% of it streaked. Then the lamp and phone.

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
