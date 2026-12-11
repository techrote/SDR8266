#ifndef SRI_RX_COOPERATIVE_H
#define SRI_RX_COOPERATIVE_H
#include "sri_cooperative.h"
#include <stddef.h>
#include <stdint.h>
/* Preparation is before radio start. All active-capture calls are IRAM and
 * use internal memory; begin/finish require the existing receiver lifecycle. */
bool sri_rx_prepare(void);
bool sri_rx_begin(bool enabled);
SRI_COOP_HOT void sri_rx_offer(uint64_t,const int8_t *,uint16_t,uint16_t);
SRI_COOP_HOT bool sri_rx_pending(void);
SRI_COOP_HOT uint32_t sri_rx_budget_cycles(void);
SRI_COOP_HOT void sri_rx_service(void);
void sri_rx_finish(uint32_t capture_status,uint64_t capture_us);
size_t sri_rx_result(char *,size_t);
#endif
