theine copies Caffeine's architecture piece by piece. For each piece, this page says what Caffeine does, what theine does instead, and why. Where the BEAM forced a change, [[BEAM Limitations]] has the details.

## The big picture

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/architecture.svg" width="900" alt="theine architecture">
</p>

Every cache has three kinds of state, held apart on purpose:

- **The entries table** holds the data. Callers read it and write it directly.
- **Two buffers** carry news about reads and writes from the callers to the policy. The read buffer may lose some of that news. The write events must not lose any.
- **The policy** decides what stays and what goes, along with its frequency sketch and expiry index. One process, the maintenance process, owns it. Nothing else touches it, so it needs no locks. A cache started with `partitions: n` has `n` policies and `n` maintenance processes ([below](#partitions-more-than-one-maintenance-process)).

A hit takes the teal path only: look the key up, then drop a note in the read buffer. Everything gray happens later, in batches, in the maintenance process.

## Entry store: a plain ETS table

Caffeine wraps a `ConcurrentHashMap` and keeps its own bookkeeping beside it. theine does the same with a public ETS `:set` table. Each entry is one tuple:

```elixir
{key, value, id, weight, written_at, expires_at}
```

**A read never writes to this table.** There are no access timestamps to update and no list pointers to move, so readers don't contend with one another. The one exception is a read that finds an *expired* entry: it deletes that exact tuple and reports a miss.

The cache's configuration lives in `persistent_term`, keyed by the cache name. It is written once when the cache starts and read on every call, which costs 8–16 ns. A small `Owner` process creates the table and the `:atomics` arrays and then just holds them. If the maintenance process crashes, the data survives.

## Read buffer: record, don't reorder

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/read-buffer.svg" width="900" alt="read buffer: one ring per scheduler holding entry ids between head and tail; a full ring overwrites its oldest undrained slots">
</p>

An LRU cache must move an entry to the front of a list on every read, and in a concurrent cache that means a lock on every read. Caffeine's answer, which theine copies, is to **write the access down and apply it later**.

- The buffer is one `:atomics` array split into **stripes**, one per scheduler. A reader picks its stripe from its scheduler id, so readers on different schedulers never touch the same counters.
- Each stripe is a ring of 64 slots. A hit claims the next sequence number (`tail`) and writes the entry's integer **id** into that slot. That is two atomic operations.
- On every 32nd read, the reader flips a "drain requested" flag and sends the maintenance process one `:drain` message. Only one such message is ever in flight.
- **The buffer is lossy on purpose.** If the maintenance process falls behind, new reads overwrite old ones it hasn't read yet. The policy only needs a representative sample of reads, so a reader never waits for a slot.

A bonus: every hit claims a sequence number whether or not its record survives, so **the sum of the tails is the exact hit count**. A bounded cache counts its hits for free, with no separate counter on the hot path.

| | Caffeine | theine |
|---|---|---|
| Stripe choice | a per-thread probe hash | `:erlang.system_info(:scheduler_id)` |
| Stripe count | grows when contention is detected | fixed: scheduler count, rounded up to a power of two |
| What a slot holds | a reference to the entry | the entry's integer version id |

## Write events: never lose a write

A dropped read costs a little accuracy. A dropped write would leave an entry in the table that the policy doesn't know about, and could therefore never evict. So writes take a different, lossless path.

```mermaid
sequenceDiagram
    participant W as Writer
    participant E as Entries table
    participant P as pending (atomics)
    participant M as Maintenance process
    W->>E: insert {key, value, id, ...}
    W->>P: add 1, read count n
    alt n ≤ write_hwm (1024)
        W-)M: send {:put, key, id, weight, expires_at}
        Note over W: put/4 returns :ok right away
    else maintenance is behind
        W->>M: GenServer.call({:event, ...})
        Note over W: waits until the write is applied
        M-->>W: :ok
    end
    M->>M: update policy, evict if over max_size
    M->>P: subtract 1
```

The writer inserts into the table first and then tells the maintenance process. While fewer than 1024 events are waiting, telling it is a plain `send`. Above that, the writer makes a blocking call instead, which slows it to the speed of the maintenance process. Caffeine does the same thing when its write buffer fills: producers spin and yield until the drain catches up.

That backpressure is what keeps a theine cache bounded. Every entry past `max_size` is either counted in `pending` or in the middle of being inserted. So the table never holds more than `max_size + write_hwm + schedulers` entries. In the benchmark, a cache bounded at 1,000,000 peaked at exactly that limit, 1,001,028, and was back at 1,000,000 within a second. With `n` partitions each has its own `write_hwm`, so the limit becomes `max_size + n × write_hwm + writers`. A 4-partition cache peaked at 1,004,023, under its limit of 1,004,100.

## One process instead of a lock

Caffeine amortizes its bookkeeping under an eviction lock. Threads take turns, with a `tryLock`, to drain the buffers, usually on an executor. On the BEAM, a process *is* a lock: messages are handled one at a time. So theine gives each cache one `Maintenance` GenServer that owns the policy and does all of the work.

```mermaid
flowchart LR
    T(["trigger: :drain from a reader,<br/>1 s timer, 256 writes, or run/1"]) --> A
    A["1 · apply queued<br/>write events"] --> B["2 · clear the<br/>drain flag"] --> C["3 · drain read buffer<br/>into the policy"] --> D["4 · expire up<br/>to 1024 entries"]
    D --> E["5 · evict while<br/>over max_size"] --> F["6 · age the sketch<br/>by one chunk"] --> G["7 · hill-climb the<br/>window size"] --> H["8 · emit<br/>telemetry"]
```

The steps follow Caffeine's maintenance order. Every step has a cap, which keeps one pass under a 5 ms budget at a million entries: p99 3.95 ms in the benchmark. Busy readers can't keep the process running all the time either. After a pass of length *d*, the next drain waits at least 3 × *d*. Reads that arrive in that gap overwrite their stripe's oldest slots, which the read buffer allows.

## Partitions: more than one maintenance process

One maintenance process applies every write, so its speed is the cache's sustained write ceiling, however many processes are writing. Caffeine also has a single drain, but its work per write is far cheaper ([[BEAM Limitations]]). `partitions: n` (a power of two up to 64) splits the policy across `n` maintenance processes, and everything else stays one cache: one name, one entries table, one `size/1` and `stats/1`, and single-flight loading across every key.

```text
put:  key ──phash2──► top log2(n) bits ──► partition p
      id = counter[p] × n + p                 so  id &&& (n − 1) == p
get:  the entry's id ──► id &&& (n − 1) ──► partition p's read rings   (no hash)
```

- **A key's partition comes from its hash**, computed once, when the key is written. Each partition has its own id counter, and the partition number sits in the id's low bits. A hit already reads the id from the entry, so it finds the partition with one `band` and never hashes the key. With maintenance paused, a 4-partition hit costs what a 1-partition hit costs: 354 against 355 ns.
- **Each partition is a whole W-TinyLFU policy** over its share of `max_size`. It has its own window, probation and protected segments, frequency sketch, hill climber, expiry sweep and `write_hwm`, and admission compares a candidate only with a victim from the same partition. Guava's segments split a cache the same way.
- **The read buffer is split** into `n` groups of rings, one group per partition, so each process drains reads of its own keys only.
- **A crash restarts one partition.** It rebuilds only the entries whose ids carry its number, while the others keep running ([below](#when-things-crash)).
- **Reads are sampled at one cache's rate.** Each partition holds 1/n of the keys, so it needs to drain its rings only 1/n as often for every key to be sampled as often as in an unpartitioned cache. This refinement is in progress (task M8.7). In the first build, each partition sampled as often as a whole cache. With one reader on the two-core laptop, that made a hit's p50 up to 1.33× the unpartitioned cache's.

Partitions raise the ceiling for writes spread over many keys, up to the cores the writers leave free. On the two-core laptop, 4 partitions sustained 2.24× one partition's overwrites and 2.12× its evicting new keys ([Benchmarks](Benchmarks#writes)). All writes to one hot key land on that key's partition, so partitioning doesn't help a single hot key.

The costs are:
- **A minimum share of 10,000 entries per partition**, so a bounded cache needs `max_size ≥ 10,000 × n`.
- **A lower entry-weight limit**, about `max_size / n`.
- **A small hit-rate change:** −0.24 to +0.36 points against one partition on the traces where the share qualifies.

## Versions instead of entry states

Without a global lock, events can arrive out of order. A read can be recorded for a value that has already been replaced, and a delete can race a new `put`. Caffeine handles this with entry states: alive, retired and dead.

theine instead gives **every write a fresh 64-bit id** from an atomic counter. In a partitioned cache, the id's low bits also name the key's partition.

- The read buffer carries ids, so a read of a replaced version is recognised as stale and skipped.
- Evictions and expirations delete with `:ets.delete_object/2` and the **exact tuple**, never by key alone. If a `put` replaced the entry a moment earlier, the tuple no longer matches and the new value survives. Its own `:put` event is already on the way to the policy.

## Eviction: W-TinyLFU

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/wtinylfu.svg" width="900" alt="W-TinyLFU: a small LRU window feeds a TinyLFU admission test into a segmented main region of probation and protected">
</p>

theine's policy is Caffeine's [Window TinyLFU](https://github.com/ben-manes/caffeine/wiki/Efficiency), with the same parameters:

- **New entries go into a small window**, an LRU that starts at 1% of the cache. It catches bursts: a key that is hot for a moment gets a chance to prove itself.
- **When the window overflows**, its least recent entry (the *candidate*) competes with the least recent entry of the main region's probation segment (the *victim*). Whichever key the frequency sketch says is used more often stays, and the other is evicted. This is what lets the cache resist scans. A one-off key can't push out a popular one.
- **The main region is a segmented LRU.** A probation entry that is read again moves to protected, which holds 80% of the main region. When protected overflows, it demotes its oldest entries back to probation.
- **The frequency sketch** is a 4-bit count-min sketch, with four counters per key packed into 64-bit words in `:atomics`. Every 10 × `max_size` increments, all counters are halved, so the sketch tracks *recent* popularity. The halving runs a chunk at a time, one chunk per pass, to stay within the pass budget.
- **Hash-flooding guard:** a rejected candidate with frequency ≥ 6 is admitted anyway with probability 1/128. An attacker therefore can't pin the victim in place with colliding keys.

### The adaptive window

Some workloads reward recency (a large window) and others reward frequency (a small one). Like Caffeine, theine runs a **hill climber**. Every 10 × `max_size` requests it compares the hit rate with the previous sample and keeps moving the window/protected boundary in whichever direction helped. Its step starts at 6.25% of the cache and shrinks by 2% each time, and it restarts when the hit rate jumps by 5 points.

On the recency-heavy OLTP database trace, that took theine from 35.5% to 39.8% hit rate at 1,000 entries ([Benchmarks](Benchmarks#hit-rate)). In a policy-level test on a synthetic recency trace, the climber grew the window from 2 to 153 entries of 200 (+18.8 points). On a Zipf trace it shrank the window from 80 to 12.

The climber counts its sample inside the maintenance process: drained reads count as hits, and `put`s of new keys count as misses. It works even with stats turned off and adds nothing to the read path.

## LRU order without linked lists

Caffeine threads its entries onto doubly linked lists, so moving an entry costs a few pointer writes. BEAM data is immutable and there are no pointers between ETS rows, so theine keeps its order in a private `ordered_set` table instead:

```text
order table (ordered_set)                 policy table (set)
{probation_base + 4_017, :user_42}        {:user_42, id, :probation, 4_017, weight, expires_at}
{probation_base + 4_102, :user_7}         {:user_7,  id, :probation, 4_102, ...}
{protected_base + 3_950, :user_3}         {:user_3,  id, :protected, 3_950, ...}
{window_base    + 4_120, :user_99}        ...
```

The key is the segment's base plus a sequence number that only ever increases. One integer therefore sorts first by segment and then by recency. The least recent entry of a segment is `:ets.next(order, base)`. Moving an entry to the front is one delete and one insert, O(log n) instead of O(1). The table is private to the maintenance process, so the extra cost lands off the request path and nothing contends for it.

It isn't free, though. On a cache of 100,000 entries, the delete and insert of one move cost about 0.94 µs of the roughly 4 µs the maintenance process spends on an overwrite. Most of that is the cold descent to a random key in the tree. One experiment deferred the delete and left stale rows to be skipped and compacted later. The cleanup cost as much as it saved, so the eager delete stayed.

## Expiration

theine supports expire-after-write: a cache-wide default plus a per-entry `ttl:`. It is enforced in two places:

- **On read.** A reader that finds an entry past its `expires_at` treats it as a miss and deletes that exact tuple. Expired data is never returned, even if maintenance is behind or crashed.
- **In maintenance.** An `ordered_set` index of `{expires_at, key}` is swept each pass, up to 1024 entries, so expired entries leave memory within about one second even if nobody reads them.

Caffeine uses a hierarchical timer wheel, which is O(1). The ordered index is O(log n) but much simpler, and it sits off the hot path. Expire-after-access is not in v1, for the reason given in [[BEAM Limitations]].

## Loading: one load per miss

`fetch/3` turns a miss into exactly one call to your loader, however many processes miss at once:

```mermaid
sequenceDiagram
    participant A as Process A
    participant B as Process B
    participant I as inflight table
    participant L as Loader (your DB call)
    A->>I: insert_new {key, A} succeeds: A is the claimant
    B->>I: insert_new {key, B} fails: already claimed
    B->>B: monitor A, register as a waiter
    A->>L: loader.(key)
    L-->>A: {:commit, value}
    A->>A: put(key, value)
    A->>I: release the claim
    A-)B: {:theine_loaded, {:ok, value}}
```

The claim is an `:ets.insert_new/2`. Waiters **monitor** the claimant, so if it crashes or is killed, every waiter wakes at once with `{:error, {:load_failed, reason}}`, and the next caller can claim again. A loader can return `{:ignore, value}` to answer every waiter without caching anything, which is handy for "not found".

- **`fetch_async`** runs the same protocol in a `Task`, like Caffeine's `AsyncLoadingCache`.
- **`refresh_after_write`** is stale-while-revalidate. A hit on an entry older than the limit returns the old value at once and starts one background reload. Readers never wait for a refresh.

## When things crash

```text
Theine.Supervisor (rest_for_one)
├── Theine.Owner          holds the ETS tables and atomics; does nothing after start
├── Task.Supervisor       async loads and refreshes
└── Theine.Maintenance    the policy; rebuilt from the entries table on restart

with partitions: n > 1, the last child is instead
└── Theine.Partitions     one_for_one
    ├── Theine.Maintenance  partition 0
    ├── …
    └── Theine.Maintenance  partition n − 1
```

If the maintenance process crashes, only it restarts. In a partitioned cache, only the crashed partition restarts and rebuilds its own keys. The data is still in the `Owner`'s table, so the new process scans that table in chunks and rebuilds the policy. Readers and writers keep working during the scan. Every entry comes back into *probation* with no frequency history, which is a deliberately cold start: with no evidence about which keys are popular, all of them are fair game for eviction. A writer that hits the restart window never crashes, because the rebuild scan picks up its entry anyway.
