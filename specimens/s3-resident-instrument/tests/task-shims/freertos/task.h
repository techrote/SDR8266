#ifndef SRI_POLICY_TASK_H
#define SRI_POLICY_TASK_H
#include "FreeRTOS.h"
typedef void *TaskHandle_t;
typedef enum { eRunning, eReady, eBlocked, eSuspended, eDeleted, eInvalid } eTaskState;
TaskHandle_t xTaskCreateStaticPinnedToCore(TaskFunction_t function, const char *name,
    uint32_t stack_bytes, void *argument, UBaseType_t priority, StackType_t *stack,
    StaticTask_t *control, BaseType_t core);
void vTaskDelete(TaskHandle_t task);
void vTaskDelay(TickType_t ticks);
void vTaskSuspend(TaskHandle_t task);
UBaseType_t uxTaskGetStackHighWaterMark(TaskHandle_t task);
eTaskState eTaskGetState(TaskHandle_t task);
#endif
