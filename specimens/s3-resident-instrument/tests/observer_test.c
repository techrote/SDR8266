#include "sri_observer.h"
#include <assert.h>
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
typedef struct {
 sri_event events[16];sri_iq8 raw[16][256];
 unsigned count,calls;bool accept;
} collector;
static bool receive(void *ctx,const sri_event *e) {
 collector *c=ctx;c->calls++;
 if(!c->accept)return false;
 assert(c->count<16&&e->count<=256);
 unsigned n=c->count++;c->events[n]=*e;
 memcpy(c->raw[n],e->samples,e->count*sizeof(sri_iq8));c->events[n].samples=c->raw[n];
 return true;
}
static sri_sample_meta meta(uint64_t first,uint16_t n) {
 sri_sample_meta m={0};m.first_index=first;m.count=n;m.generation=2;m.epoch=3;
 m.config_id=4;m.sample_rate_hz=125000;m.timestamp_us=500;m.flags=SRI_FLAG_SYNTHETIC;return m;
}
static sri_observer_config small(void) {
 sri_observer_config c=sri_observer_defaults();
 c.window_samples=4;c.warmup_windows=2;c.attack_windows=2;c.release_windows=1;
 c.pre_samples=5;c.post_samples=7;c.capture_capacity=24;c.holdoff_samples=0;
 c.minimum_power=16;c.capture_slots=2;return c;
}
static void fixture(sri_iq8 *x,unsigned n) {
 for(unsigned i=0;i<n;i++){x[i].i=1;x[i].q=1;}
 for(unsigned b=32;b<n;b+=48)for(unsigned j=b;j<b+12&&j<n;j++){x[j].i=20;x[j].q=-20;}
}
static void partitions(void) {
 const unsigned sizes[]={1,3,7,16,63,200};sri_iq8 x[200];fixture(x,200);
 collector reference={0};
 for(unsigned k=0;k<sizeof(sizes)/sizeof(sizes[0]);k++) {
  sri_observer s;sri_iq8 history[5],capture[48];collector c={0};c.accept=true;
  sri_observer_config cfg=small();assert(sri_observer_init(&s,&cfg,history,5,capture,48));
  for(unsigned off=0;off<200;) {
   unsigned count=sizes[k];if(count>200-off)count=200-off;
   sri_sample_meta m=meta(1000+off,(uint16_t)count);
   assert(sri_observer_feed(&s,&m,x+off,receive,&c));off+=count;
  }
  sri_observer_finish(&s,receive,&c);
  assert(c.count==4&&s.stats.detected_edges==4&&s.stats.input_samples==200);
  for(unsigned e=0;e<c.count;e++) {
   assert(c.events[e].trigger_index==1039+48*e);
   assert(c.events[e].first_index==1034+48*e&&c.events[e].count==13);
   assert(c.events[e].flags==SRI_EVENT_ENERGY&&c.events[e].source_flags==SRI_FLAG_SYNTHETIC);
   assert(!memcmp(c.raw[e],x+c.events[e].first_index-1000,13*sizeof(sri_iq8)));
   if(k){assert(c.events[e].first_index==reference.events[e].first_index);assert(!memcmp(c.raw[e],reference.raw[e],13*sizeof(sri_iq8)));}
  }
  if(!k)reference=c;
 }
}
static void backpressure(void) {
 sri_observer s;sri_iq8 history[5],capture[48],x[200];fixture(x,200);
 sri_observer_config cfg=small();collector c={0};
 assert(sri_observer_init(&s,&cfg,history,5,capture,48));
 for(unsigned j=0;j<200;j++){sri_sample_meta m=meta(j,1);assert(sri_observer_feed(&s,&m,x+j,receive,&c));}
 assert(sri_observer_ready(&s)==2&&s.stats.missed_no_slot==2);
 assert(s.stats.started_events==2&&s.stats.completed_events==2&&s.stats.sink_refusals>0);
 c.accept=true;assert(sri_observer_drain(&s,receive,&c)==2);
 assert(c.count==2&&!memcmp(c.raw[0],x+34,13*sizeof(sri_iq8)));
 assert(!memcmp(c.raw[1],x+82,13*sizeof(sri_iq8))&&s.stats.accepted_event_samples==26);
}
static void manual_retrigger(void) {
 sri_observer s;sri_iq8 history[5],capture[50],x[60];memset(x,1,sizeof(x));
 sri_observer_config cfg=small();cfg.post_samples=10;cfg.capture_capacity=25;
 collector c={0};c.accept=true;assert(sri_observer_init(&s,&cfg,history,5,capture,50));
 for(unsigned j=0;j<60;j++) {
  if(j==20||j==30||j==34)assert(sri_observer_request(&s,SRI_EVENT_MANUAL));
  sri_sample_meta m=meta(j,1);assert(sri_observer_feed(&s,&m,x+j,receive,&c));
 }
 assert(c.count==1&&c.events[0].first_index==15&&c.events[0].count==25);
 assert(c.events[0].trigger_index==20&&c.events[0].last_trigger_index==34);
 assert(c.events[0].retriggers==2&&(c.events[0].flags&SRI_EVENT_CAPACITY_LIMIT));
 assert(s.stats.extended_retriggers==2&&s.stats.truncated_events==1);
}
static void gaps_and_end(void) {
 sri_observer s;sri_iq8 history[5],capture[48],x[80];fixture(x,80);
 sri_observer_config cfg=small();collector c={0};c.accept=true;
 assert(sri_observer_init(&s,&cfg,history,5,capture,48));
 sri_sample_meta m=meta(0,40);assert(sri_observer_feed(&s,&m,x,receive,&c));
 assert(s.active_slot>=0);
 m=meta(50,4);assert(!sri_observer_feed(&s,&m,x+50,receive,&c));assert(s.stats.input_samples==40);
 m.flags|=SRI_FLAG_GAP_BEFORE;assert(sri_observer_feed(&s,&m,x+50,receive,&c));
 assert(c.count==1&&c.events[0].count==6&&(c.events[0].flags&SRI_EVENT_GAP_TRUNCATED));
 assert(s.stats.missing_samples==10&&s.stats.discontinuities==1);
 m=meta(54,1);m.epoch=4;assert(!sri_observer_feed(&s,&m,x+54,receive,&c));
 m.flags|=SRI_FLAG_GAP_BEFORE|SRI_FLAG_END_EPOCH;
 assert(sri_observer_feed(&s,&m,x+54,receive,&c));
 m=meta(55,1);m.epoch=4;assert(!sri_observer_feed(&s,&m,x+55,receive,&c));
 m.flags|=SRI_FLAG_GAP_BEFORE;assert(sri_observer_feed(&s,&m,x+55,receive,&c));
 assert(sri_observer_request(&s,SRI_EVENT_MANUAL));
 m=meta(56,1);m.epoch=4;assert(sri_observer_feed(&s,&m,x+56,receive,&c));
 sri_observer_finish(&s,receive,&c);
 assert(c.count==2&&(c.events[1].flags&SRI_EVENT_END_TRUNCATED));
 assert(c.events[1].source_flags==SRI_FLAG_SYNTHETIC);
}
static void bounds_and_wrap(void) {
 sri_observer s;sri_iq8 history[8],capture[48],x[8];memset(x,0,sizeof(x));
 sri_observer_config cfg=small();
 assert(!sri_observer_init(&s,&cfg,history,4,capture,48));
 assert(!sri_observer_init(&s,&cfg,history,8,capture,47));
 assert(!sri_observer_init(&s,&cfg,capture,8,capture,48));
 cfg.threshold_ratio=NAN;assert(!sri_observer_config_valid(&cfg));
 cfg=small();assert(sri_observer_init(&s,&cfg,history,8,capture,48));
 assert(sri_observer_init(&s,&s.config,history,8,capture,48));
 sri_sample_meta m=meta(UINT64_MAX-1,2);assert(!sri_observer_feed(&s,&m,x,NULL,NULL));
 m=meta(UINT64_MAX-8,8);assert(sri_observer_feed(&s,&m,x,NULL,NULL));
 m=meta(UINT64_MAX,1);assert(!sri_observer_feed(&s,&m,x,NULL,NULL));
 cfg.pre_samples=0;cfg.post_samples=0;cfg.capture_slots=1;cfg.capture_capacity=1;
 assert(sri_observer_init(&s,&cfg,NULL,0,capture,1));
 s.next_event_id=UINT64_MAX;collector c={0};c.accept=true;
 assert(sri_observer_request(&s,SRI_EVENT_MANUAL));m=meta(0,1);assert(sri_observer_feed(&s,&m,x,receive,&c));
 assert(c.count==1&&c.events[0].event_id==UINT64_MAX);
 assert(sri_observer_request(&s,SRI_EVENT_MANUAL));m=meta(1,1);assert(sri_observer_feed(&s,&m,x,receive,&c));
 assert(s.stats.id_exhaustion==1);
}
static void holdoff_and_ignore(void) {
 sri_observer s;sri_iq8 history[5],capture[48],x[30];memset(x,0,sizeof(x));
 sri_observer_config cfg=small();cfg.retrigger=SRI_RETRIGGER_IGNORE;cfg.holdoff_samples=10;
 collector c={0};c.accept=true;assert(sri_observer_init(&s,&cfg,history,5,capture,48));
 for(unsigned i=0;i<30;i++) {
  if(i==5||i==8||i==15)assert(sri_observer_request(&s,SRI_EVENT_MANUAL));
  sri_sample_meta m=meta(i,1);assert(sri_observer_feed(&s,&m,x+i,receive,&c));
 }
 assert(c.count==1&&s.stats.ignored_retriggers==1&&s.stats.suppressed_holdoff==1);
}
static void spectral(void) {
 sri_observer s;sri_iq8 history[5],capture[48];sri_observer_config cfg=small();
 assert(sri_observer_init(&s,&cfg,history,5,capture,48));
 float power[128];for(unsigned k=0;k<128;k++)power[k]=1e-6f;
 power[11]=0.1f;power[95]=0.05f;sri_spectral_features f;
 for(unsigned row=0;row<4;row++) {
  assert(sri_observer_spectrum(&s,power,128,row*64,row*64+128,1,1,&f));
  assert(f.peak_bin==11&&fabsf(f.occupied_fraction-2.0f/128)<1e-7f);
  assert(f.persistent_peaks==(row>=2?2u:0u));
 }
 assert(!sri_observer_spectrum(&s,power,128,192,320,1,1,&f));
 power[0]=NAN;assert(!sri_observer_spectrum(&s,power,128,256,384,1,1,&f));
 power[0]=1e-6f;
 assert(sri_observer_spectrum(&s,power,128,0,128,2,1,&f)&&!f.persistent_peaks);
 for(unsigned k=0;k<128;k++)power[k]=0;
 assert(sri_observer_spectrum(&s,power,128,64,192,2,1,&f)&&f.occupied_fraction==0);
}
static void source_and_numeric_boundaries(void) {
 sri_observer s;sri_iq8 history[5],capture[48],x[4]={{1,2},{3,4},{5,6},{7,8}};
 sri_observer_config cfg=small();collector c={0};c.accept=true;
 assert(sri_observer_init(&s,&cfg,history,5,capture,48));
 sri_sample_meta m=meta(100,1);m.generation=0;
 assert(!sri_observer_feed(&s,&m,x,receive,&c)&&!s.started);
 m=meta(100,1);assert(sri_observer_request(&s,SRI_EVENT_MANUAL));
 assert(sri_observer_feed(&s,&m,x,receive,&c));
 m=meta(101,1);m.flags=SRI_FLAG_REPLAY;
 assert(!sri_observer_feed(&s,&m,x+1,receive,&c)&&s.stats.input_samples==1);
 m.first_index=10;m.flags|=SRI_FLAG_GAP_BEFORE;
 assert(sri_observer_feed(&s,&m,x+1,receive,&c));
 assert(c.count==1&&c.events[0].source_flags==SRI_FLAG_SYNTHETIC);
 assert(c.events[0].flags&SRI_EVENT_GAP_TRUNCATED);
 assert(s.source_flags==SRI_FLAG_REPLAY&&s.next_index==11);
 cfg.threshold_ratio=FLT_MAX;assert(!sri_observer_config_valid(&cfg));
 cfg=small();assert(sri_observer_init(&s,&cfg,history,5,capture,48));
 float power[64];for(unsigned k=0;k<64;k++)power[k]=FLT_MAX;
 sri_spectral_features features;memset(&features,0x5a,sizeof(features));
 sri_spectral_features original=features;
 assert(!sri_observer_spectrum(&s,power,64,0,64,1,1,&features));
 assert(s.stats.spectral_rows==0&&s.spectral_row==0&&!memcmp(&features,&original,sizeof(features)));
 for(unsigned k=0;k<64;k++)power[k]=FLT_MAX/32.0f;
 assert(sri_observer_spectrum(&s,power,64,0,64,1,1,&features));
 assert(isfinite(features.noise_power)&&isfinite(features.threshold_power)&&features.occupied_fraction==0);
 s.stats.spectral_rows=UINT64_MAX;
 assert(!sri_observer_spectrum(&s,power,64,64,128,1,1,&features));
}
int main(void) {
 partitions();backpressure();manual_retrigger();gaps_and_end();bounds_and_wrap();holdoff_and_ignore();spectral();source_and_numeric_boundaries();
 puts("{\"suite\":\"sri_observer\",\"status\":\"PASS\",\"groups\":8,\"hardware_executed\":false}");
 return 0;
}
