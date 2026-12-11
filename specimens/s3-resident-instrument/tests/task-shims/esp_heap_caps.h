#ifndef SRI_POLICY_HEAP_H
#define SRI_POLICY_HEAP_H
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#define MALLOC_CAP_INTERNAL 1u
#define MALLOC_CAP_8BIT 2u
#define MALLOC_CAP_SPIRAM 4u
void *heap_caps_calloc(size_t count, size_t bytes, uint32_t caps);
size_t heap_caps_get_free_size(uint32_t caps);
size_t heap_caps_get_largest_free_block(uint32_t caps);
size_t heap_caps_get_minimum_free_size(uint32_t caps);
void sri_policy_free(void *pointer);
/* The real IDF heap supports standard free() on capability allocations. This
 * test substitution records those calls and then invokes native free(). */
#define free(pointer) sri_policy_free(pointer)
#endif
