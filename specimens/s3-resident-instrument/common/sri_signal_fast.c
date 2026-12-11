#include "sri_signal_fast.h"
#include <math.h>
#include <string.h>

static const double tau=6.283185307179586476925286766559;
static int reference_code(double base,unsigned noise) {
    /* Match the retained analytic source's operation order and half-away
     * rounding exactly; this executes only while preparing the tiny table. */
    double value=base+((double)noise/32767.5-1.0);
    long code=lround(value);
    return code>127?127:code< -128?-128:(int)code;
}
static bool prepare(sri_signal_quantizer *q,double base) {
    int first=reference_code(base,0),last=reference_code(base,65535);
    if(last<first || last-first>3) return false;
    q->first_code=(int16_t)first;
    for(unsigned step=0;step<3;step++) {
        unsigned low=0,high=65536;
        while(low<high) {
            unsigned mid=low+(high-low)/2;
            if(reference_code(base,mid)>first+(int)step) high=mid;
            else low=mid+1;
        }
        q->threshold[step]=low;
    }
    return true;
}
bool sri_signal_fast_init(sri_signal_fast *s,sri_signal_kind kind) {
    if(!s || (kind!=SRI_SIGNAL_EVENT && kind!=SRI_SIGNAL_MULTITONE)) return false;
    memset(s,0,sizeof(*s));s->kind=kind;
    unsigned levels=kind==SRI_SIGNAL_EVENT?2u:1u;
    for(unsigned level=0;level<levels;level++)for(unsigned phase=0;phase<25;phase++) {
        double i,q;
        if(kind==SRI_SIGNAL_EVENT) {
            double angle=tau*2.0*(double)phase/25.0;
            double amplitude=level?85:1.5;
            i=amplitude*cos(angle);q=amplitude*sin(angle);
        } else {
            double p=tau*(double)phase/25.0;
            i=62*cos(2*p)+21*cos(-4*p)+9*cos(6*p);
            q=62*sin(2*p)+21*sin(-4*p)+9*sin(6*p);
        }
        if(!prepare(&s->table[level][phase][0],i) ||
           !prepare(&s->table[level][phase][1],q)) return false;
    }
    s->initialized=true;return true;
}
static uint32_t mix(uint32_t x) {
    x^=x>>16;x*=0x7feb352du;x^=x>>15;x*=0x846ca68bu;return x^(x>>16);
}
static int8_t lookup(const sri_signal_quantizer *q,unsigned noise) {
    int value=q->first_code+(int)(noise>=q->threshold[0])+
        (int)(noise>=q->threshold[1])+(int)(noise>=q->threshold[2]);
    return (int8_t)value;
}
bool sri_signal_fast_generate(const sri_signal_fast *s,uint32_t seed,uint32_t rate,
                             uint64_t first,sri_iq8 *out,unsigned count) {
    if(!s || !s->initialized || !out || !rate || !count ||
       first>UINT64_MAX-(count-1u)) return false;
    unsigned phase=(unsigned)(first%25u);
    uint32_t position=(uint32_t)(first%rate),begin=rate/4u,end=begin+rate/20u;
    for(unsigned j=0;j<count;j++) {
        uint64_t n=first+j;
        uint32_t h=mix((uint32_t)n^(uint32_t)(n>>32)^seed);
        unsigned level=s->kind==SRI_SIGNAL_EVENT && position>=begin && position<end?1u:0u;
        const sri_signal_quantizer *table=s->table[level][phase];
        out[j].i=lookup(&table[0],h&65535u);out[j].q=lookup(&table[1],h>>16);
        if(++phase==25)phase=0;
        if(++position==rate)position=0;
    }
    return true;
}
