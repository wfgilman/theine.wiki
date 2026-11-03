theine has three benchmark tasks, and each turns one of its goals into numbers:

| task | measures | against |
|---|---|---|
| `mix bench get` | read latency and throughput, and write cost | raw `:ets.lookup/2` and `:ets.insert/2`, Cachex 4.1, Nebulex 3.1 |
| `mix bench hitrate` | hit rate on recorded and synthetic traces | a reference LRU, theine with a fixed window, and Caffeine's simulator |
| `mix bench maintenance` | how far past `max_size` a write storm can push the table, and how long a maintenance pass takes | its own limits |

**How to read these numbers.** Every result is a *ratio* between subjects measured in the same run on the same machine, because absolute nanoseconds mean little across machines. All figures here come from the development laptop: an Intel i5-5257U, 2 cores × 2 threads, Linux, OTP 28, 4 schedulers, `ERL_FLAGS="+sbt db +sbwt very_long"`. That laptop runs four readers on two physical cores, which is hard on atomics (see [BEAM Limitations](BEAM-Limitations#no-relaxed-atomics-no-thread-local-state)). The read targets are judged on a machine with at least four physical cores, and that run is still to come.

## Reads

Every subject holds *n* entries and is read with Zipf(1.0)-distributed integer keys, so a few keys are very hot, as in most real caches. Values are 3-tuples.

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/read-throughput.svg" width="900" alt="read throughput relative to ETS at 4 readers: theine_unbounded 0.71–0.72×, theine 0.59–0.63×, Cachex 0.30–0.34×, Nebulex 0.09–0.10×">
</p>

| n | subject | p50 | p99 | reads/s per process | vs ETS |
|---|---|---|---|---|---|
| 1,000 | `:ets.lookup/2` | 409 ns | 600 ns | 2,348,318 | 1.00× |
| 1,000 | theine, unbounded | 549 ns | 792 ns | 1,661,204 | 0.71× |
| 1,000 | **theine, bounded** | **624 ns** | **917 ns** | **1,377,750** | **0.59×** |
| 1,000 | Cachex | 1,327 ns | 2,058 ns | 710,821 | 0.30× |
| 1,000 | Nebulex | 3,753 ns | 49,077 ns | 222,197 | 0.09× |
| 1,000,000 | `:ets.lookup/2` | 489 ns | 831 ns | 1,958,004 | 1.00× |
| 1,000,000 | theine, unbounded | 639 ns | 998 ns | 1,412,441 | 0.72× |
| 1,000,000 | **theine, bounded** | **716 ns** | **1,128 ns** | **1,225,719** | **0.63×** |
| 1,000,000 | Cachex | 1,389 ns | 2,200 ns | 667,357 | 0.34× |
| 1,000,000 | Nebulex | 3,800 ns | 82,805 ns | 204,150 | 0.10× |

All rows have 4 readers.

**The highlights:**

- A bounded theine hit gives **1.8–1.9× Cachex's throughput and 5.2–6.2× Nebulex's**.
- theine's p99 stays within about 1.5× of its p50. Nebulex's p99 runs 13–22× its p50 here.
- **Unbounded**, theine meets the read targets (≤ 1.5× ETS latency, ≥ 0.65× ETS throughput) on most shapes.
- **Bounded**, it sits just short of them on this laptop: 1.4–1.6× ETS latency and 0.57–0.73× ETS throughput. The gap is the two atomics operations that record each read for the policy.

### Where a hit's time goes

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/hit-cost.svg" width="900" alt="breakdown of a cache hit">
</p>

The ETS lookup is most of the cost. Everything theine adds to it is listed in [BEAM Limitations](BEAM-Limitations#every-nanosecond-on-the-hot-path-is-a-bif-call). On this laptop the bounded hit has a measured floor:
- **One reader:** p50 about 1.45–1.55× ETS. Two atomics ops cost about 48 ns, and the maintenance pass running at the same time competes for the 3 MB L3 cache.
- **Two readers per core:** each atomics op costs about 65 ns instead of 23.

## Writes

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/write-cost.svg" width="900" alt="cost of one write relative to an ETS insert">
</p>

- **In bursts** (1,000 overwrites from one writer, with the maintenance process draining between bursts), a `put` costs **5.6–7.4× an ETS insert** on every shape, against a limit of 10×. Most of that is the message send to the maintenance process.
- **Sustained**, a writer is paced by that one process. That pacing is the backpressure that keeps the table bounded. One cache sustained:

| workload | sustained |
|---|---|
| overwrites, one writer | 245,000–469,000 writes/s |
| overwrites, four writers in total | 190,000–242,000 writes/s |
| new keys that each evict one entry | about 96,000 writes/s |

For write-heavy workloads beyond that, shard across several caches ([BEAM Limitations](BEAM-Limitations#one-process-one-core)).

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

### OLTP: why the window adapts

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/oltp.svg" width="900" alt="OLTP hit rates: LRU, theine static, theine adaptive, and published ARC">
</p>

OLTP rewards recency: recently used keys come back soon. LRU is already strong here, and a fixed 1% window trails it at 2,000 and 5,000 entries, because the frequency filter turns away keys that would have come back. A sweep of fixed window sizes shows OLTP wants a bigger window (20% beats 1% by 2.7–4.9 points), and the hill climber moves space that way. That puts theine ahead of LRU at every size and level with ARC, the policy the trace's authors designed, which also keeps ghost entries for keys it has evicted.

### Against Caffeine itself

The final check runs Caffeine's own simulator on the same trace files at the same sizes. `HillClimberWindowTinyLfu` is compared with `theine`, and `WindowTinyLfu` with `theine_static`, and every row must agree within 1 point. That comparison is a step done by hand and is still pending. The instructions are in [`bench/README.md`](https://github.com/wfgilman/theine/blob/main/bench/README.md#caffeine-simulator-cross-check-a3-human-gate).

## Staying bounded

`mix bench maintenance` drives a cache bounded at 1,000,000 entries with one writer per scheduler.

| check | limit | measured |
|---|---|---|
| largest table size during 30 s of distinct-key writes | `max_size + write_hwm + schedulers` = 1,001,028 | **1,001,028** |
| table size 1 s after writers stop | ≤ 1,000,000 | 1,000,000 |
| maintenance pass, p50 | — | 2.1 ms |
| maintenance pass, p99 | ≤ 5 ms | **4.0 ms** |
| maintenance pass, max | ≤ 20 ms | 11.7 ms |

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
