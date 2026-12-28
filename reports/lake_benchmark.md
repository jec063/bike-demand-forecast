# Lake benchmark

2026-02 · 1,219,436 accepted records · CSV 257,919,651 bytes · Zstd Parquet 44,848,517 bytes.

Linux x86_64, Python 3.12.14, DuckDB 1.4.4, two threads, process peak RSS 654.4 MiB.

| Operation | Seconds per trial | Median seconds |
| --- | --- | ---: |
| CSV | 0.24415, 0.37600, 0.29621 | 0.29621 |
| Parquet | 0.01971, 0.01525, 0.01586 | 0.01586 |
| All partitions | 0.02584, 0.02534, 0.03237 | 0.02584 |
| Hive filter | 0.02561, 0.02405, 0.02492 | 0.02492 |
| Fresh Bronze + Silver | 10.08683, 8.97222, 10.00916 | 10.00916 |
| Cached Bronze + Silver | 0.19414, 0.19674, 0.20220 | 0.19674 |

Queries group by membership and count rides and sum rounded duration seconds. All four results matched. The CSV uses the same typed columns as one Silver file. The two lake scans filter end timestamps across all Silver files, then add explicit Hive year and month predicates for the final scan. Parquet statistics can also skip row groups during the first scan.

One warm-up per query, fixed order, OS cache retained. Each ingestion pair starts in a disposable empty directory with a network download and ends with a verified cache hit. Network and shared hardware vary. Peak memory covers the whole process.
