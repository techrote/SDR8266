#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#define LAB_BLOCK 512u
#define LAB_SLOTS 8u
#define LAB_TAPS 33u
#define LAB_PRE 128u
#define LAB_POST 128u
#define LAB_RATE 125000u
typedef struct { int8_t i,q; } lab_iq;
typedef struct { uint64_t first; lab_iq x[LAB_BLOCK]; } lab_block;
/* Serialized ownership API; callers must serialize across cores. No DMA claims. */
typedef struct {
    lab_block *slots[LAB_SLOTS];
    unsigned capacity, head, tail, used, high;
    bool borrowed;
    uint64_t offered, dropped, released, copied_bytes;
} lab_queue;
bool lab_queue_init(lab_queue *q, lab_block *const *slots, unsigned capacity);
bool lab_offer(lab_queue *q, const lab_block *b);
const lab_block *lab_peek(lab_queue *q);
bool lab_release(lab_queue *q);
bool lab_valid_fft(unsigned n);
typedef enum { LAB_HANN=0, LAB_RECT=1 } lab_window_kind;
float lab_window_select(const lab_iq *x, unsigned n, float *work, lab_window_kind kind);
bool lab_fft_select(const lab_iq *x, unsigned n, float *work, float *power, lab_window_kind kind);
float lab_window(const lab_iq *x, unsigned n, float *work);
bool lab_fft(const lab_iq *x, unsigned n, float *work, float *power);
void lab_power(const float *work, unsigned n, float norm, float *power);
typedef struct {
    unsigned factor, pos, filled;
    uint64_t seen;
    float h[LAB_TAPS];
    int32_t hq[LAB_TAPS];
    lab_iq history[LAB_TAPS];
} lab_decimator;
bool lab_decim_init(lab_decimator *d, unsigned factor);
void lab_decim_reset(lab_decimator *d);
bool lab_decim_feed(lab_decimator *d, lab_iq x, lab_iq *fp, lab_iq *fixed);
typedef struct {
    lab_iq pre[LAB_PRE], event[LAB_PRE+1+LAB_POST];
    unsigned pos, count, retained;
    uint32_t high, low;
    uint64_t next, first, trigger;
    bool started, armed, active, complete;
} lab_trigger;
bool lab_trigger_init(lab_trigger *t, uint32_t low, uint32_t high);
void lab_trigger_feed(lab_trigger *t, uint64_t index, lab_iq x);
