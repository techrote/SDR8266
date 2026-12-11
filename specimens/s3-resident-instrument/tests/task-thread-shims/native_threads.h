#ifndef SRI_NATIVE_THREADS_H
#define SRI_NATIVE_THREADS_H
/* Host ownership qualification only; no core affinity, priorities, ESP stack
 * layout, cache behavior, interrupt semantics or RTOS scheduling is modeled. */
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <process.h>
typedef CRITICAL_SECTION sri_test_mutex;
typedef CONDITION_VARIABLE sri_test_condition;
typedef HANDLE sri_test_thread;
#else
#include <pthread.h>
typedef pthread_mutex_t sri_test_mutex;
typedef pthread_cond_t sri_test_condition;
typedef pthread_t sri_test_thread;
#endif
void sri_test_mutex_init(sri_test_mutex *mutex);
void sri_test_mutex_destroy(sri_test_mutex *mutex);
void sri_test_lock(sri_test_mutex *mutex);
void sri_test_unlock(sri_test_mutex *mutex);
void sri_test_condition_init(sri_test_condition *condition);
void sri_test_condition_destroy(sri_test_condition *condition);
void sri_test_broadcast(sri_test_condition *condition);
void sri_test_wait(sri_test_condition *condition, sri_test_mutex *mutex, unsigned milliseconds);
void sri_test_sleep(unsigned milliseconds);
#endif
