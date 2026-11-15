* [[Home]]
* [[Design]]
  * [Big picture](Design#the-big-picture)
  * [Read buffer](Design#read-buffer-record-dont-reorder)
  * [Write events](Design#write-events-never-lose-a-write)
  * [Maintenance](Design#one-process-instead-of-a-lock)
  * [Partitions](Design#partitions-more-than-one-maintenance-process)
  * [W-TinyLFU](Design#eviction-w-tinylfu)
  * [Loading](Design#loading-one-load-per-miss)
* [[BEAM Limitations]]
* [[Benchmarks]]
  * [Reads](Benchmarks#reads)
  * [Writes](Benchmarks#writes)
  * [Hit rate](Benchmarks#hit-rate)
  * [Staying bounded](Benchmarks#staying-bounded)

**Elsewhere**
* [Repository](https://github.com/wfgilman/theine)
* [Specs](https://github.com/wfgilman/theine/tree/main/specs)
* [Caffeine's wiki](https://github.com/ben-manes/caffeine/wiki)
