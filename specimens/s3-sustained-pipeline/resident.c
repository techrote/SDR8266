#include "resident.h"
#include <stdlib.h>
#include <string.h>
bool lab_resident_init(lab_resident *s,lab_resident_mode mode,unsigned n,lab_window_kind window,unsigned factor){
    if(!s)return false;
    memset(s,0,sizeof(*s));s->faulted=true;
    if(mode<LAB_RAW||mode>LAB_HYBRID||(window!=LAB_HANN&&window!=LAB_RECT)||
       (n!=128&&n!=512)||!lab_decim_init(&s->decim,factor)||
       !lab_trigger_init(&s->trigger,100,1000)||!lab_spectral_init(&s->spectrum,n))return false;
    s->mode=mode;s->window=window;s->n=n;s->faulted=false;return true;
}
static void offer(lab_resident *s,lab_sink sink,void *ctx,lab_result result){
    s->observations++;s->payload_bytes+=result.bytes;
    if(sink(ctx,&result)){s->accepted++;s->accepted_bytes+=result.bytes;}
    else{s->rejected++;s->rejected_bytes+=result.bytes;}
}
bool lab_resident_feed(lab_resident *s,uint64_t first,const lab_iq *x,unsigned count,lab_sink sink,void *ctx){
    if(!s)return false;
    if(s->faulted||!s->n||!x||!sink||!count||count>LAB_BLOCK||
       first>UINT64_MAX-count||s->inputs>UINT64_MAX/32768-count||
       (s->started&&first!=s->next)){s->refused_feeds++;return false;}
    if(!s->started){s->origin=first;s->started=true;s->next=first;}
    if(s->mode==LAB_RAW)offer(s,sink,ctx,(lab_result){.kind=LAB_RAW_PAIRS,.first=first,.samples=count,.stride=1,.count=count,.data=x,.bytes=count*sizeof(*x)});
    for(unsigned j=0;j<count;j++){
        uint64_t index=first+j;
        lab_iq sample=x[j];
        uint64_t e=(uint64_t)((int)sample.i*sample.i+(int)sample.q*sample.q);
        s->inputs++;s->next=index+1;s->energy+=e;s->stats_energy+=e;
        if(s->mode==LAB_MULTIRATE){
            lab_iq fp,fixed;
            if(lab_decim_feed(&s->decim,sample,&fp,&fixed)){
                unsigned d=(unsigned)abs(fp.i-fixed.i),q=(unsigned)abs(fp.q-fixed.q);
                if(q>d)d=q;
                if(d>s->q15_delta)s->q15_delta=d;
                offer(s,sink,ctx,(lab_result){.kind=LAB_DECIM_PAIRS,.first=index,.samples=1,.stride=s->decim.factor,.count=1,.data=&fixed,.bytes=sizeof(fixed)});
            }
        }
        if(s->mode==LAB_SPECTRAL||s->mode==LAB_HYBRID){
            s->partial[s->filled++]=sample;
            if(s->filled==s->n){
                if(!lab_fft_select(s->partial,s->n,s->scratch,s->power,s->window)||
                   !lab_spectral_add(&s->spectrum,s->power)){s->faulted=true;return false;}
                s->filled=0;
            }
            if(s->inputs%(4u*LAB_BLOCK)==0){
                unsigned peak;double band;
                if(!lab_spectral_summary(&s->spectrum,0,s->n/8,&peak,&band,s->codes)){s->faulted=true;return false;}
                offer(s,sink,ctx,(lab_result){.kind=LAB_SPECTRAL_CODES,.first=s->origin,.samples=s->inputs,.stride=1,.count=s->n,.data=s->codes,.bytes=s->n,.peak=peak,.band=band});
            }
        }
        if(s->mode==LAB_TRIGGERED||s->mode==LAB_HYBRID){
            lab_trigger_feed(&s->trigger,index,sample);
            if(s->trigger.complete&&!s->event_sent){
                s->event_sent=true;
                offer(s,sink,ctx,(lab_result){.kind=LAB_EVENT_PAIRS,.first=s->trigger.first,.samples=s->trigger.retained,.stride=1,.count=s->trigger.retained,.data=s->trigger.event,.bytes=s->trigger.retained*sizeof(lab_iq)});
            }
        }
        if(s->mode==LAB_HYBRID&&s->inputs%(16u*LAB_BLOCK)==0){
            offer(s,sink,ctx,(lab_result){.kind=LAB_STATS,.first=index+1-16u*LAB_BLOCK,.samples=16u*LAB_BLOCK,.stride=1,.count=1,.data=&s->stats_energy,.bytes=sizeof(s->stats_energy)});
            s->stats_energy=0;
        }
    }
    return true;
}
