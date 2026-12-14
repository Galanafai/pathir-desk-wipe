### nominal
| Metric | privileged | nominal | ACT v1 | ACT v2 |
|---|---|---|---|---|
| Dirt removed | 97.7% | 92.6% | 64.8% | 55.8% |
| Surface coverage | 95.6% | 90.2% | 62.1% | 54.5% |
| Desk left streaked | 0.13% | 0.38% | 2.59% | 2.45% |
| Time with force in range (while in contact) | 94.7% | 89.7% | 75.5% | 62.8% |
| Peak contact force (N) | 77 | 73 | 100 | 80 |
| Episodes reaching 95% clean | 80% | 80% | 45% | 30% |
| Time to 95% clean (s, median of those) | 28.7 | 29.3 | 29.2 | 31.1 |
| Episode length (s; learned policies always run 60) | 46.4 | 47.8 | 60.0 | 60.0 |
| Success rate (>=95% dirt, <=1% streaked, <=60 s) | 80% | 80% | 35% | 5% |

Episodes per column: 20, 20, 20, 20. Rooms: privileged=nominal; nominal=nominal; ACT v1=nominal; ACT v2=nominal

### random
| Metric | privileged | nominal | ACT v1 | ACT v2 | ACT v2 no ensembling |
|---|---|---|---|---|---|
| Dirt removed | 95.6% | 21.3% | 59.6% | 56.7% | 59.4% |
| Surface coverage | 94.0% | 19.3% | 56.8% | 55.1% | 55.4% |
| Desk left streaked | 0.59% | 1.15% | 2.78% | 5.06% | 1.56% |
| Time with force in range (while in contact) | 85.3% | 76.0% | 78.6% | 75.5% | 72.2% |
| Peak contact force (N) | 77 | 36 | 71 | 89 | 90 |
| Episodes reaching 95% clean | 65% | 10% | 35% | 30% | 40% |
| Time to 95% clean (s, median of those) | 27.2 | 29.9 | 26.0 | 29.1 | 27.9 |
| Episode length (s; learned policies always run 60) | 46.5 | 48.8 | 60.0 | 60.0 | 60.0 |
| Success rate (>=95% dirt, <=1% streaked, <=60 s) | 60% | 10% | 25% | 5% | 30% |

Episodes per column: 20, 20, 20, 20, 20. Rooms: privileged=random; nominal=random; ACT v1=random; ACT v2=random; ACT v2 no ensembling=random

### random_cloth_left
| Metric | privileged | nominal | ACT v1 | ACT v2 |
|---|---|---|---|---|
| Dirt removed | 94.1% | 9.4% | 0.6% | 40.9% |
| Surface coverage | 93.4% | 9.7% | 0.5% | 44.6% |
| Desk left streaked | 0.36% | 0.95% | 0.07% | 8.07% |
| Time with force in range (while in contact) | 86.9% | 80.6% | 5.0% | 84.9% |
| Peak contact force (N) | 74 | 23 | 2 | 75 |
| Episodes reaching 95% clean | 60% | 0% | 0% | 10% |
| Time to 95% clean (s, median of those) | 26.6 | n/a | n/a | 26.8 |
| Episode length (s; learned policies always run 60) | 46.5 | 48.8 | 60.0 | 60.0 |
| Success rate (>=95% dirt, <=1% streaked, <=60 s) | 55% | 0% | 0% | 5% |

Episodes per column: 20, 20, 20, 20. Rooms: privileged=random+cloth_left; nominal=random+cloth_left; ACT v1=random+cloth_left; ACT v2=random+cloth_left

### random_desk_074
| Metric | privileged | nominal | ACT v1 | ACT v2 |
|---|---|---|---|---|
| Dirt removed | 92.0% | 0.1% | 25.2% | 15.4% |
| Surface coverage | 90.7% | 0.3% | 23.5% | 13.8% |
| Desk left streaked | 0.14% | 0.00% | 3.48% | 3.63% |
| Time with force in range (while in contact) | 77.3% | 5.0% | 53.9% | 57.3% |
| Peak contact force (N) | 89 | 2 | 56 | 122 |
| Episodes reaching 95% clean | 50% | 0% | 10% | 5% |
| Time to 95% clean (s, median of those) | 26.3 | n/a | 35.9 | 28.4 |
| Episode length (s; learned policies always run 60) | 45.6 | 47.7 | 60.0 | 60.0 |
| Success rate (>=95% dirt, <=1% streaked, <=60 s) | 50% | 0% | 10% | 0% |

Episodes per column: 20, 20, 20, 20. Rooms: privileged=random+desk_074; nominal=random+desk_074; ACT v1=random+desk_074; ACT v2=random+desk_074

### random_desk_086
| Metric | privileged | nominal | ACT v1 | ACT v2 |
|---|---|---|---|---|
| Dirt removed | 94.2% | 24.0% | 38.8% | 66.4% |
| Surface coverage | 94.3% | 23.0% | 38.5% | 66.7% |
| Desk left streaked | 0.00% | 0.44% | 1.69% | 3.14% |
| Time with force in range (while in contact) | 89.7% | 26.7% | 70.7% | 90.9% |
| Peak contact force (N) | 81 | 185 | 88 | 88 |
| Episodes reaching 95% clean | 65% | 0% | 15% | 30% |
| Time to 95% clean (s, median of those) | 25.1 | n/a | 36.6 | 26.5 |
| Episode length (s; learned policies always run 60) | 42.4 | 53.2 | 60.0 | 60.0 |
| Success rate (>=95% dirt, <=1% streaked, <=60 s) | 65% | 0% | 5% | 10% |

Episodes per column: 20, 20, 20, 20. Rooms: privileged=random+desk_086; nominal=random+desk_086; ACT v1=random+desk_086; ACT v2=random+desk_086

