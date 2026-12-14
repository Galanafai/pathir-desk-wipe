"""Final comparison video: 3 policies side by side on the same desk (seed 0), 3 room settings, 3x speed.

Uses high-resolution clips from results/video_hd/ (scripts/render_hd.sh) when they exist, otherwise falls back to the
96 px policy-camera clips from the main eval (blurry when enlarged; such panels are tagged in the video).
Labels come from the same run as the clip, so the number shown matches what you see.

    python scripts/make_video.py results results/final_video.mp4
"""

import json
import os
import sys

import cv2
import imageio
import numpy as np

R = sys.argv[1]  # results dir
OUT = sys.argv[2]
PW, PH = 480, 360  # panel size (4:3 crop of the square top-down view: robot + desk, floor below trimmed)
GAP = 24
W = 3 * PW + 4 * GAP  # 1536
TOP = 70
H = TOP + PH + 82  # 512
FPS = 20
SPEED = 3
FONT = cv2.FONT_HERSHEY_SIMPLEX
ROOMS = [
    ("random", "A new room: cloth moved a little, desk 2 cm lower"),
    ("random_cloth_left", os.environ.get("CLOTH_LEFT_TITLE", "Cloth on the robot's left (never in the demos)")),
    ("random_desk_074", "Desk 6 cm lower than normal (3 cm below any demo)"),
]
POLICIES = [
    ("privileged", "Script, perfect knowledge"),
    ("nominal", "Script, written for one room"),
    ("act", "Learned (ACT): cameras + touch"),
]


def text(img, s, x, y, scale=0.7, color=(235, 235, 235), thick=1, center=False):
    if center:
        (tw, _), _ = cv2.getTextSize(s, FONT, scale, thick)
        x = x - tw // 2
    cv2.putText(img, s, (x, y), FONT, scale, color, thick, cv2.LINE_AA)


def card(lines, seconds):
    f = np.full((H, W, 3), 24, np.uint8)
    y0 = H // 2 - 26 * len(lines)
    for i, (s, sc) in enumerate(lines):
        text(f, s, W // 2, y0 + i * 52, sc, center=True, thick=2 if i == 0 else 1)
    return [f] * int(seconds * FPS)


def clip(room, pol):
    """Frames (cropped 4:3, resized to the panel), the episode metrics for that clip, and whether it is HD."""
    hd_dir = f"{R}/video_hd/{room}/{pol}"
    if os.path.exists(f"{hd_dir}/seed0_hd.mp4"):
        path, ep_file, hd = f"{hd_dir}/seed0_hd.mp4", f"{hd_dir}/episodes.jsonl", True
    else:
        path, ep_file, hd = f"{R}/rooms/{room}/{pol}/seed0.mp4", f"{R}/rooms/{room}/{pol}/episodes.jsonl", False
    ep = json.loads(open(ep_file).read().splitlines()[0])
    assert ep["seed"] == 0, ep_file
    r = imageio.get_reader(path)
    out = []
    for i, fr in enumerate(r):
        if i % SPEED:
            continue
        sq = fr if hd else fr[:, :96]  # low-res files hold [top view | wrist view]
        sq = sq[: int(sq.shape[0] * 0.75)]  # keep robot + desk, drop the floor below the desk
        interp = cv2.INTER_AREA if sq.shape[1] >= PW else cv2.INTER_CUBIC
        out.append(cv2.resize(sq, (PW, PH), interpolation=interp))
    r.close()
    return out, ep, hd


video = []
video += card(
    [
        ("Wiping a hotel desk with a parallel gripper (sim)", 1.3),
        ("Same desk, three controllers", 0.9),
        ("Pathir mini project, Dec 2026", 0.75),
    ],
    3,
)
for room, desc in ROOMS:
    clips = [clip(room, pol) for pol, _ in POLICIES]
    video += card([(desc, 1.1), ("seed 0, played at 3x", 0.75)], 2)
    n = max(len(c[0]) for c in clips)
    for t in range(n):
        f = np.full((H, W, 3), 24, np.uint8)
        text(f, desc, W // 2, 46, 1.0, center=True, thick=2)
        for k, (frames, ep, hd) in enumerate(clips):
            x = GAP + k * (PW + GAP)
            f[TOP : TOP + PH, x : x + PW] = frames[min(t, len(frames) - 1)]
            text(f, POLICIES[k][1], x + PW // 2, TOP + PH + 32, 0.75, center=True)
            if not hd:
                text(f, "(policy camera, 96 px)", x + 8, TOP + 22, 0.5, (200, 200, 200))
            if t >= len(frames) - 1:
                score = f"dirt removed {ep['dirt_removed'] * 100:.0f}%"
                text(f, score, x + PW // 2, TOP + PH + 66, 0.75, (120, 220, 140), 2, center=True)
        text(f, f"{t * SPEED / FPS:4.0f} s", W - 96, 46, 0.7, (160, 160, 160))
        video.append(f)
    video += [video[-1]] * int(1.5 * FPS)  # hold the final scores


def n_desks(room, pol):
    return json.loads(open(f"{R}/rooms/{room}/{pol}/summary.json").read())["n"]


def dirt(room, pol):
    return json.loads(open(f"{R}/rooms/{room}/{pol}/summary.json").read())["dirt_removed"] * 100


video += card(
    [
        (f"New rooms like the demos, {n_desks('random', 'act')} desks: dirt removed", 1.05),
        (
            f"perfect-knowledge script {dirt('random', 'privileged'):.0f}%    one-room script "
            f"{dirt('random', 'nominal'):.0f}%    ACT {dirt('random', 'act'):.0f}%",
            0.85,
        ),
        (
            f"Cloth on the robot's left: ACT {dirt('random_cloth_left', 'act'):.0f}%.   Desk 6 cm lower: ACT "
            f"{dirt('random_desk_074', 'act'):.0f}%, one-room script {dirt('random_desk_074', 'nominal'):.0f}%",
            0.75,
        ),
    ],
    5,
)
w = imageio.get_writer(OUT, fps=FPS, codec="libx264", quality=None, ffmpeg_params=["-preset", "veryfast", "-crf", "20"])
for f in video:
    w.append_data(f)
w.close()
print("frames", len(video), "seconds", round(len(video) / FPS, 1), "size", f"{W}x{H}")
