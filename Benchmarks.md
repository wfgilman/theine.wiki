theine has three benchmark tasks, and each turns one of its goals into numbers:

| task | measures | against |
|---|---|---|
| `mix bench get` | read latency and throughput, and write cost | raw `:ets.lookup/2` and `:ets.insert/2`, Cachex 4.1, Nebulex 3.1 |
| `mix bench hitrate` | hit rate on recorded and synthetic traces | a reference LRU, theine with a fixed window, and Caffeine's simulator |
| `mix bench maintenance` | how far past `max_size` a write storm can push the table, and how long a maintenance pass takes | its own limits |

**How to read these numbers.** Every result is a *ratio* between subjects measured in the same run on the same machine, because absolute nanoseconds mean little across machines. All figures here come from the final gate run of 2026-11-13 on the development laptop: an Intel i5-5257U, 2 cores × 2 threads, Linux, OTP 28, 4 schedulers, `ERL_FLAGS="+sbt db +sbwt very_long"`. That laptop runs four readers on two physical cores, which is hard on atomics (see [BEAM Limitations](BEAM-Limitations#no-relaxed-atomics-no-thread-local-state)). The read targets are judged on a machine with at least four physical cores, and that run is still to come.

## Reads

Every subject holds *n* entries and is read with Zipf(1.0)-distributed integer keys, so a few keys are very hot, as in most real caches. Values are 3-tuples.

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/read-throughput.svg" width="900" alt="read throughput relative to ETS at 4 readers: theine_unbounded 0.70–0.75×, theine 0.62–0.64×, Cachex 0.30–0.34×, Nebulex 0.09–0.11×">
</p>

| n | subject | p50 | p99 | reads/s per process | vs ETS |
|---|---|---|---|---|---|
| 1,000 | `:ets.lookup/2` | 399 ns | 589 ns | 2,422,501 | 1.00× |
| 1,000 | theine, unbounded | 542 ns | 757 ns | 1,689,917 | 0.70× |
| 1,000 | **theine, bounded** | **597 ns** | **876 ns** | **1,496,485** | **0.62×** |
| 1,000 | Cachex | 1,307 ns | 2,049 ns | 718,350 | 0.30× |
| 1,000 | Nebulex | 3,891 ns | 6,536 ns | 223,432 | 0.09× |
| 1,000,000 | `:ets.lookup/2` | 470 ns | 798 ns | 2,023,172 | 1.00× |
| 1,000,000 | theine, unbounded | 603 ns | 973 ns | 1,511,127 | 0.75× |
| 1,000,000 | **theine, bounded** | **679 ns** | **1,077 ns** | **1,288,764** | **0.64×** |
| 1,000,000 | theine, bounded, 4 partitions | 678 ns | 1,078 ns | 1,232,898 | 0.61× |
| 1,000,000 | Cachex | 1,362 ns | 2,139 ns | 687,451 | 0.34× |
| 1,000,000 | Nebulex | 3,954 ns | 7,030 ns | 217,566 | 0.11× |

All rows have 4 readers and 3-tuple values. A 4-partition cache needs at least 10,000 entries per partition, so it has no row at n = 1,000.

**The highlights:**

- A bounded theine hit gives **1.9–2.1× Cachex's throughput and 5.9–6.7× Nebulex's** in the table above.
- theine's p99 stays within about 1.6× of its p50.
- **Unbounded**, theine meets the throughput target (≥ 0.65× ETS) on every shape.
- **Bounded**, it sits at or just short of the targets on this laptop: 1.34–1.50× ETS latency at p50 and 0.62–0.76× ETS throughput. Every miss is inside the band allowed for a 2-core development machine. The gap is the two atomics operations that record each read for the policy.
- **With 4 partitions** and 4 readers, a hit is within 1–2% of the unpartitioned cache's at p50. With a single reader at 100,000 keys, the first build measured up to 1.33×, because each partition sampled reads as often as a whole cache would. A change that makes the partitions share one sampling budget is in progress.

### Where a hit's time goes

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/hit-cost.svg" width="900" alt="breakdown of a cache hit">
</p>

The ETS lookup is most of the cost. Everything theine adds to it is listed in [BEAM Limitations](BEAM-Limitations#every-nanosecond-on-the-hot-path-is-a-bif-call). On this laptop the bounded hit has a measured floor:
- **One reader:** p50 about 1.35–1.5× ETS. Two atomics ops cost about 48 ns, and the maintenance pass running at the same time competes for the 3 MB L3 cache.
- **Two readers per core:** each atomics op costs about 65 ns instead of 23.

## Writes

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/write-cost.svg" width="900" alt="cost of one write relative to an ETS insert">
</p>

- **In bursts** (1,000 overwrites from one writer, with the maintenance process draining between bursts), a `put` costs **5.8–8.0× an ETS insert** on every shape, against a limit of 10×. Most of that is the message send to the maintenance process.
- **Sustained**, a writer is paced by the maintenance process. That pacing is the backpressure that keeps the table bounded. With one writer and a full cache of 100,000 entries, one maintenance process applied about 244,000 overwrites/s (4.1 µs each) or 126,000 evicting new keys/s (8.0 µs each).
- **Partitions** split those writes across several maintenance processes:

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/write-throughput.svg" width="900" alt="sustained writes with four writers: 1 partition 194k overwrites/s and 103k new keys/s, 2 partitions 332k and 154k, 4 partitions 435k and 217k">
</p>

| partitions | overwrites/s | new keys/s | vs 1 partition |
|---|---|---|---|
| 1 | 193,872 | 102,780 | 1.00× |
| 2 | 332,299 | 154,493 | 1.71× / 1.50× |
| 4 | 435,088 | 217,471 | **2.24× / 2.12×** |

That run had four writers, one per scheduler, each result the mean of 3 runs. Four writers sustain fewer overwrites than one writer does against a single partition, because they compete with the maintenance process for the laptop's two cores. The target is 4 partitions ≥ 2× one partition, judged on a machine with four physical cores. The laptop already passes it. Where a write event's time goes is broken down in [BEAM Limitations](BEAM-Limitations#where-a-write-events-time-goes).

## Hit rate

The hit-rate bench replays a trace of keys through each policy and counts hits. It drives theine's maintenance synchronously, so every row is deterministic and repeats to the exact hit. The traces are the ones Caffeine's simulator uses:

| trace | what it is | sizes |
|---|---|---|
| OLTP | an hour of references to a CODASYL database (ARC paper) | 1,000 · 2,000 · 5,000 |
| DS1 | a commercial database server running an ERP application (ARC paper) | 1M · 4M · 8M |
| S3 | disk reads from a large commercial search engine (ARC paper) | 100k · 400k |
| P3 | a workstation's disk trace (ARC paper) | 50k |
| loop | a synthetic loop over 1.5 × the cache size, LRU's worst case | 1,000 |
| zipf | synthetic, Zipf(0.99), 10 M requests over 1 M keys | 10k · 100k |

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/hitrate.svg" width="900" alt="hit rate per trace: LRU vs theine adaptive vs theine with a fixed window">
</p>

- **theine beats LRU on every row**, by 1.5 to 58.7 points.
- **The admission filter does the heavy lifting on scans.** On `loop`, LRU evicts every key just before it is needed again and scores 0%. theine keeps a stable subset and scores 58.7%. On DS1 and S3, where LRU scores 2–43%, theine gains 9–31 points.
- **The adaptive window never costs more than 1 point.** The fixed 1% window (`theine_static`, the hollow ring) stays within 1 point of the adaptive one on every row, and the worst gap is 0.71 points on P3. On frequency-driven traces the two land in the same place.
- **Partitions barely move the hit rate.** On every row where a 4-way split leaves each partition at least 10,000 entries, 4 partitions land within 0.36 points of 1 partition:

| trace | size | theine | theine, 4 partitions | difference |
|---|---|---|---|---|
| DS1 | 1M | 14.14 | 13.99 | −0.15 |
| DS1 | 4M | 45.88 | 45.67 | −0.21 |
| DS1 | 8M | 70.45 | 70.40 | −0.04 |
| S3 | 100k | 11.73 | 11.72 | −0.01 |
| S3 | 400k | 42.60 | 42.81 | +0.21 |
| P3 | 50k | 25.73 | 25.49 | −0.24 |
| zipf | 100k | 79.71 | 80.07 | +0.36 |

### OLTP: why the window adapts

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/oltp.svg" width="900" alt="OLTP hit rates: LRU, theine static, theine adaptive, and published ARC">
</p>

OLTP rewards recency: recently used keys come back soon. LRU is already strong here, and a fixed 1% window trails it at 2,000 and 5,000 entries, because the frequency filter turns away keys that would have come back. A sweep of fixed window sizes shows OLTP wants a bigger window (20% beats 1% by 2.7–4.9 points), and the hill climber moves space that way. That puts theine ahead of LRU at every size and level with ARC, the policy the trace's authors designed, which also keeps ghost entries for keys it has evicted.

### Against Caffeine itself

The final check runs Caffeine's own simulator on the same trace files at the same sizes. `HillClimberWindowTinyLfu` is compared with `theine`, and `WindowTinyLfu` with `theine_static`, and every row must agree within 1 point. That comparison is a step done by hand and is still pending. The instructions are in [`bench/README.md`](https://github.com/wfgilman/theine/blob/main/bench/README.md#caffeine-simulator-cross-check-a3-human-gate).

## Staying bounded

`mix bench maintenance` drives a cache bounded at 1,000,000 entries with one writer per scheduler, once with one partition and once with four.

| check | limit | measured |
|---|---|---|
| largest table size during 30 s of distinct-key writes | `max_size + write_hwm + schedulers` = 1,001,028 | **1,001,028** |
| the same, `partitions: 4` | `max_size + 4 × write_hwm + schedulers` = 1,004,100 | **1,004,023** |
| table size 1 s after writers stop (both) | ≤ 1,000,000 | 1,000,000 |
| maintenance pass, p50 | — | 1.96 ms |
| maintenance pass, p99 | ≤ 5 ms | **3.95 ms** |
| maintenance pass, max | ≤ 20 ms | 7.7 ms |

The mixed run, which produces the pass times, uses 75% Zipf reads and 25% writes, and half of the writes carry a 100 ms TTL. The overshoot can reach the limit but never pass it: every entry over `max_size` is a write the maintenance process hasn't applied yet, and backpressure caps those at `write_hwm` (see [Design](Design#write-events-never-lose-a-write)).

## Run them yourself

```sh
mix bench.traces                          # download and verify the trace files
mix bench get                             # about 15 minutes
mix bench get --sizes 1000 --scenarios get
mix bench hitrate --traces loop,zipf      # the full set takes about two hours
mix bench maintenance
```

Each task prints a markdown summary and writes JSON to `bench/results/`. [`bench/README.md`](https://github.com/wfgilman/theine/blob/main/bench/README.md) documents every option and field, and [`specs/09-benchmarks.md`](https://github.com/wfgilman/theine/blob/main/specs/09-benchmarks.md) explains the thresholds and their history.
