### nominal
| Metric | privileged | nominal | act |
|---|---|---|---|
| Dirt removed | 97.7% | 92.6% | 64.8% |
| Surface coverage | 95.6% | 90.2% | 62.1% |
| Desk left streaked | 0.13% | 0.38% | 2.59% |
| Time with force in range (while in contact) | 94.7% | 89.7% | 75.5% |
| Peak contact force (N) | 77 | 73 | 100 |
| Episodes reaching 95% clean | 80% | 80% | 45% |
| Time to 95% clean (s, median of those) | 28.7 | 29.3 | 29.2 |
| Episode length (s; learned policies always run 60) | 46.4 | 47.8 | 60.0 |
| Success rate (>=95% dirt, <=1% streaked, <=60 s) | 80% | 80% | 35% |

Episodes per column: 20, 20, 20. Rooms: privileged=nominal; nominal=nominal; act=nominal

### random
| Metric | privileged | nominal | act |
|---|---|---|---|
| Dirt removed | 95.6% | 21.3% | 59.6% |
| Surface coverage | 94.0% | 19.3% | 56.8% |
| Desk left streaked | 0.59% | 1.15% | 2.78% |
| Time with force in range (while in contact) | 85.3% | 76.0% | 78.6% |
| Peak contact force (N) | 77 | 36 | 71 |
| Episodes reaching 95% clean | 65% | 10% | 35% |
| Time to 95% clean (s, median of those) | 27.2 | 29.9 | 26.0 |
| Episode length (s; learned policies always run 60) | 46.5 | 48.8 | 60.0 |
| Success rate (>=95% dirt, <=1% streaked, <=60 s) | 60% | 10% | 25% |

Episodes per column: 20, 20, 20. Rooms: privileged=random; nominal=random; act=random

### random_cloth_left
| Metric | privileged | nominal | act |
|---|---|---|---|
| Dirt removed | 94.1% | 9.4% | 0.6% |
| Surface coverage | 93.4% | 9.7% | 0.5% |
| Desk left streaked | 0.36% | 0.95% | 0.07% |
| Time with force in range (while in contact) | 86.9% | 80.6% | 5.0% |
| Peak contact force (N) | 74 | 23 | 2 |
| Episodes reaching 95% clean | 60% | 0% | 0% |
| Time to 95% clean (s, median of those) | 26.6 | n/a | n/a |
| Episode length (s; learned policies always run 60) | 46.5 | 48.8 | 60.0 |
| Success rate (>=95% dirt, <=1% streaked, <=60 s) | 55% | 0% | 0% |

Episodes per column: 20, 20, 20. Rooms: privileged=random+cloth_left; nominal=random+cloth_left; act=random+cloth_left

### random_desk_074
| Metric | privileged | nominal | act |
|---|---|---|---|
| Dirt removed | 92.0% | 0.1% | 25.2% |
| Surface coverage | 90.7% | 0.3% | 23.5% |
| Desk left streaked | 0.14% | 0.00% | 3.48% |
| Time with force in range (while in contact) | 77.3% | 5.0% | 53.9% |
| Peak contact force (N) | 89 | 2 | 56 |
| Episodes reaching 95% clean | 50% | 0% | 10% |
| Time to 95% clean (s, median of those) | 26.3 | n/a | 35.9 |
| Episode length (s; learned policies always run 60) | 45.6 | 47.7 | 60.0 |
| Success rate (>=95% dirt, <=1% streaked, <=60 s) | 50% | 0% | 10% |

Episodes per column: 20, 20, 20. Rooms: privileged=random+desk_074; nominal=random+desk_074; act=random+desk_074

### random_desk_086
| Metric | privileged | nominal | act |
|---|---|---|---|
| Dirt removed | 94.2% | 24.0% | 38.8% |
| Surface coverage | 94.3% | 23.0% | 38.5% |
| Desk left streaked | 0.00% | 0.44% | 1.69% |
| Time with force in range (while in contact) | 89.7% | 26.7% | 70.7% |
| Peak contact force (N) | 81 | 185 | 88 |
| Episodes reaching 95% clean | 65% | 0% | 15% |
| Time to 95% clean (s, median of those) | 25.1 | n/a | 36.6 |
| Episode length (s; learned policies always run 60) | 42.4 | 53.2 | 60.0 |
| Success rate (>=95% dirt, <=1% streaked, <=60 s) | 65% | 0% | 5% |

Episodes per column: 20, 20, 20. Rooms: privileged=random+desk_086; nominal=random+desk_086; act=random+desk_086

