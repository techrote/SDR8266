// SPDX-License-Identifier: MIT
#ifndef BYTEBANG_ESP8266_ELAPSED_CLOCK_H
#define BYTEBANG_ESP8266_ELAPSED_CLOCK_H
#include <stdint.h>

namespace bytebang_esp8266 {
// Single interrupt writer for halt(); main-loop start/acknowledge require the
// SLC interrupt to be masked. Unsigned subtraction handles the 32-bit wrap.
// Force tiny accessors inline so the interrupt never calls flash-resident code.
struct ElapsedClock {
    volatile uint32_t started=0, halted=0;
    volatile bool active=false, pending=false;
    __attribute__((always_inline)) inline void start(uint32_t now) {
        started=halted=now;pending=false;active=true;
    }
    __attribute__((always_inline)) inline void halt(uint32_t now) {
        if(active) {halted=now;active=false;pending=true;}
    }
    __attribute__((always_inline)) inline uint32_t elapsed(uint32_t now) const {
        return (active ? now : halted)-started;
    }
    __attribute__((always_inline)) inline void acknowledge() {pending=false;}
};
}
#endif
