#include "resident.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
#define TOTAL 8193u
static lab_iq data[TOTAL];
static lab_resident a,b;
typedef struct {uint64_t bytes;uint32_t hash;unsigned kinds[5];bool refuse;} capture;
static bool collect(void *context,const lab_result *r){
    capture *c=context;const uint8_t *p=r->data;
    c->kinds[r->kind]++;
    for(size_t i=0;i<r->bytes;i++)c->hash=(c->hash^p[i])*16777619u;
    c->bytes+=r->bytes;
    return !c->refuse;
}
int main(void){
    for(unsigned i=0;i<TOTAL;i++){
        if(i>=2400&&i<2600)data[i]=(lab_iq){90,-42};
        else if(i>=4000)data[i]=(lab_iq){(int8_t)((int)(i%101)-50),(int8_t)((int)(i%91)-45)};
    }
    unsigned checks=0;
    for(unsigned mode=LAB_RAW;mode<=LAB_HYBRID;mode++){
        for(unsigned n=128;n<=512;n*=4){
            capture ca={0},cb={0};
            assert(lab_resident_init(&a,(lab_resident_mode)mode,n,LAB_HANN,4));
            assert(lab_resident_init(&b,(lab_resident_mode)mode,n,LAB_HANN,4));
            for(unsigned at=0;at<TOTAL;){
                unsigned k=TOTAL-at<512?TOTAL-at:512;
                assert(lab_resident_feed(&a,100+at,data+at,k,collect,&ca));at+=k;
            }
            for(unsigned at=0;at<TOTAL;){
                unsigned k=(at%211)+1;if(k>TOTAL-at)k=TOTAL-at;
                assert(lab_resident_feed(&b,100+at,data+at,k,collect,&cb));at+=k;
            }
            assert(ca.bytes==cb.bytes&&ca.hash==cb.hash&&a.energy==b.energy&&a.inputs==TOTAL&&b.inputs==TOTAL);
            assert(a.accepted_bytes+a.rejected_bytes==a.payload_bytes&&a.accepted_bytes==ca.bytes);
            if(mode==LAB_RAW)assert(ca.bytes==2u*TOTAL);
            if(mode==LAB_MULTIRATE)assert(ca.bytes==2u*((TOTAL-1-32)/4+1)&&a.q15_delta<=1);
            if(mode==LAB_SPECTRAL||mode==LAB_HYBRID){
                assert(a.spectrum.windows==TOTAL/n&&a.filled==TOTAL%n);
                assert(ca.kinds[LAB_SPECTRAL_CODES]==TOTAL/(4u*LAB_BLOCK));
                assert(memcmp(a.spectrum.mean,b.spectrum.mean,n*sizeof(float))==0);
            }
            if(mode==LAB_TRIGGERED||mode==LAB_HYBRID)assert(ca.kinds[LAB_EVENT_PAIRS]==1&&a.trigger.first==2372&&a.trigger.retained==257);
            if(mode==LAB_HYBRID)assert(ca.kinds[LAB_STATS]==1);
            assert(!lab_resident_feed(&a,a.next+1,data,1,collect,&ca)&&a.refused_feeds==1&&a.inputs==TOTAL);
            cb.refuse=true;
            if(mode==LAB_RAW){
                assert(lab_resident_feed(&b,b.next,data,1,collect,&cb));
                assert(b.rejected==1&&b.rejected_bytes==2&&b.payload_bytes==b.accepted_bytes+b.rejected_bytes);
            }
            checks++;
        }
    }
    printf("PASS resident %u partition comparisons; state bytes %zu; no physical timing\n",checks,sizeof(lab_resident));
    return 0;
}
