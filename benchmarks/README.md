# Chain lookup performance

Measured on an Apple M4 running macOS 27.0.1, CPython 3.11.12 and Pydantic 2.12.5.
The baseline is commit `845fe13a` (the original `origin/master`). Both variants
load the same new 3,275-chain snapshot. Results describe this workload and
machine. They include building a fresh Pydantic model on every successful
chain lookup.

Two independent runs under varying system load showed **140–157×** lower
median latency for mixed lookups, **508–514×** for full names and
**1,039–1,238×** for names near the end of the snapshot. The 5 µs median
target was missed for decimal IDs in run 1 and for hexadecimal IDs and
short names in run 2. The relative speedups were more stable than absolute
timings.

## Query results · run 1

Latency is in microseconds per call. Speedup compares medians. QPS is calls
per second measured in separate batches.

| Case | Old P50 | New P50 | Old P95 | New P95 | Old QPS | New QPS | Speedup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Mixed | 686.042 | 4.375 | 4,067.250 | 7.250 | 920 | 251,165 | 156.81× |
| Integer | 626.458 | 4.666 | 1,689.208 | 7.042 | 1,456 | 236,563 | 134.26× |
| Decimal | 1,500.646 | 5.875 | 4,892.875 | 13.084 | 632 | 209,607 | 255.43× |
| Hex | 941.833 | 3.667 | 2,155.083 | 5.292 | 919 | 288,505 | 256.84× |
| Full name | 2,012.146 | 3.959 | 5,122.666 | 5.583 | 487 | 298,224 | 508.25× |
| Short name | 2,500.479 | 4.792 | 7,499.666 | 8.666 | 381 | 214,226 | 521.80× |
| Last 10% by name | 4,199.146 | 4.042 | 8,369.542 | 6.792 | 246 | 308,186 | 1,038.88× |
| Missing name | 6,413.729 | 1.833 | 14,580.167 | 5.917 | 138 | 604,964 | 3,499.03× |
| Ethereum ID | 8.834 | 7.709 | 40.417 | 25.750 | 53,466 | 65,269 | 1.15× |
| Ethereum alias | 14.542 | 8.750 | 83.208 | 27.375 | 25,673 | 41,051 | 1.66× |
| All tokens (ETH) | 25.084 | 23.292 | 75.167 | 63.459 | 30,034 | 31,725 | 1.08× |
| All tokens (Arbitrum) | 758.458 | 16.708 | 1,550.542 | 47.958 | 1,178 | 55,374 | 45.39× |
| Common USDC | 2.459 | 2.417 | 2.833 | 2.667 | 372,705 | 366,074 | 1.02× |
| ChainTokens.get_token | 0.708 | 0.250 | 0.791 | 0.500 | 1,680,122 | 5,249,599 | 2.83× |

The index removes the scan through every earlier row. That helps most on
late matches and misses. Ethereum is already near the front of the snapshot.
Individual common-token lookups already use a dictionary. Tiny timing
differences on those calls should be treated as measurement noise.

## Startup and memory

| Metric | Old | New | Change |
| --- | ---: | ---: | ---: |
| Fresh import P50 (ms) | 180.72 | 196.16 | +15.44 |
| Fresh import P95 (ms) | 311.50 | 278.81 | -32.69 |
| Retained Python allocations (MiB) | 17.98 | 18.68 | +0.70 |

Import timing starts inside each fresh interpreter before importing the
package. It excludes interpreter launch. Memory is measured with
`tracemalloc` in separate processes immediately after import. It includes
the Python dependencies and snapshot, and excludes untracked native memory.

## Repeat measurement · run 2

The same command, inputs and machine produced these results.

| Case | Old P50 | New P50 | Old P95 | New P95 | Old QPS | New QPS | Speedup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Mixed | 568.500 | 4.062 | 3,310.833 | 6.084 | 1,097 | 264,076 | 139.94× |
| Integer | 447.792 | 3.625 | 941.250 | 4.709 | 2,080 | 321,338 | 123.53× |
| Decimal | 1,216.563 | 4.750 | 3,283.750 | 10.625 | 817 | 240,319 | 256.12× |
| Hex | 1,691.688 | 5.834 | 5,411.792 | 11.292 | 588 | 189,911 | 289.97× |
| Full name | 2,289.251 | 4.458 | 5,576.125 | 5.958 | 410 | 266,043 | 513.52× |
| Short name | 3,447.896 | 6.042 | 9,914.208 | 14.416 | 254 | 186,759 | 570.65× |
| Last 10% by name | 8,559.125 | 6.916 | 14,968.791 | 13.375 | 109 | 129,309 | 1,237.58× |
| Missing name | 6,480.666 | 1.791 | 10,712.584 | 2.583 | 156 | 617,239 | 3,618.46× |
| Ethereum ID | 8.500 | 7.375 | 8.792 | 7.667 | 113,025 | 131,984 | 1.15× |
| Ethereum alias | 11.667 | 7.458 | 15.333 | 7.709 | 85,816 | 129,181 | 1.56× |
| All tokens (ETH) | 20.041 | 18.583 | 20.709 | 19.167 | 49,093 | 52,644 | 1.08× |
| All tokens (Arbitrum) | 499.645 | 13.542 | 1,261.250 | 18.542 | 1,926 | 74,558 | 36.90× |
| Common USDC | 2.375 | 2.375 | 2.791 | 2.750 | 330,280 | 248,259 | 1.00× |
| ChainTokens.get_token | 0.708 | 0.250 | 0.792 | 0.500 | 1,408,085 | 3,611,993 | 2.83× |

The repeat import P50 went from 113.15 to 119.61 ms,
and P95 from 235.52 to 208.04 ms. Retained
Python allocations went from 17.98 to 18.68 MiB.

## Reproduction

Run from the repository root with the project dependencies installed.

```bash
python benchmarks/benchmark.py --base 845fe13aea329d08456da755151c4e38eedd742f --rounds 11
```

Use `--json PATH` to export the results. Only specify a trusted base revision
because the benchmark executes its Python code. The working tree supplies
both data files for both variants. The chains snapshot SHA-256 is
`350651d2577b2faa36372b38f602050133f88fc728dac64bad8ebb15eca5db29`.

- A fixed seed (42) selects 128 positive IDs with unambiguous names and
  short names. The last 10% case samples the end of that filtered snapshot
  in storage order. It does not estimate production popularity.
- The mixed workload has equal parts common lookups (1, 10, 56 or
  `Ethereum`), random integer IDs, decimal or hexadecimal IDs, and full or
  short names. Misses are measured separately.
- Each case uses one untimed warm-up and 11 measured rounds, alternating
  which version goes first. Each round has 128 queries. Ethereum and the
  two single-token cases repeat their inputs to reach 2,048 calls per round.
- P50 and P95 use pooled individual call durations, including timer overhead.
  Throughput is the median of per-round batch rates. Cold import uses
  separate fresh processes, one warm-up pair and 11 measured pairs.
