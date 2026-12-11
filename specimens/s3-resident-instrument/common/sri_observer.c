#include "sri_observer.h"
#include <float.h>
#include <math.h>
#include <string.h>
static uint64_t add_clamped(uint64_t a,uint64_t b) {return UINT64_MAX-a<b?UINT64_MAX:a+b;}
sri_observer_config sri_observer_defaults(void) {
 sri_observer_config c; memset(&c,0,sizeof(c));
 c.window_samples=32;c.warmup_windows=8;c.attack_windows=2;c.release_windows=2;
 c.threshold_ratio=8;c.release_ratio=2;c.minimum_power=64;c.noise_alpha=0.0625f;
 c.pre_samples=256;c.post_samples=512;c.capture_capacity=2048;c.holdoff_samples=256;
 c.capture_slots=2;c.retrigger=SRI_RETRIGGER_EXTEND;c.spectral_ratio=16;c.peak_persistence=3;
 return c;
}
bool sri_observer_config_valid(const sri_observer_config *c) {
 return c&&c->window_samples&&c->window_samples<=4096&&
 c->warmup_windows&&c->warmup_windows<=64&&c->attack_windows&&c->attack_windows<=4096&&
 c->release_windows&&c->release_windows<=4096&&
 isfinite(c->threshold_ratio)&&c->threshold_ratio>1&&c->threshold_ratio<=FLT_MAX/32768.0f&&
 isfinite(c->release_ratio)&&c->release_ratio>=1&&c->release_ratio<c->threshold_ratio&&
 isfinite(c->minimum_power)&&c->minimum_power>0&&c->minimum_power<=32768&&
 isfinite(c->noise_alpha)&&c->noise_alpha>0&&c->noise_alpha<=1&&
 c->capture_capacity&&c->capture_capacity<=(1u<<24)&&
 c->pre_samples<c->capture_capacity&&c->post_samples<c->capture_capacity-c->pre_samples&&
 c->capture_slots&&c->capture_slots<=SRI_OBSERVER_MAX_SLOTS&&
 (c->retrigger==SRI_RETRIGGER_IGNORE||c->retrigger==SRI_RETRIGGER_EXTEND)&&
 isfinite(c->spectral_ratio)&&c->spectral_ratio>1&&c->peak_persistence&&c->peak_persistence<=65535;
}
static bool overlap(const void *a,size_t an,const void *b,size_t bn) {
 uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
 if(!an||!bn)return false;
 if(UINTPTR_MAX-x<an||UINTPTR_MAX-y<bn)return true;
 return x<y+bn&&y<x+an;
}
bool sri_observer_init(sri_observer *s,const sri_observer_config *config,
 sri_iq8 *history,size_t history_pairs,sri_iq8 *capture,size_t capture_pairs) {
 if(!s)return false;
 /* Copy config first so explicit reinitialization from s->config is valid. */
 sri_observer_config c={0};
 bool valid=config&&sri_observer_config_valid(config);
 if(valid)c=*config;
 memset(s,0,sizeof(*s));s->active_slot=-1;
 if(!valid||!capture||(c.pre_samples&&!history)||history_pairs<c.pre_samples||
 capture_pairs<(size_t)c.capture_capacity*c.capture_slots||
 history_pairs>SIZE_MAX/sizeof(sri_iq8)||capture_pairs>SIZE_MAX/sizeof(sri_iq8)||
 overlap(history,history_pairs*sizeof(sri_iq8),capture,capture_pairs*sizeof(sri_iq8))||
 overlap(s,sizeof(*s),history,history_pairs*sizeof(sri_iq8))||
 overlap(s,sizeof(*s),capture,capture_pairs*sizeof(sri_iq8)))return false;
 s->config=c;s->history=history;s->capture_storage=capture;
 s->history_capacity=history_pairs;s->capture_storage_pairs=capture_pairs;
 s->next_event_id=1;s->initialized=true;return true;
}
unsigned sri_observer_ready(const sri_observer *s) {
 unsigned n=0;if(s&&s->initialized)for(unsigned i=0;i<s->config.capture_slots;i++)n+=s->slots[i].status==2;
 return n;
}
static void complete_active(sri_observer *s,uint32_t flags) {
 if(s->active_slot<0)return;
 sri_capture_slot *slot=&s->slots[s->active_slot];
 slot->event.flags|=flags;
 if(slot->event.flags&(SRI_EVENT_GAP_TRUNCATED|SRI_EVENT_END_TRUNCATED|SRI_EVENT_CAPACITY_LIMIT))
  s->stats.truncated_events++;
 slot->status=2;s->stats.completed_events++;
 s->holdoff_until=add_clamped(slot->event.first_index,(uint64_t)slot->event.count+s->config.holdoff_samples);
 s->holdoff_valid=true;s->active_slot=-1;
 unsigned ready=sri_observer_ready(s);if(ready>s->stats.ready_high_water)s->stats.ready_high_water=ready;
}
unsigned sri_observer_drain(sri_observer *s,sri_event_sink sink,void *context) {
 if(!s||!s->initialized||!sink)return 0;
 unsigned accepted=0;
 for(;;) {
  int oldest=-1;
  for(unsigned i=0;i<s->config.capture_slots;i++)
   if(s->slots[i].status==2&&(oldest<0||s->slots[i].event.event_id<s->slots[oldest].event.event_id))oldest=(int)i;
  if(oldest<0)break;
  sri_capture_slot *slot=&s->slots[oldest];
  if(!sink(context,&slot->event)){s->stats.sink_refusals++;break;}
  s->stats.accepted_events++;s->stats.accepted_event_samples+=slot->event.count;slot->status=0;accepted++;
 }
 return accepted;
}
static void reset_segment(sri_observer *s,const sri_sample_meta *m) {
 s->history_head=s->history_count=0;
 s->window_count=s->warmed_windows=s->above_windows=s->below_windows=0;
 s->window_energy=0;s->noise_power=s->last_power=s->last_threshold=0;
 s->high=false;s->holdoff_valid=false;s->segment_ended=false;
 s->generation=m->generation;s->epoch=m->epoch;s->config_id=m->config_id;s->sample_rate_hz=m->sample_rate_hz;
 s->source_flags=m->flags&SRI_SOURCE_FLAGS;
 s->next_index=m->first_index;s->started=true;
 s->spectral_n=0;s->spectral_noise=0;s->spectral_row=0;memset(s->tracks,0,sizeof(s->tracks));
}
static bool start_or_retrigger(sri_observer *s,const sri_sample_meta *m,
 uint64_t index,sri_iq8 sample,uint32_t cause) {
 if(s->active_slot>=0) {
  sri_capture_slot *slot=&s->slots[s->active_slot];
  if(s->config.retrigger==SRI_RETRIGGER_IGNORE){s->stats.ignored_retriggers++;return false;}
  uint64_t requested=add_clamped(index,s->config.post_samples);
  uint64_t limit=add_clamped(slot->event.first_index,s->config.capture_capacity-1);
  if(requested>limit){requested=limit;slot->event.flags|=SRI_EVENT_CAPACITY_LIMIT;}
  if(requested>slot->end_index)slot->end_index=requested;
  slot->event.last_trigger_index=index;slot->event.retriggers++;slot->event.flags|=cause;
  s->stats.extended_retriggers++;return true;
 }
 if(s->holdoff_valid&&index<s->holdoff_until){s->stats.suppressed_holdoff++;return false;}
 int free_slot=-1;
 for(unsigned i=0;i<s->config.capture_slots;i++)if(!s->slots[i].status){free_slot=(int)i;break;}
 if(free_slot<0){s->stats.missed_no_slot++;return false;}
 if(!s->next_event_id){s->stats.id_exhaustion++;return false;}
 sri_capture_slot *slot=&s->slots[free_slot];memset(slot,0,sizeof(*slot));
 sri_event *event=&slot->event;
 sri_iq8 *out=s->capture_storage+(size_t)free_slot*s->config.capture_capacity;
 uint32_t pre=(uint32_t)s->history_count;
 for(uint32_t i=0;i<pre;i++) {
  size_t offset=(s->history_head+s->config.pre_samples-pre+i)%s->config.pre_samples;
  out[i]=s->history[offset];
 }
 out[pre]=sample;event->event_id=s->next_event_id++;
 event->first_index=index-pre;event->trigger_index=event->last_trigger_index=index;
 event->detection_window_first=s->window_first;event->timestamp_us=m->timestamp_us;
 event->generation=m->generation;event->epoch=m->epoch;event->config_id=m->config_id;
 event->sample_rate_hz=m->sample_rate_hz;event->source_flags=m->flags&(SRI_FLAG_SYNTHETIC|SRI_FLAG_REPLAY|SRI_FLAG_PHYSICAL);
 event->count=pre+1;event->pre_count=pre;
 event->flags=cause|(pre<s->config.pre_samples?SRI_EVENT_SHORT_PREHISTORY:0);
 event->trigger_power=s->last_power;event->noise_power=s->noise_power;event->threshold_power=s->last_threshold;
 event->samples=out;slot->end_index=add_clamped(index,s->config.post_samples);
 if(UINT64_MAX-index<s->config.post_samples)event->flags|=SRI_EVENT_CAPACITY_LIMIT;
 slot->status=1;s->active_slot=free_slot;s->stats.started_events++;s->stats.active_high_water=1;
 if(!s->config.post_samples)complete_active(s,0);
 return true;
}
static bool energy_decision(sri_observer *s) {
 const sri_observer_config *c=&s->config;
 float p=(float)((double)s->window_energy/c->window_samples);
 s->last_power=p;s->stats.energy_windows++;
 if(s->warmed_windows<c->warmup_windows) {
  s->warmed_windows++;s->noise_power+=(p-s->noise_power)/(float)s->warmed_windows;
  if(s->noise_power<0.25f)s->noise_power=0.25f;
  s->last_threshold=fmaxf(c->minimum_power,s->noise_power*c->threshold_ratio);return false;
 }
 float threshold=fmaxf(c->minimum_power,s->noise_power*c->threshold_ratio);
 float release=fmaxf(c->minimum_power*0.5f,s->noise_power*c->release_ratio);
 s->last_threshold=threshold;bool edge=false;
 if(p>=threshold) {
  s->below_windows=0;if(s->above_windows<c->attack_windows)s->above_windows++;
  if(!s->high&&s->above_windows==c->attack_windows){s->high=true;edge=true;s->stats.detected_edges++;}
 } else {
  s->above_windows=0;
  if(p<=release){if(s->below_windows<c->release_windows)s->below_windows++;if(s->below_windows==c->release_windows)s->high=false;}
  else s->below_windows=0;
 }
 if(!s->high&&p<threshold) {
  /* A bounded upward EMA prevents one subthreshold burst dominating the floor.
   * Initialization still needs quiet input; report this known limitation. */
  float limited=fminf(p,s->noise_power*1.25f);s->noise_power+=c->noise_alpha*(limited-s->noise_power);
  if(s->noise_power<0.25f)s->noise_power=0.25f;
 }
 return edge;
}
bool sri_observer_feed(sri_observer *s,const sri_sample_meta *m,
 const sri_iq8 *x,sri_event_sink sink,void *context) {
 if(!s)return false;
 if(!s->initialized||!m||!x||!m->count||!m->generation||!m->sample_rate_hz||!sri_source_flag_valid(m->flags)||
 m->first_index>UINT64_MAX-m->count||s->stats.input_samples>UINT64_MAX-m->count) {
  s->stats.refused_feeds++;return false;
 }
 bool changed=s->started&&(s->generation!=m->generation||s->epoch!=m->epoch||
 s->config_id!=m->config_id||s->sample_rate_hz!=m->sample_rate_hz||s->source_flags!=(m->flags&SRI_SOURCE_FLAGS));
 bool marked=(m->flags&SRI_FLAG_GAP_BEFORE)!=0;
 if(s->started&&((!marked&&(s->segment_ended||changed||m->first_index!=s->next_index))||
 (marked&&!changed&&m->first_index<s->next_index))){s->stats.refused_feeds++;return false;}
 sri_observer_drain(s,sink,context);
 if(!s->started||marked) {
  if(s->started) {
   complete_active(s,SRI_EVENT_GAP_TRUNCATED);s->stats.discontinuities++;
   if(!changed&&m->first_index>s->next_index)
    s->stats.missing_samples=add_clamped(s->stats.missing_samples,m->first_index-s->next_index);
  }
  reset_segment(s,m);
  sri_observer_drain(s,sink,context);
 }
 s->stats.accepted_feeds++;
 for(uint32_t j=0;j<m->count;j++) {
  uint64_t completed_before=s->stats.completed_events;
  uint64_t index=m->first_index+j;sri_iq8 sample=x[j];
  if(s->active_slot>=0) {
   sri_capture_slot *slot=&s->slots[s->active_slot];
   sri_iq8 *out=s->capture_storage+(size_t)s->active_slot*s->config.capture_capacity;
   if(slot->event.count<s->config.capture_capacity)out[slot->event.count++]=sample;
  }
  if(!s->window_count)s->window_first=index;
  s->window_energy+=(uint32_t)((int)sample.i*sample.i+(int)sample.q*sample.q);s->window_count++;
  uint32_t cause=s->pending_cause;s->pending_cause=0;
  if(s->window_count==s->config.window_samples) {
   if(energy_decision(s))cause|=SRI_EVENT_ENERGY;
   s->window_count=0;s->window_energy=0;
  }
  if(cause)start_or_retrigger(s,m,index,sample,cause);
  if(s->active_slot>=0) {
   sri_capture_slot *slot=&s->slots[s->active_slot];
   if(index>=slot->end_index||slot->event.count==s->config.capture_capacity)complete_active(s,0);
  }
  if(s->config.pre_samples) {
   s->history[s->history_head]=sample;s->history_head=(s->history_head+1)%s->config.pre_samples;
   if(s->history_count<s->config.pre_samples)s->history_count++;
  }
  s->next_index=index+1;s->stats.input_samples++;
  if(s->stats.completed_events!=completed_before)sri_observer_drain(s,sink,context);
 }
 if(m->flags&SRI_FLAG_END_EPOCH){complete_active(s,SRI_EVENT_END_TRUNCATED);s->segment_ended=true;}
 sri_observer_drain(s,sink,context);return true;
}
void sri_observer_finish(sri_observer *s,sri_event_sink sink,void *context) {
 if(!s||!s->initialized)return;
 complete_active(s,SRI_EVENT_END_TRUNCATED);s->segment_ended=true;
 sri_observer_drain(s,sink,context);
}
bool sri_observer_request(sri_observer *s,uint32_t cause) {
 if(!s||!s->initialized||cause!=SRI_EVENT_MANUAL||s->pending_cause)return false;
 s->pending_cause=cause;return true;
}
static float sampled_median(const float *power,unsigned n) {
 float sampled[32];
 for(unsigned i=0;i<32;i++)sampled[i]=power[((2*i+1)*n)/64];
 for(unsigned i=1;i<32;i++) {
  float v=sampled[i];unsigned j=i;
  while(j&&sampled[j-1]>v){sampled[j]=sampled[j-1];j--;}sampled[j]=v;
 }
 return fmaxf(sampled[15]*0.5f+sampled[16]*0.5f,1e-12f);
}
bool sri_observer_spectrum(sri_observer *s,const float *power,unsigned n,
 uint64_t first,uint64_t end,uint32_t generation,uint32_t epoch,sri_spectral_features *out) {
 if(!s||!s->initialized||!power||!out||!generation||n<64||n>2048||(n&(n-1))||end<first||end-first<n||s->stats.spectral_rows==UINT64_MAX)return false;
 for(unsigned k=0;k<n;k++)if(!isfinite(power[k])||power[k]<0)return false;
 bool reset=s->spectral_n!=n||s->spectral_generation!=generation||s->spectral_epoch!=epoch;
 if(!reset&&(end<=s->spectral_last_end||s->spectral_row==UINT64_MAX))return false;
 /* Refuse an unrepresentable threshold before changing tracks or counters.
  * Ordinary normalized IQ8 spectra are many orders of magnitude smaller. */
 float floor=sampled_median(power,n);
 float noise=reset||!s->spectral_row?floor:s->spectral_noise+0.125f*(floor-s->spectral_noise);
 if(!isfinite(noise)||noise>FLT_MAX/s->config.spectral_ratio)return false;
 if(reset){memset(s->tracks,0,sizeof(s->tracks));s->spectral_noise=0;s->spectral_row=0;}
 s->spectral_n=n;s->spectral_generation=generation;s->spectral_epoch=epoch;s->spectral_last_end=end;
 s->spectral_noise=noise;
 s->spectral_row++;s->stats.spectral_rows++;memset(out,0,sizeof(*out));
 out->first_index=first;out->end_index=end;out->row=s->spectral_row;out->generation=generation;out->epoch=epoch;out->fft_size=n;
 out->noise_power=s->spectral_noise;out->threshold_power=fmaxf(1e-12f,s->spectral_noise*s->config.spectral_ratio);
 unsigned occupied=0;
 for(unsigned k=0;k<n;k++) {
  if(power[k]>out->peak_power){out->peak_power=power[k];out->peak_bin=k;}
  if(power[k]>=out->threshold_power){occupied++;out->region_occupancy[k*SRI_OBSERVER_REGIONS/n]+=1;}
 }
 out->occupied_fraction=(float)occupied/n;
 for(unsigned r=0;r<SRI_OBSERVER_REGIONS;r++)out->region_occupancy[r]/=(float)(n/SRI_OBSERVER_REGIONS);
 bool matched[SRI_OBSERVER_TRACKS]={false};
 unsigned candidate_bins[SRI_OBSERVER_TRACKS]={0},candidate_count=0;
 float candidate_power[SRI_OBSERVER_TRACKS]={0};
 for(unsigned k=0;k<n;k++) {
  if(power[k]<out->threshold_power||power[k]<power[(k+n-1)%n]||power[k]<=power[(k+1)%n])continue;
  unsigned pos=candidate_count<SRI_OBSERVER_TRACKS?candidate_count++:SRI_OBSERVER_TRACKS;
  while(pos&&power[k]>candidate_power[pos-1]) {
   if(pos<SRI_OBSERVER_TRACKS){candidate_power[pos]=candidate_power[pos-1];candidate_bins[pos]=candidate_bins[pos-1];}pos--;
  }
  if(pos<SRI_OBSERVER_TRACKS){candidate_bins[pos]=k;candidate_power[pos]=power[k];}
 }
 for(unsigned c=0;c<candidate_count;c++) {
  int target=-1;
  for(unsigned t=0;t<SRI_OBSERVER_TRACKS;t++) {
   if(matched[t]||!s->tracks[t].active)continue;
   unsigned a=s->tracks[t].bin,b=candidate_bins[c],distance=a>b?a-b:b-a;
   if(distance>n/2)distance=n-distance;
   if(distance<=1){target=(int)t;break;}
  }
  if(target<0)for(unsigned t=0;t<SRI_OBSERVER_TRACKS;t++)if(!matched[t]&&!s->tracks[t].active){target=(int)t;break;}
  if(target<0)continue;
  sri_peak_track *track=&s->tracks[target];
  if(!track->active){memset(track,0,sizeof(*track));track->first_index=first;}
  track->active=true;track->bin=candidate_bins[c];track->power=candidate_power[c];track->last_index=end;track->age=0;
  if(track->consecutive<UINT32_MAX)track->consecutive++;
  matched[target]=true;
 }
 for(unsigned t=0;t<SRI_OBSERVER_TRACKS;t++) {
  sri_peak_track *track=&s->tracks[t];
  if(!matched[t]&&track->active){track->consecutive=0;if(++track->age>1)track->active=false;}
  if(track->active&&track->consecutive>=s->config.peak_persistence)out->persistent_peaks++;
  out->tracks[t]=*track;
 }
 return true;
}
