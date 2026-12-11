# Final-source task lifecycle qualification

**Source:** `062123a97105ba2ab1595f95bd68c6a6e115a0b9`  
**Tree:** `3ef5ab0e647795ab92b6659d0c4d61e219a48ff7`  
**Evidence class:** HOST_CONCURRENCY_NOT_RTOS_TIMING.

The unchanged production task adapter, acquisition queue and framed exporter were compiled and executed with three real native worker threads. The 69-scenario campaign passed at ordinary and explicitly coarse 16-ms wait quanta in the final source's Linux ASan/UBSan, Windows MSVC and separate Linux ThreadSanitizer jobs. These are six executions of the same scenario set, not 414 independently designed tests. No target was run.

| Primary workflow 48709853096 job | Ordinary waits | Coarse 16-ms waits | Observed result |
|---|---|---|---|
| Linux native 149730123853 | 69 cases | 69 cases | PASS under AddressSanitizer/UBSan |
| Windows native 149730123823 | 69 cases | 69 cases | PASS with MSVC /W4 /WX |
| ThreadSanitizer 149730123777 | 69 cases | 69 cases | PASS; no race report in the exercised schedules |

## Ownership exercised

The actual acquisition, processing and export entry points execute as three pthreads or Windows threads against a narrow SDK boundary. Native mutexes/condition variables implement event wait and task-state observation; the production queue acquire/release atomics are unchanged. Each worker parks, the coordinator observes that state under the shim's native lock, deletion joins the actual OS thread, then caller-owned storage is freed. The shim does not replace the entire pipeline with one lock.

The cases cover normal processing and fragmented writes; temporary and permanent host stalls; finish retries and refusal; queue exhaustion under slow processing; invalid source replies, source failure, processing failure and invalid transport acceptance; explicit gaps; event/task creation refusal; all three worker-stack allocation-refusal sites; coordinator cancellation; 48 safe restarts after an initial run; and a genuinely held source callback. The held callback deliberately violates the finite-callback contract. It must return STUCK_HELD without freeing shared storage or claiming a safe snapshot, and restart must remain refused. Test-only gate release and teardown are not a production recovery API.

Completed cases reconcile generated = offered + rejected, offered = published + acquisition-dropped, published = consumed + pending, and consumed = processed + discarded, as well as source-call outcomes. Variable block sizes prevent blocks-times-fixed-size shortcuts. Processed counts fully successful callback blocks; discarded includes a whole failed block even if a prior graph stage already consumed part of it. Failed blocks are never blindly retried.

Every captured complete raw frame is CRC-decoded and compared byte-for-byte with its original absolute-index generator above 2^53. Final partial transport tails are retained as incomplete when bytes remain. Lane sequence, enqueued/accepted record counts and finish emission are checked after quiescence. Exact loss totals can vary with native scheduling; the test requires exact conservation of the observed totals rather than a fabricated fixed loss count.

## Preserved failure and correction

The fifth source `fabc8e62be26bc70327b16d9f9aebda055e0608e` failed its Windows normal-case PASS assertion in run 48708343398/job149725076417. Its older harness did not print case state, so the exact original mode and counters remain unknown. A controlled 16-ms wait experiment with the old 500-ms normal drain allowance reproduced the assertion with all 4,099 samples processed, zero acquisition loss, valid accounting, finish complete and 881 export bytes still pending. The adapter accurately reported EXPORT_INCOMPLETE.

The correction gives only normal native ownership cases a 2,000-ms drain allowance. Deliberate incomplete/cancel cases retain their own short limits; the held-callback case gets enough start allowance to enter its intended fault gate. Production task deadlines and source files are unchanged. Per-case diagnostics now precede assertions. The causal report and local before/after logs remain in `HOST-THREAD-BUDGET-CORRECTION.md` and `host-thread-budget-qualification.json`; the independently hosted b64 correction is retained in `host-thread-budget-hosted.json`. The fifth workflow's failure is not retrospectively changed to PASS.

## Exact receipts and executable checks

`final-lifecycle-062123.json` retains the exact final source/tree, job identities and decoded-log SHA-256 values, all six summary rows, compile commands, native receipt digests and seventeen relevant source/header dependencies for each operating system. Linux checked-out bytes match Git blobs directly. Windows sources match the explicit LF-to-CRLF checkout transform; both canonical Git and exact checked-out hashes are retained. No hash mismatch is silently discarded.

The Linux native artifact is 16484734194, SHA-256 `1903dfc62548d51213221be1a38267e3d002bbc88a5cfb0022f9ad460add10c6`. Its actual task-test executable is SHA-256 `563695e1df657bf79734225b6e4735281872b37dd28043fd9218f2bc29a47573`. The portable Windows artifact 16484664302 contains the exact native build receipt; its archive SHA-256 is `cfe080b6bd78bb2b84d9ccfebf327255601dcb7f7de4b626234895fe3dcbdec9`. The Windows task-test executable was not separately downloaded; its successful hosted runs, receipt, dependencies and compile command were inspected.

The ThreadSanitizer artifact is 16484589264, SHA-256 `7cc1f379afa1ae52f01f1b5360cb66e4c55f7f01880a3fc92f6178c529a99c27`; its actual task executable is SHA-256 `8eb6b7d89d64917716851b187534b29d6509a30009422e20a984980a659f51f9`. SOURCE.txt matches the exact final commit. Symbol inspection confirms actual TSAN read/write/atomic instrumentation, pthread create/join and the production source/process/export task functions. The ASan/UBSan executable likewise contains its sanitizer imports and the actual production task entry point. The result is based on executed instrumented binaries, not a linked-library label alone.

## Qualification boundary and local continuation

Native thread scheduling does not reproduce Xtensa priorities, core affinity, interrupt masking, cache/PSRAM contention, actual FreeRTOS deletion semantics or target stack use. The declared ESP worker stacks are ownership tokens in the host shim; the OS supplies executing host stacks. A clean TSAN run covers its exercised schedules and does not prove absence of every possible target race.

Finite deadlines depend on finite callbacks. A sequential run cannot preempt a blocked callback; a concurrent stuck callback preserves allocations until an external reset. Export priorities apply between complete records and cannot preempt a partially written raw frame without corrupting the stream. USB-driver acceptance remains distinct from a host CRC receipt.

The next local stage is the existing radio-disabled target benchmark sequence: establish current board/memory identity and owner restoration baseline, compare sequential/concurrent generated workloads, collect source timing and queue/lane distributions, verify heap admission and cumulative minima, then compare delivered records with the independent host decoder. The separately gated receive candidate retains its own original guards and requires its later applicable local approval. No historical COM assignment, RF activation or physical success is inferred from these host results.
