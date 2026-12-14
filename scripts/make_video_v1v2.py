"""ACT v1 vs ACT v2 on the same desks: seed 0 in three rooms, 4x speed, with the 20-desk averages on screen.

Seed 0 was fixed for every video before any v2 result existed. All clips were rendered on the GPU box, where they
reproduce the eval runs; a CPU re-run of the same seed gives a different episode (the policy is sensitive to tiny
numeric differences), so don't mix CPU-rendered clips in. Rooms where v2 improved come first, then the rooms
where it did not. Each panel's end number comes from that clip's own run; the subtitles are the 20-desk averages.

    python scripts/make_video_v1v2.py results results/v2/v1_vs_v2.mp4
"""

import json
import sys

import cv2
import imageio
import numpy as np

R = sys.argv[1]
OUT = sys.argv[2]
PW, PH, GAP = 640, 480, 32
W = 2 * PW + 3 * GAP  # 1376
TOP = 128
H = TOP + PH + 80  # 688
FPS, SPEED = 20, 4
FONT = cv2.FONT_HERSHEY_SIMPLEX
GREEN, ORANGE, GREY = (120, 220, 140), (240, 170, 90), (170, 170, 170)

# room key, title, verdict, v1 clip dir, v2 clip dir
ROOMS = [
    (
        "random_cloth_left",
        "Cloth on the robot's left",
        "v2 better (v1 never saw this side)",
        f"{R}/video_hd/random_cloth_left/act",
        f"{R}/v2/video_hd/random_cloth_left/act",
    ),
    ("random", "A new room like the demos", "v2 not better", f"{R}/video_hd/random/act", f"{R}/v2/video_hd/random/act"),
    (
        "random_desk_074",
        "Desk 6 cm lower than normal (outside both models' demos)",
        "v2 worse",
        f"{R}/video_hd/random_desk_074/act",
        f"{R}/v2/video_hd/random_desk_074/act",
    ),
]


def summary(room, v):
    base = f"{R}/rooms" if v == 1 else f"{R}/v2/rooms"
    return json.load(open(f"{base}/{room}/act/summary.json"))


def text(img, s, x, y, scale=0.7, color=(235, 235, 235), thick=1, center=False):
    if center:
        (tw, _), _ = cv2.getTextSize(s, FONT, scale, thick)
        x = x - tw // 2
    cv2.putText(img, s, (x, y), FONT, scale, color, thick, cv2.LINE_AA)


def card(lines, seconds):
    f = np.full((H, W, 3), 24, np.uint8)
    y0 = H // 2 - 26 * len(lines)
    for i, (s, sc, col) in enumerate(lines):
        text(f, s, W // 2, y0 + i * 54, sc, col, 2 if i == 0 else 1, center=True)
    return [f] * int(seconds * FPS)


def clip(d):
    ep = json.loads(open(f"{d}/episodes.jsonl").read().splitlines()[0])
    assert ep["seed"] == 0, d
    r = imageio.get_reader(f"{d}/seed0_hd.mp4")
    out = []
    for i, fr in enumerate(r):
        if i % SPEED == 0:
            sq = fr[: int(fr.shape[0] * 0.75)]  # robot + desk, floor trimmed
            out.append(cv2.resize(sq, (PW, PH), interpolation=cv2.INTER_AREA))
    r.close()
    return out, ep


def pct(x):
    return f"{x * 100:.0f}%"


video = card(
    [
        ("Two learned policies on the same desks", 1.3, (235, 235, 235)),
        ("ACT v1: 148 demos, cloth on the right only, 40k training steps", 0.8, GREY),
        ("ACT v2: + sense of progress, cloth anywhere, 277 demos, 120k steps", 0.8, GREY),
        ("Seed 0 in every room (fixed before the results), played at 4x", 0.7, GREY),
    ],
    4,
)
for room, title, verdict, d1, d2 in ROOMS:
    s1, s2 = summary(room, 1), summary(room, 2)
    avg = (
        f"Average over {s1['n']} desks: dirt removed v1 {pct(s1['dirt_removed'])}, v2 {pct(s2['dirt_removed'])};"
        f"  success v1 {pct(s1['success'])}, v2 {pct(s2['success'])}"
    )
    col = GREEN if verdict.startswith("v2 better") else ORANGE
    video += card([(title, 1.1, (235, 235, 235)), (verdict, 0.9, col), (avg, 0.7, GREY)], 3)
    clips = [clip(d1), clip(d2)]
    n = max(len(c[0]) for c in clips)
    for t in range(n):
        f = np.full((H, W, 3), 24, np.uint8)
        text(f, title, W // 2, 40, 0.95, center=True, thick=2)
        text(f, avg, W // 2, 74, 0.62, GREY, center=True)
        text(f, verdict, W // 2, 108, 0.7, col, 2, center=True)
        for k, (frames, ep) in enumerate(clips):
            x = GAP + k * (PW + GAP)
            f[TOP : TOP + PH, x : x + PW] = frames[min(t, len(frames) - 1)]
            text(f, ["ACT v1", "ACT v2"][k], x + PW // 2, TOP + PH + 32, 0.85, center=True, thick=2)
            if t >= len(frames) - 1:
                s = f"this desk: dirt removed {pct(ep['dirt_removed'])}, streaked {ep['streak_frac'] * 100:.1f}%"
                text(f, s, x + PW // 2, TOP + PH + 64, 0.65, GREEN, 1, center=True)
        text(f, f"{t * SPEED / FPS:4.0f} s", W - 90, 40, 0.65, (160, 160, 160))
        video.append(f)
    video += [video[-1]] * int(2 * FPS)

noTE = json.load(open(f"{R}/v2/rooms/random/act_noTE/summary.json"))
r1, r2 = summary("random", 1), summary("random", 2)
video += card(
    [
        ("What v2 changed", 1.2, (235, 235, 235)),
        (
            f"Learned the left side: {pct(summary('random_cloth_left', 1)['dirt_removed'])} -> "
            f"{pct(summary('random_cloth_left', 2)['dirt_removed'])} of the dirt removed",
            0.8,
            GREEN,
        ),
        (
            f"Handles a higher desk: {pct(summary('random_desk_086', 1)['dirt_removed'])} -> "
            f"{pct(summary('random_desk_086', 2)['dirt_removed'])}",
            0.8,
            GREEN,
        ),
        (
            f"Streaks more: new rooms {r1['streak_frac'] * 100:.1f}% -> {r2['streak_frac'] * 100:.1f}% of the desk, "
            f"success {pct(r1['success'])} -> {pct(r2['success'])}",
            0.8,
            ORANGE,
        ),
        (
            f"Same v2 without action averaging: {noTE['streak_frac'] * 100:.1f}% streaked, "
            f"success {pct(noTE['success'])}",
            0.8,
            GREEN,
        ),
    ],
    6,
)
w = imageio.get_writer(OUT, fps=FPS, codec="libx264", quality=None, ffmpeg_params=["-preset", "veryfast", "-crf", "20"])
for f in video:
    w.append_data(f)
w.close()
print("frames", len(video), "seconds", round(len(video) / FPS, 1), "size", f"{W}x{H}")
