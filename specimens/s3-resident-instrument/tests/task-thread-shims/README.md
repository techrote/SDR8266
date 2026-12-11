# Production task adapter with actual host threads

`test_tasks_threads.c` compiles the unchanged `idf/sri_tasks.c`, acquisition queue and framed exporter against this narrow SDK boundary. The production acquisition, processing and export task entry points execute concurrently as three real pthreads or Windows threads. This extends the deterministic `task-shims` policy tests; it does not replace their distinct accounting and allocation cases.

The evidence class is **`HOST_CONCURRENCY_NOT_RTOS_TIMING`**. The shim implements only the contracts needed to exercise publication, event wakeups, parking, deletion and ownership. It does not model FreeRTOS scheduling, ESP core affinity, priority inheritance, interrupt-disabled receiver behavior, cache contention, native heap domains or physical memory. Declared ESP worker stacks are tracked allocation/ownership tokens; the native OS supplies the actual executing stacks. The stack-watermark response is zero/unavailable and is never a target stack measurement.

Each worker parks in `vTaskSuspend()` with its state protected by a native mutex. The coordinator observes suspended state under that mutex, requests deletion, joins the native thread and only then frees the caller-owned memory. Event bits use a mutex and condition variable. Production queue publication and lifecycle flags remain the actual acquire/release atomic implementation; the test does not replace those with a global lock. Deliberate pauses use native time solely to drive finite policies, not to estimate embedded throughput.

The 69 cases cover normal concurrent ownership, partial transport writes, temporary and sustained export backpressure, slow processing with exact acquisition drops, source failure and invalid replies, processing failure, invalid transport acceptance, finish retries and timeout, explicit discontinuity epochs, event and each task-creation refusal, 48 safe restarts after an initial execution, coordinator deadline cancellation, all three worker-stack allocation-refusal sites, and a genuinely blocked source callback.

Normal ownership cases allow 2,000 ms for draining their finite deliberately fragmented/paused native transport. Their purpose is lifecycle integrity rather than a one-millisecond native-timer assumption. Deliberate incomplete-export and cancellation cases keep separate short deadlines. Per-case diagnostics retain actual status, conservation counters, finish state, pending bytes and host elapsed time before a failure can abort the campaign.

All completed cases independently reconcile the five sample-conservation equations. Captured complete output frames are CRC-decoded and every raw byte is checked against the original absolute-index generator above 2^53. Lane sequence progression, accepted byte/record counts and the final finish record are checked after owner quiescence. Queue losses and host timings may vary with native thread scheduling; exact loss counts are not hard-coded as a success condition.

The deliberately held callback is a fault injection that violates the required finite-callback contract. It proves that `STUCK_HELD` preserves live allocations, withholds an unsafe statistics snapshot and refuses restart. Only after the test releases its external gate and independently observes all owners parked does test-only teardown join and free them. That teardown is not a production recovery API and does not authorize freeing an application context that remains stuck.

Build with GCC or Clang:

```sh
cc -std=c11 -O2 -g -Wall -Wextra -Werror \
  -I specimens/s3-resident-instrument/tests/task-thread-shims \
  specimens/s3-resident-instrument/idf/sri_tasks.c \
  specimens/s3-resident-instrument/common/sri_pipeline.c \
  specimens/s3-resident-instrument/common/sri_wire.c \
  specimens/s3-resident-instrument/tests/test_tasks_threads.c \
  -pthread -o sri-tasks-threads
./sri-tasks-threads
./sri-tasks-threads 16
```

The optional integer argument rounds requested native waits up to that many milliseconds (1–64). The mandatory 16-ms run deliberately stresses coarse host wait granularity while retaining real threads and the production atomic queues. It is not an ESP RTOS tick model. Compiling with `-DSRI_TEST_NORMAL_DRAIN_MS=500` and invoking `16` reproduces the earlier over-tight host-test budget: the adapter reports complete sample processing with explicitly pending export, and the unchanged baseline PASS assertion fails. This adverse result is preserved separately; increasing the normal host-test service allowance changes no production deadline, loss accounting, CRC check or refusal policy.

The narrow qualification workflow runs GCC/Clang AddressSanitizer and UndefinedBehaviorSanitizer, a separate ThreadSanitizer run, and a Windows MSVC `/W4 /WX` executable. The target firmware does not include this directory.
