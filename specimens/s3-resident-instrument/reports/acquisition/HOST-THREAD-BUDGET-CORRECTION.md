# Native threaded test service-budget correction

Evidence class: **HOST_CONCURRENCY_NOT_RTOS_TIMING**. No physical target was executed and no production deadline changed.

## Preserved adverse result

Cumulative source `fabc8e62be26bc70327b16d9f9aebda055e0608e`, primary workflow run `48708343398`, Windows native job `149725076417`, failed the normal-case assertion requiring PASS, all samples processed and finish complete. The original test did not print the failing case state, so its precise mode and pending counters remain unknown. Linux native and the separate ThreadSanitizer job passed at that source. This Windows failure is retained rather than reclassified as an aggregate pass.

The test deliberately fragments transport writes to 1/7/31/129 bytes and returns zero every seventeenth call. Its old normal drain budget was 500 ms. A new optional native wait quantum makes a relevant scheduling assumption explicit: argument `16` rounds requested native sleeps and condition waits to 16 ms. This uses actual OS threads and wall time; it does not model the ESP FreeRTOS tick.

## Controlled reproduction and correction

The exact updated test, built with `-DSRI_TEST_NORMAL_DRAIN_MS=500` and argument `16`, reproduced the baseline assertion failure. The adapter reported `EXPORT_INCOMPLETE`, all 4,099 generated samples processed, zero discarded or acquisition-dropped samples, finish complete and valid conservation, with 881 raw-lane bytes pending at return. Recorded host wall time was 691,812 us. This demonstrates that an over-tight host drain allowance can trigger the same assertion while production accounting correctly exposes unfinished export. It does not establish unseen details of the original Windows run.

Normal ownership cases now allow 2,000 ms for their deliberately fragmented finite native transport. The permanently stalled export and never-finishing callback still use 40 ms; coordinator cancellation retains its separate 15/50 ms bounds. The deliberately held-callback case allows 200 ms for the source to enter the fault gate before cancellation, while keeping its 20 ms drain bound. This separates the intended ownership failure from a coarse native wake that never entered the injected fault. No production adapter source changed.

The normal-case PASS obligation, all five sample-conservation equations, raw-byte identity, frame CRC, lane accounting, incomplete-export expectations, allocation refusals and safe-restart checks remain enforced. Per-case state is now printed before assertions, so future failures retain the diagnostic evidence previously missing.

## Qualification

The current test source SHA-256 is `3e6e9fb701a6b23c70806382b78c6f18349a92bbc4ffe04f3dd1ab8fa4eda643`; unchanged production adapter SHA-256 is `58fa628f457bb316ba6b1e4a7ea7c011e71ca2301eab5ff7ffed9c25b8bee34f`.

Local GCC AddressSanitizer/UBSan and ThreadSanitizer each passed all 69 cases at the ordinary one-millisecond requested quantum and at the explicit 16-ms quantum. Each campaign executes the actual three production task entry points with native threads and includes 48 safe restarts. These results qualify host ownership and lifecycle behavior under the exercised schedules; they establish no target throughput, FreeRTOS timing or physical memory peak.

The matching JSON retains exact source and executable hashes, exit codes and complete per-case diagnostics for all four passing campaigns and the deliberately failed 500-ms reproduction. Local ASan used `ASAN_OPTIONS=detect_leaks=0` because of the executor environment; ThreadSanitizer was a separate executable. Hosted Linux/Windows/TSAN reruns remain separate evidence until their actual results are observed.

## Reproduction

Build using `tests/task-thread-shims/README.md`. Run both `./sri-tasks-threads` and `./sri-tasks-threads 16` (Windows: `sri-tasks-threads.exe` and `sri-tasks-threads.exe 16`). No environment variable is required for wait-quantum selection. The optional argument accepts integers 1 through 64.

To preserve the adverse experiment, compile the same test with `-DSRI_TEST_NORMAL_DRAIN_MS=500`, then invoke it with `16`; a nonzero baseline assertion is expected for the retained workload. Do not run this deliberately failed reproduction as a normal success gate.
