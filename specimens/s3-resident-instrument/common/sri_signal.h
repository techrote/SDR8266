#ifndef SRI_SIGNAL_H
#define SRI_SIGNAL_H
#include "sri_types.h"
typedef enum { SRI_SIGNAL_EVENT=0,SRI_SIGNAL_TONE,SRI_SIGNAL_MULTITONE,SRI_SIGNAL_NOISE,
 SRI_SIGNAL_CHIRP,SRI_SIGNAL_AM,SRI_SIGNAL_FM,SRI_SIGNAL_CLIPPED,SRI_SIGNAL_COUNT } sri_signal_kind;
bool sri_signal_parse(const char *,sri_signal_kind *);
const char *sri_signal_name(sri_signal_kind);
void sri_signal_generate(sri_signal_kind kind,uint32_t seed,uint32_t rate,
                         uint64_t first,sri_iq8 *out,unsigned count);
#endif
