#pragma once
#include "spectral.h"
typedef enum { LAB_RAW, LAB_SPECTRAL, LAB_MULTIRATE, LAB_TRIGGERED, LAB_HYBRID } lab_resident_mode;
typedef enum { LAB_RAW_PAIRS, LAB_DECIM_PAIRS, LAB_SPECTRAL_CODES, LAB_EVENT_PAIRS, LAB_STATS } lab_result_kind;
typedef struct {
    lab_result_kind kind;
    uint64_t first, samples;
    unsigned stride, count;
    const void *data; /* borrowed synchronously, never retained by processor */
    size_t bytes;
    unsigned peak;
    double band;
} lab_result;
typedef bool (*lab_sink)(void *context,const lab_result *result);
typedef struct {
    lab_resident_mode mode;
    lab_window_kind window;
    unsigned n, filled;
    bool started, faulted, event_sent;
    uint64_t origin,next,inputs,refused_feeds,observations,accepted,rejected;
    uint64_t payload_bytes,accepted_bytes,rejected_bytes,energy,stats_energy;
    lab_decimator decim;
    lab_trigger trigger;
    lab_spectral spectrum;
    lab_iq partial[512];
    float scratch[1024],power[512];
    uint8_t codes[512];
    unsigned q15_delta;
} lab_resident;
bool lab_resident_init(lab_resident *s,lab_resident_mode mode,unsigned n,lab_window_kind window,unsigned factor);
/* Contiguous chunks 1..512 pairs. A gap is refused without consuming input.
   A sink refusal is accounted atomically per observation; processing continues.
   Reinitialize explicitly to start a different segment. */
bool lab_resident_feed(lab_resident *s,uint64_t first,const lab_iq *x,unsigned count,lab_sink sink,void *context);
