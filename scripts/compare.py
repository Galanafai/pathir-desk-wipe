"""Build the comparison table (markdown) and a force-trace plot from results/*/summary.json.

Usage:
    python scripts/compare.py results/scripted results/act results/diffusion > results/comparison.md
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROWS = [
    ("dirt_removed", "Dirt removed", "{:.1%}"),
    ("coverage", "Surface coverage", "{:.1%}"),
    ("streak_frac", "Desk left streaked", "{:.2%}"),
    ("force_in_range", "Time with force in range (while in contact)", "{:.1%}"),
    ("force_max", "Peak contact force (N)", "{:.0f}"),
    ("reached_95", "Episodes reaching 95% clean", "{:.0%}"),
    ("t95_s", "Time to 95% clean (s, median of those)", "{:.1f}"),
    ("time_s", "Episode length (s; learned policies always run 60)", "{:.1f}"),
    ("success", "Success rate (>=95% dirt, <=1% streaked, <=60 s)", "{:.0%}"),
]


def main(dirs: list[str]):
    sums = []
    for d in dirs:
        s = json.loads((Path(d) / "summary.json").read_text())
        s["_name"] = Path(d).name
        sums.append(s)
    print("| Metric | " + " | ".join(s["_name"] for s in sums) + " |")
    print("|---|" + "---|" * len(sums))
    for key, label, fmt in ROWS:
        print(f"| {label} | " + " | ".join("n/a" if s.get(key) is None else fmt.format(s[key]) for s in sums) + " |")
    print(
        f"\nEpisodes per column: {', '.join(str(s['n']) for s in sums)}. Rooms: "
        + "; ".join(f"{s['_name']}={s.get('rooms', 'nominal')}" for s in sums)
    )


if __name__ == "__main__":
    main(sys.argv[1:])
