# Native SDK policy boundary

`test_tasks_policy.c` compiles and executes the real `idf/sri_tasks.c`, `common/sri_pipeline.c` and `common/sri_wire.c`. These headers provide only the declarations needed to bind deterministic heap, time, event and task-creation policies supplied by the test. They are not used by target firmware and do not emulate FreeRTOS scheduling or physical memory.

The campaign verifies exact source/queue/consumer conservation, source callback failure, invalid reply size/generation/source identity, completed-but-rejected sample blocks, processing failure, malformed output records, invalid transport writes, sustained backpressure, bounded finish retries, finish timeout, every sequential allocation refusal site, explicit SRAM/PSRAM/hybrid allocation placement, exact-2-MiB PSRAM admission, free/largest-block refusal, event/task creation refusal, paced deadline, safe restart using aliased config/ops, and the rule that unquiesced tasks retain allocations and refuse restart.

A false source callback may have partially filled its destination. Those contents are unknown and never counted as a completed generated block. A true callback with wrong count/generation/source label is an invalid reply. A valid-size completed block subsequently rejected by queue continuity/configuration checks is counted in `generated_samples` and `source_rejected_samples`. These are distinct from admitted queue-full drops and processor discards.

For a quiescent completed snapshot:

```
source_calls = generated_blocks + source_callback_failures + source_invalid_replies
generated_samples = offered_samples + source_rejected_samples
offered_samples = published_samples + dropped_samples
published_samples = consumed_samples + acquisition_pending_samples
consumed_samples = processed_samples + discarded_samples
```

Thus `generated_samples = processed_samples + discarded_samples + dropped_samples + source_rejected_samples + acquisition_pending_samples`. The pending count is an exact sum of retained slot counts; it is not estimated from block count. `STUCK_HELD` has no safe owner-statistics snapshot and cannot establish this equation. Invalid transport writes invalidate transport accounting; their failure must not be interpreted as a successful accounted run.

Build locally with `cc -std=c11 -O2 -Wall -Wextra -Werror -I specimens/s3-resident-instrument/tests/task-shims specimens/s3-resident-instrument/idf/sri_tasks.c specimens/s3-resident-instrument/common/sri_pipeline.c specimens/s3-resident-instrument/common/sri_wire.c specimens/s3-resident-instrument/tests/test_tasks_policy.c -o sri-tasks-policy-test`. The acquisition native workflow additionally runs GCC/Clang ASan/UBSan and Windows MSVC `/W4 /WX`.
