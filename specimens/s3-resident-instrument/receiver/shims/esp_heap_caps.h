#ifndef SRI_TEST_HEAP_CAPS_H
#define SRI_TEST_HEAP_CAPS_H
#include <stddef.h>
#define MALLOC_CAP_INTERNAL 1u
#define MALLOC_CAP_8BIT 2u
#define MALLOC_CAP_SPIRAM 4u
void *heap_caps_calloc(size_t,size_t,unsigned);
void *heap_caps_aligned_alloc(size_t,size_t,unsigned);
size_t heap_caps_get_free_size(unsigned);
void sri_test_free(void *);
#define free sri_test_free
#endif
