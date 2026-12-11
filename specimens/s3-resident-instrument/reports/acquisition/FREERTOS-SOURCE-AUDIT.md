# Finite task cleanup: exact pinned kernel audit

**Evidence class: source review plus portable policy tests, not target scheduler execution.**

The resident task adapter admits all queues, task stacks and controls before opening the start gate. Each worker publishes its final state and then suspends. The coordinator reads owner statistics and frees task storage only after all workers have published completion and `eTaskGetState()` reports `eSuspended`. If a callback remains active beyond the stop/grace interval, the result is `STUCK_HELD`; storage and context remain alive and a restart is refused.

## Why suspension is sufficient at this SDK pin

The audited SDK is ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the retained 5.5.5 source. Its [FreeRTOS tasks.c](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/freertos/FreeRTOS-Kernel/tasks.c), Git blob `ee5b800eabd136efded02fdcfb179f6a07ef4495`, establishes the relevant behavior:

1. `taskIS_CURRENTLY_RUNNING()` checks both current-task pointers in the dual-core build.
2. `eTaskGetState()` holds the kernel lock while first checking that predicate. A task still running on either core is reported as running, even around the suspend transition. Only a nonrunning task on the suspended list, without a notification wait, is reported as suspended.
3. `vTaskDelete()` checks whether the task is currently running under the same kernel lock. Deleting a nonrunning, suspended task performs `prvDeleteTCB()` synchronously; running-task deletion instead uses deferred idle cleanup.
4. For statically supplied stack and TCB storage, `prvDeleteTCB()` performs cleanup without freeing the caller-owned storage. The adapter may free its admitted stack after the completed `vTaskDelete()` returns.

The audit also inspected [the pinned Xtensa port cleanup](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/freertos/FreeRTOS-Kernel/portable/xtensa/port.c), Git blob `5b8659d8962884643abd38907fad4d23a6d359e6`, and the IDF additions header. No extra polling of a remote current-task handle is needed to close the hypothesized suspend-before-context-switch race at this pin.

## Assumptions and limits

No external component may resume or delete these private workers. Callback functions must be finite, may not retain borrowed pointers, and must obey the transport's nonblocking prefix-write contract. This source argument does not qualify target scheduling, stack use, interrupt latency, PSRAM contention, or physical USB service. It also does not make the separate interrupt-disabled receiver compatible with these FreeRTOS tasks during active capture.

The sequential policy laboratory executes the actual `sri_tasks_run()` implementation against deterministic time, heap and task-creation shims. Its failure and conservation assertions validate adapter decisions and refusal handling; they are not an emulation of the Xtensa kernel or proof of multicore timing. Real owner/consumer ordering is separately exercised by the portable SPSC thread tests, while actual IDF builds establish compiler/SDK compatibility.
