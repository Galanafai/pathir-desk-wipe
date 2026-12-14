# Questions and proposed changes for Johannis

**Status: sent and answered (2026-12-13). The answers are in `docs/BRIEF.md`, "Answers from Johannis".**
Kept below for the record; the sent version differed slightly.

---

Hi Johannis,

Read the brief and got the scene and a scripted baseline running in robosuite/MuJoCo with a Panda and its
parallel gripper. A few questions and some changes I'd like to make:

**Changes I'm proposing**
1. The cloth starts already folded into quarters, and I'm modeling it as a rigid pad with a fold ridge the
   gripper pinches. Folding with one parallel gripper is its own project, and deformable cloth in sim adds a
   lot of tuning without changing how well the desk gets wiped.
2. Once the gripper closes on the cloth, I lock the grasp in sim. A friction-only grasp also works but the
   cloth shifts about 2 cm in the hand. I can show both.
3. "Turn to a clean face" and "lift items and replace them" go to stretch goals after the learned-policy
   comparison.
4. A fixed arm can't quite reach every corner of a 120 x 60 cm desk. Right now coverage is about 92% with the
   rest of the metrics on target. I'm working on closing that, but I may report it as a reach limit.

**Questions**
1. What contact force range do housekeepers actually use when wiping a desk? I'm using 2 to 30 N with about
   8 N as the target. Is there a number you'd go by?
2. For "dirt removed, not smeared": is the main failure you see dragging dirt across the surface, or leaving
   streaks? It changes what I'd model next.
3. Do 5-star housekeepers wipe the desk dry, damp, or with a spray? Mainly matters for friction.
4. Any reference videos of the S-pattern you mentioned would help me check the stroke spacing and speed.

Thanks,
Galanafai
