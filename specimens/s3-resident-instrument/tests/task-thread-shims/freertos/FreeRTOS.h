#ifndef SRI_THREAD_FREERTOS_H
#define SRI_THREAD_FREERTOS_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "../native_threads.h"
typedef int BaseType_t;
typedef unsigned UBaseType_t;
typedef uint32_t TickType_t;
typedef uint8_t StackType_t;
typedef void (*TaskFunction_t)(void *);
typedef struct {
    sri_test_thread thread;
    sri_test_mutex mutex;
    sri_test_condition wake;
    TaskFunction_t function;
    void *argument;
    int state;
    bool deletion_requested;
} StaticTask_t;
#define pdTRUE 1
#define pdFALSE 0
#define portNUM_PROCESSORS 2
#define configMAX_PRIORITIES 25
#endif
