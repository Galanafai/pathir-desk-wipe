"""Final comparison video: 3 policies side by side, same desk (seed 0), 3 room settings, 3x speed."""

import json
import sys

import cv2
import imageio
import numpy as np

R = sys.argv[1]  # results dir
OUT = sys.argv[2]
W, H = 960, 432
PANEL = 296
FPS = 20
SPEED = 3
FONT = cv2.FONT_HERSHEY_SIMPLEX
ROOMS = [
    ("random", "A new room: cloth moved a little, desk 2 cm lower"),
    ("random_cloth_left", "Cloth on the robot's left (never in the demos)"),
    ("random_desk_074", "Desk 6 cm lower than normal (3 cm below any demo)"),
]
POLICIES = [
    ("privileged", "Script, perfect knowledge"),
    ("nominal", "Script, written for one room"),
    ("act", "Learned (ACT): cameras + touch"),
]


def text(img, s, x, y, scale=0.6, color=(235, 235, 235), thick=1, center=False):
    if center:
        (tw, _), _ = cv2.getTextSize(s, FONT, scale, thick)
        x = x - tw // 2
    cv2.putText(img, s, (x, y), FONT, scale, color, thick, cv2.LINE_AA)


def card(lines, seconds):
    f = np.full((H, W, 3), 24, np.uint8)
    y0 = H // 2 - 22 * len(lines)
    for i, (s, sc) in enumerate(lines):
        text(f, s, W // 2, y0 + i * 44, sc, center=True, thick=2 if i == 0 else 1)
    return [f] * int(seconds * FPS)


def frames(path):
    r = imageio.get_reader(path)
    out = [fr[:, :96] for i, fr in enumerate(r) if i % SPEED == 0]  # left half = top-down desk camera
    r.close()
    return out


video = []
video += card(
    [
        ("Wiping a hotel desk with a parallel gripper (sim)", 0.9),
        ("Same desk, three controllers", 0.65),
        ("Pathir mini project, Dec 2026", 0.55),
    ],
    3,
)
for room, desc in ROOMS:
    clips, labels = [], []
    for pol, name in POLICIES:
        ep = json.loads(open(f"{R}/rooms/{room}/{pol}/episodes.jsonl").read().splitlines()[0])
        clips.append(frames(f"{R}/rooms/{room}/{pol}/seed0.mp4"))
        labels.append((name, f"dirt removed {ep['dirt_removed'] * 100:.0f}%"))
    video += card([(desc, 0.8), ("seed 0, played at 3x", 0.55)], 2)
    n = max(len(c) for c in clips)
    for t in range(n):
        f = np.full((H, W, 3), 24, np.uint8)
        text(f, desc, W // 2, 34, 0.7, center=True, thick=2)
        for k, c in enumerate(clips):
            im = c[min(t, len(c) - 1)]
            im = cv2.resize(im, (PANEL, PANEL), interpolation=cv2.INTER_LINEAR)
            x = 18 + k * (PANEL + 18)
            f[56 : 56 + PANEL, x : x + PANEL] = im
            text(f, labels[k][0], x + PANEL // 2, 56 + PANEL + 26, 0.55, center=True)
            if t >= n - 1 or t >= len(c) - 1:
                text(f, labels[k][1], x + PANEL // 2, 56 + PANEL + 50, 0.55, (120, 220, 140), center=True)
        text(f, f"{t * SPEED / FPS:4.0f} s", W - 70, 34, 0.5, (160, 160, 160))
        video.append(f)
    video += [video[-1]] * int(1.5 * FPS)  # hold the final scores
video += card(
    [
        ("Random new rooms, 20 desks: dirt removed", 0.75),
        ("perfect-knowledge script 96%   one-room script 21%   ACT 60%", 0.6),
        ("Cloth on the unseen side: ACT 1%. Desk 6 cm lower: ACT 25%, one-room script 0%", 0.55),
    ],
    5,
)
# End card numbers above are typed in from results/comparison_rooms.md (2026-12-14 run); update them with new results.
w = imageio.get_writer(OUT, fps=FPS, codec="libx264", quality=None, ffmpeg_params=["-preset", "veryfast", "-crf", "23"])
for f in video:
    w.append_data(f)
w.close()
print("frames", len(video), "seconds", round(len(video) / FPS, 1))
