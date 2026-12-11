#ifndef SRI_ATOMIC_H
#define SRI_ATOMIC_H
#include <stdint.h>
/* Only 32-bit publication cursors are shared. All statistics have one owner and
 * may be read only after quiescence; this avoids non-lock-free 64-bit atomics on
 * LX7. There is no volatile-only cross-core publication. */
#ifdef _MSC_VER
#include <intrin.h>
typedef volatile long sri_atomic_u32;
static __inline uint32_t sri_atomic_load(const sri_atomic_u32 *p) {
    return (uint32_t)_InterlockedCompareExchange((volatile long *)p, 0, 0);
}
static __inline void sri_atomic_store(sri_atomic_u32 *p, uint32_t v) {
    (void)_InterlockedExchange(p, (long)v);
}
#else
typedef uint32_t sri_atomic_u32;
static inline uint32_t sri_atomic_load(const sri_atomic_u32 *p) {
    return __atomic_load_n(p, __ATOMIC_ACQUIRE);
}
static inline void sri_atomic_store(sri_atomic_u32 *p, uint32_t v) {
    __atomic_store_n(p, v, __ATOMIC_RELEASE);
}
#endif
#endif
