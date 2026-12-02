#include "pipeline.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#define PI 3.14159265358979323846
static lab_block blocks[LAB_SLOTS], b;
static float work[1024], power[512];
int main(void) {
    lab_queue q; lab_block *slots[LAB_SLOTS];
    for(unsigned k=0;k<LAB_SLOTS;k++)slots[k]=&blocks[k];
    assert(!lab_queue_init(&q,slots,0));assert(!lab_offer(&q,&b));
    slots[1]=slots[0];assert(!lab_queue_init(&q,slots,2));slots[1]=&blocks[1];
    assert(lab_queue_init(&q,slots,2));
    q.offered=UINT32_MAX; q.released=UINT32_MAX;
    b.first=0;assert(lab_offer(&q,&b));b.first=512;assert(lab_offer(&q,&b));
    const lab_block *p=lab_peek(&q);assert(p&&p->first==0);assert(!lab_peek(&q));
    b.first=1024;assert(!lab_offer(&q,&b));assert(p->first==0);assert(lab_release(&q));assert(!lab_release(&q));
    assert(lab_offer(&q,&b));assert(lab_peek(&q)->first==512);assert(lab_release(&q));
    assert(lab_peek(&q)->first==1024);assert(lab_release(&q));assert(!lab_peek(&q));
    assert(q.offered==q.released+q.dropped+q.used&&q.high==2&&q.dropped==1&&q.offered>UINT32_MAX);
    assert(lab_queue_init(&q,slots,8));assert(q.offered==0&&q.used==0);
    double maxerr=0;
    for(unsigned n=128;n<=512;n*=2) {
        for(unsigned j=0;j<n;j++)b.x[j]=(lab_iq){(int8_t)lround(82*cos(2*PI*17*j/n)),(int8_t)lround(82*sin(2*PI*17*j/n))};
        assert(lab_fft(b.x,n,work,power));
        for(unsigned k=0;k<n;k++){
            double re=0,im=0;
            for(unsigned j=0;j<n;j++){
                double w=(0.5-0.5*cos(2*PI*j/n))/128.0, a=-2*PI*k*j/n;
                re+=w*(b.x[j].i*cos(a)-b.x[j].q*sin(a));im+=w*(b.x[j].i*sin(a)+b.x[j].q*cos(a));
            }
            double ref=(re*re+im*im)/(n*n/4.0),err=fabs(ref-power[k]);if(err>maxerr)maxerr=err;
            assert(err<0.00001);
        }
        for(unsigned k=0;k<n;k++)if(k!=17)assert(power[17]>power[k]);
    }
    assert(!lab_fft(b.x,127,work,power));
    unsigned diffmax=0; double worst_alias=0;
    for(unsigned d=2;d<=4;d*=2){
        lab_decimator f;assert(lab_decim_init(&f,d)); double lo=0,hi=0;unsigned count=0;
        for(unsigned band=0;band<2;band++){
            lab_decim_reset(&f);unsigned outputs=0;
            for(unsigned k=0;k<8192;k++){
                double hz=band?0.40:0.04;
                lab_iq x={(int8_t)lround(90*cos(2*PI*hz*k)),(int8_t)lround(90*sin(2*PI*hz*k))},a,c;
                if(lab_decim_feed(&f,x,&a,&c)){
                    unsigned e=(unsigned)abs(a.i-c.i),z=(unsigned)abs(a.q-c.q);
                    if(z>e)e=z;
                    if(e>diffmax)diffmax=e;
                    assert(e<=1);
                    double p=(double)a.i*a.i+(double)a.q*a.q;
                    if(band)hi+=p;else lo+=p;
                    outputs++;
                }
            }
            assert(outputs==(8191-32)/d+1);
            if(!band)count=outputs;else assert(count==outputs);
        }
        assert(lo>0&&hi/lo<0.001);if(hi/lo>worst_alias)worst_alias=hi/lo;
        lab_decim_reset(&f);lab_iq a,c;assert(!lab_decim_feed(&f,(lab_iq){0,0},&a,&c));
    }
    lab_trigger t;assert(!lab_trigger_init(&t,20,10));assert(lab_trigger_init(&t,100,1000));
    for(unsigned i=0;i<200;i++)lab_trigger_feed(&t,i,(lab_iq){0,0});
    lab_trigger_feed(&t,200,(lab_iq){64,0});
    for(unsigned i=201;i<=328;i++)lab_trigger_feed(&t,i,(lab_iq){1,0});
    assert(t.complete&&t.first==72&&t.trigger==200&&t.retained==257&&t.event[128].i==64);
    assert(lab_trigger_init(&t,100,1000));for(unsigned i=0;i<200;i++)lab_trigger_feed(&t,i,(lab_iq){0,0});
    lab_trigger_feed(&t,200,(lab_iq){64,0});lab_trigger_feed(&t,202,(lab_iq){64,0});
    assert(!t.active&&!t.complete);
    printf("PASS native queue/FFT/direct DFT/FIR/trigger: max FFT abs error %.9g, Q15 code delta %u, worst alias ratio %.9g\n",maxerr,diffmax,worst_alias);
}
