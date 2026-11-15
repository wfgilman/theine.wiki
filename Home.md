<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/architecture.svg" width="900" alt="theine architecture: callers read and write an ETS entries table, record hits in a lossy read buffer and send write events to one maintenance process, which owns the eviction policy, frequency sketch and expiry index">
</p>

**theine** is an in-memory cache for Elixir and Erlang that brings the design of Java's [Caffeine](https://github.com/ben-manes/caffeine) to the BEAM. It is written in pure Elixir, with no NIFs, ports or C code. (Theine is another name for caffeine.)

It keeps Caffeine's three central ideas:

1. **A near-optimal hit rate.** Entries are admitted and evicted by **W-TinyLFU**, which weighs how *often* a key is used as well as how *recently*. Caffeine's hill climber resizes the policy's regions to fit the workload.
2. **Reads that never wait.** A cache hit looks the entry up and records the access in a small lossy ring buffer, then returns. It never takes a lock, never writes to the table, and never blocks.
3. **Bookkeeping in batches.** A maintenance process replays the recorded reads and writes into the eviction policy, off the request path. A cache that needs more write throughput can split its policy across several of them with `partitions: n`.

On top of that it adds Caffeine's loading features: single-flight `fetch`, asynchronous loads and refresh-after-write.

## theine and Caffeine side by side

| | Caffeine (JVM) | theine (BEAM) |
|---|---|---|
| Where entries live | `ConcurrentHashMap` | a public ETS `:set` table |
| Recording a read | striped, lossy ring buffers of entry references | striped, lossy rings of integer entry ids in `:atomics`, one per scheduler |
| Recording a write | a bounded lock-free queue (the write buffer) | a message to the maintenance process; above 1024 queued writes, a blocking call |
| Who applies the policy | whichever thread wins the eviction lock, usually on an executor | one maintenance process per cache, or one per partition with `partitions: n` |
| Eviction policy | W-TinyLFU with an adaptive window | the same, with the same parameters |
| Frequency sketch | 4-bit count-min sketch, about 8 bytes per entry | the same layout, in `:atomics` |
| LRU order | intrusive doubly linked lists, O(1) | an ordered ETS table keyed by sequence number, O(log n) |
| Expiration | timer wheel, plus write-order and access-order queues | an ordered index swept by maintenance, plus a check on every read. Expire-after-write only. |
| Read/write races | entry states: alive, retired, dead | a fresh version id on every write; deletes match the exact version |
| Loading | per-key compute locks and `CompletableFuture`s | an ETS claim per key, monitored waiters, and `Task`s |

## Pages

- **[[Design]]**: the central design choices, piece by piece against Caffeine, with diagrams, including how partitions split one cache's policy.
- **[[BEAM Limitations]]**: what the Erlang VM doesn't provide that Caffeine relies on, and what each gap costs.
- **[[Benchmarks]]**: read and write cost against raw ETS, Cachex and Nebulex, and hit rates on the ARC traces.

## A quick look

```elixir
children = [
  {Theine, name: :sessions, max_size: 100_000, expire_after_write: :timer.minutes(10)}
]

Theine.put(:sessions, id, session)
Theine.get(:sessions, id)
#=> {:ok, session}

# Single-flight: concurrent misses on one key run the loader once.
Theine.fetch(:sessions, id, fn id -> {:commit, Repo.get!(Session, id)} end)
#=> {:ok, session}
```

## Status

Version 0.1.0, not yet published to Hex. Partitioned maintenance (`partitions: n`) is built. One refinement is still in progress: the partitions will share a single read-sampling budget. The figures in this wiki come from the development laptop's final gate run on 2026-11-13: an Intel i5-5257U with 2 cores and 2 threads per core, Linux and OTP 28. Two checks are still to be done by hand:
- a benchmark run on a machine with four or more physical cores, which decides the read latency and throughput targets and the partitioned write-throughput target;
- a hit-rate comparison against Caffeine's own simulator on the same traces.

The design is specified in [`specs/`](https://github.com/wfgilman/theine/tree/main/specs), one topic per file.
