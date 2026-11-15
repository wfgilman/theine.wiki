Caffeine is built on things the JVM provides: shared mutable objects, compare-and-swap on any field, lock-free queues of references, and fine control over memory ordering. The BEAM gives each process its own heap, and processes share data only through a few narrow channels: ETS, `:atomics`, `:counters`, `persistent_term` and messages.

This page lists each gap that shaped theine, what theine does about it, and what it costs. None of these are bugs waiting for a fix. They're the price of a cache that runs on the BEAM with no native code.

## At a glance

| The BEAM… | Caffeine relies on… | So theine… | Cost |
|---|---|---|---|
| copies a term on every ETS read | handing back a pointer | can't beat ETS, and aims to stay close to it | a bounded hit is 1.3–1.5× an ETS lookup at p50 |
| has no mutable objects shared between processes | intrusive linked lists, per-entry fields | keeps LRU order in an ordered ETS table | O(log n) per move instead of O(1), off the hot path |
| stores only integers in `:atomics` | a ring buffer of references | records version ids, and sends writes as messages | a write costs 5.8–8.0× an ETS insert |
| runs one process on one core at a time | a lock any thread can take | gives each cache one maintenance process, or `n` with `partitions: n` | a ceiling on sustained writes per maintenance process |
| has no relaxed atomics | relaxed and lazy writes to dodge memory fences | uses the fewest atomics ops possible | about 65 ns per op with two readers per core |
| turns integers ≥ 2⁵⁹ into heap bignums | free 64-bit overflow arithmetic | keeps hash math in 32 bits and order keys below 2⁵⁹ | some care in the code |
| scans every process when a `persistent_term` changes | — | writes its config once per cache start | many short-lived caches are slow to start |
| has no weak or soft references | `weakKeys`, `softValues` | leaves them out | not supported |

## Every read copies the value

`:ets.lookup/2` copies the stored tuple into the caller's heap. Binaries over 64 bytes are the exception: they're reference-counted, so only a pointer is copied. A Java map read, by contrast, just returns a reference. Every Elixir cache is built on ETS, so **none of them can be faster than a raw ETS lookup**. theine's goal is instead stated as a ratio: a hit within 1.5× of `:ets.lookup/2` on a table with the same options.

Caffeine sets its goal the same way. In its own benchmarks, a bounded Caffeine cache reads at about a third of an unbounded `ConcurrentHashMap`'s throughput: 182 M against 560 M ops/s at 8 threads. theine's bounded reads run at 0.62–0.76× raw ETS with four readers. That ratio is not better engineering. An ETS lookup (about 205 ns here) is much slower than a Java map read, so a fixed overhead is a smaller fraction of it.

## No shared mutable objects

Caffeine's entries are objects with mutable fields: list pointers, access times and states. BEAM data is immutable, and the only way to share mutable state between processes is a table or an atomics array. Three things follow:

