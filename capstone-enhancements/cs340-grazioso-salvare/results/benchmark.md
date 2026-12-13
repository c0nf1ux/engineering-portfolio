# Index benchmark

Run on 2026-11-27 against MongoDB 6.0.14 with 173749 outcome records. Times are the median of 15 runs after one warm-up run, measured from Python.

| Index | Query | Returned | Documents examined | Keys examined | Plan | Median ms |
| --- | --- | --- | --- | --- | --- | --- |
| none | Water Rescue | 278 | 173749 | 0 | COLLSCAN | 466.03 |
| none | Mountain or Wilderness Rescue | 300 | 173749 | 0 | COLLSCAN | 453.77 |
| none | Disaster or Individual Tracking | 322 | 173749 | 0 | COLLSCAN | 441.27 |
| rescue_filter | Water Rescue | 278 | 278 | 283 | FETCH then IXSCAN | 13.32 |
| rescue_filter | Mountain or Wilderness Rescue | 300 | 300 | 308 | FETCH then IXSCAN | 10.87 |
| rescue_filter | Disaster or Individual Tracking | 322 | 322 | 332 | FETCH then IXSCAN | 8.84 |
| range_first | Water Rescue | 278 | 278 | 52902 | FETCH then IXSCAN | 323.34 |
| range_first | Mountain or Wilderness Rescue | 300 | 300 | 55472 | FETCH then IXSCAN | 342.51 |
| range_first | Disaster or Individual Tracking | 322 | 322 | 79006 | FETCH then IXSCAN | 482.96 |
| none | history of A721033 | 33 | 173749 | 0 | COLLSCAN | 389.93 |
| animal_history | history of A721033 | 33 | 33 | 33 | FETCH then IXSCAN | 1.73 |
