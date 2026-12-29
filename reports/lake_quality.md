# Citi Bike lake quality

| End month | Source | Accepted | Quarantined | Duplicate rows | Accepted % | Failures | Volume flag |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| 2025-09 | 5,287,447 | 5,287,391 | 56 | 0 | 99.9989% | station 56 |  |
| 2025-10 | 4,731,900 | 4,731,761 | 139 | 0 | 99.9971% | station 139 |  |
| 2025-11 | 3,417,052 | 3,416,431 | 621 | 0 | 99.9818% | duration 482, station 139 |  |
| 2025-12 | 2,091,620 | 2,091,534 | 86 | 0 | 99.9959% | station 86 |  |
| 2026-01 | 1,816,391 | 1,816,381 | 10 | 0 | 99.9994% | station 10 |  |
| 2026-02 | 1,219,444 | 1,219,436 | 8 | 0 | 99.9993% | station 8 |  |
| 2026-03 | 2,945,753 | 2,945,727 | 26 | 0 | 99.9991% | station 26 | Review |

21,509,607 source rows = 21,508,661 accepted + 946 quarantined. 2,409 distinct accepted station IDs across both endpoints. 6 Gold months checked. Volume flags indicate a change above 50% from the preceding archive.

| Field | Missing before quarantine | Complete |
| --- | ---: | ---: |
| ride_id | 0 | 100.0000% |
| rideable_type | 0 | 100.0000% |
| started_at | 0 | 100.0000% |
| ended_at | 0 | 100.0000% |
| start_station_name | 11,888 | 99.9447% |
| start_station_id | 11,888 | 99.9447% |
| end_station_name | 56,929 | 99.7353% |
| end_station_id | 66,273 | 99.6919% |
| start_lat | 11,888 | 99.9447% |
| start_lng | 11,888 | 99.9447% |
| end_lat | 66,072 | 99.6928% |
| end_lng | 66,072 | 99.6928% |
| member_casual | 0 | 100.0000% |
