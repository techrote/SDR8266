#ifndef SRI_POLICY_FREERTOS_H
#define SRI_POLICY_FREERTOS_H
/* Native policy tests only. These declarations do not emulate an RTOS. */
#include <stdint.h>
#include <stddef.h>
typedef int BaseType_t;
typedef unsigned UBaseType_t;
typedef uint32_t TickType_t;
typedef uint8_t StackType_t;
typedef struct { uintptr_t opaque[16]; } StaticTask_t;
typedef void (*TaskFunction_t)(void *);
#define pdTRUE 1
#define pdFALSE 0
#define portNUM_PROCESSORS 2
#define configMAX_PRIORITIES 25
#endif