- **LRU order is an ordered ETS table, not a linked list.** Moving an entry is a delete and an insert, O(log n) ([Design](Design#lru-order-without-linked-lists)). It happens in the maintenance process, never on a read.
- **Readers can't stamp an access time on the entry.** Doing so would mean writing to the shared table on every read, which costs about as much as the read itself. So **expire-after-access is not in v1**. A draft for v2 ([`specs/11`](https://github.com/wfgilman/theine/blob/main/specs/11-expire-after-access.md)) keeps a per-entry access word in `:atomics` beside the read buffer.
- **Races are settled with version ids, not entry states.** Every write gets a new id, and removals match the exact tuple they mean to delete ([Design](Design#versions-instead-of-entry-states)).

## `:atomics` only hold integers

`:atomics` arrays are the BEAM's only shared, lock-free, mutable memory, and they hold nothing but 64-bit integers. That suits two of Caffeine's structures well:

- **The frequency sketch** is 4-bit counters packed into 64-bit words. It fits as is.
- **The read buffer** can't hold keys, but it doesn't need to. It holds each entry's integer version id, and the policy maps ids back to keys.

**The write buffer doesn't fit.** A write has to tell the policy the key, and a key can be any term. A lossless buffer of terms would need an ETS table, and writing to that table costs about as much as the message send it would replace. So every write is a message to the maintenance process.

## A message costs more than an insert

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/write-cost.svg" width="900" alt="cost of one write relative to an ETS insert: bare insert plus send 2.8–4.2×, put in bursts 5.6–7.4×, put sustained 16.8–21.1×">
</p>

On the development laptop, one `send/2` of a write event costs **290–330 ns**, even to a process that never wakes up. The ETS insert it follows costs 145–214 ns. Caffeine's equivalent step is a lock-free append to an array. So in short bursts a theine `put` costs 5.8–8.0× a bare ETS insert, against the project's limit of 10×.

## One process, one core

Erlang processes run one at a time, so a maintenance process uses at most one core however many schedulers there are. Caffeine's maintenance is also single-threaded, under its lock, but its per-write work is much cheaper. On the BEAM, **each maintenance process has a ceiling on sustained writes**. With one writer and a full cache of 100,000 entries, it applies:

| write event | cost in the maintenance process | sustained |
|---|---|---|
| overwrite of an existing key | about 4.1 µs | about 244,000 writes/s |
| new key that evicts one entry | about 8.0 µs | about 126,000 writes/s |

A writer that outruns the maintenance process waits for it. That backpressure is deliberate, since it is what keeps the table bounded ([Design](Design#write-events-never-lose-a-write)). Reads are unaffected.

### Where a write event's time goes

A profile of the maintenance process found no single hot spot. The time is spread across a few kinds of BEAM operation, each cheap on its own:

| operation (development laptop, OTP 28) | cost | per overwrite | per evicting new key |
|---|---|---|---|
| an op on one of the policy's private ETS tables | about 250 ns | 7 | 22 |
| of those, moving a key in the `ordered_set` LRU order (a delete + an insert) | about 0.94 µs | 1 | 1 or more |
| a frequency-sketch increment or estimate | about 440 ns | 1 | 3 |
| receiving the event message | up to 0.56 µs | 1 | 1 |
| a one-field map update, `%{s \| k: v}` | 150–230 ns | — | — |

The last row is a surprise. On OTP 28 (erts 16.4), updating one field of a map cost 150–230 ns, while updating two fields at once cost 30–50 ns. A plain Erlang module with no theine code reproduces it. Folding the event path's one-field updates into multi-field ones made overwrites about 5% faster.

The tuning milestone that followed (M7) did three things:
- folded the one-field map updates;
- stored each key's sketch hash in its policy row;
- walked the LRU table with one tree descent per step instead of two.

Together these made a write event a few percent cheaper. Tuning can't multiply throughput, because no single step dominates.

### Partitions multiply it

`partitions: n` gives a cache `n` maintenance processes. Each owns the policy for its own keys and applies only their writes ([Design](Design#partitions-more-than-one-maintenance-process)). Four writers on the two-core laptop sustained:

| partitions | overwrites/s | new keys/s | vs 1 partition |
|---|---|---|---|
| 1 | 194,000 | 103,000 | 1.00× |
| 2 | 332,000 | 154,000 | 1.71× / 1.50× |
| 4 | 435,000 | 217,000 | **2.24× / 2.12×** |

Writers and maintenance processes share the same cores, so the gain is bounded by the cores the writers leave free, not by `n`. Partitioning also doesn't help writes to one hot key, since all of them go to that key's partition.

## Every nanosecond on the hot path is a BIF call

A hit's whole budget beyond the ETS lookup is about 60–80 ns. Here is what the parts cost on the development laptop, each measured on its own:

| operation | cost |
|---|---|
| `persistent_term.get/1` with an atom key | 8–16 ns (39 ns with a tuple key) |
| `:atomics` add or put | 17–25 ns with one reader per core |
| `:counters.add/3` | about 24 ns |
| `:erlang.system_info(:scheduler_id)` | about 7 ns |
| `:erlang.monotonic_time/1` | about 30 ns |
| map field access | 5–10 ns |

Those numbers drove several design choices:
- The config is stored under the bare cache name, not `{Theine, name}`.
- The clock is read only for entries that can expire.
- `get/2` is written out in one function with no helper calls.
- A bounded hit counts itself through the read buffer's tail instead of a separate counter.

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/wfgilman/theine/images/hit-cost.svg" width="900" alt="breakdown of a cache hit: ETS lookup dominates; config, scheduler id and two atomics ops make up the rest">
</p>

## No relaxed atomics, no thread-local state

Caffeine squeezes its hot path with relaxed reads and lazy writes, which skip memory fences where a race is harmless. Every Erlang `:atomics` operation is fully ordered, and there is no weaker form. On a CPU with hyperthreading and two readers per physical core, each of a hit's two atomics operations costs about **65 ns instead of 23**: a locked read-modify-write stalls its core while the sibling thread runs. That is most of the gap between the bounded cache and its targets on the development laptop. The read targets are therefore judged on a machine with four or more physical cores.

There is also no thread-local storage. theine picks a read-buffer stripe by scheduler id, which costs about 7 ns. That works well because processes mostly stay on their scheduler, and a process that migrates just writes to a different stripe.

## Big integers live on the heap

A BEAM integer of 2⁵⁹ or more is a bignum, allocated on the heap. Caffeine's sketch hashing relies on 64-bit multiplication that simply wraps around. theine computes the same 32-bit results without ever forming the full 64-bit product. It also builds its LRU order keys (segment base plus sequence number) so they stay below 2⁵⁹.

## `persistent_term` writes are global

Reading `persistent_term` is nearly free, but changing or deleting a term makes the VM scan every process. theine writes each cache's config once at start and erases it at stop, and never in between. Starting and stopping many short-lived caches, such as one per test, pays that scan each time.

## No weak or soft references

Caffeine's `weakKeys`, `weakValues` and `softValues` let the JVM's garbage collector evict entries. The BEAM has no such references, so theine's only bounds are size, weight and time.

## What the BEAM gives back

It isn't all cost. Some things come easier on the BEAM:

- **Crash isolation.** The policy can crash without losing a single entry. The table belongs to another process, and a fresh maintenance process rebuilds the policy from it.
- **Preemptive scheduling.** A long maintenance pass can't starve readers, and readers never do maintenance work themselves. In Caffeine, a calling thread sometimes runs maintenance when the executor rejects the task.
- **Monitors.** If a loader process is killed mid-load, every process waiting on it wakes with an error at once. There is no orphaned future and no timeout guesswork.
- **No stop-the-world GC.** The policy, sketch and buffers live in ETS and `:atomics`, outside every process heap. A cache of a million entries makes no process's garbage collection slower.
