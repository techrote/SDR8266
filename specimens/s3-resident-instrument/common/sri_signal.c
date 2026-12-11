#include "sri_signal.h"
#include <math.h>
#include <string.h>
static const char *const names[SRI_SIGNAL_COUNT]={"event","tone","multitone","noise","chirp","am","fm","clipped"};
const char *sri_signal_name(sri_signal_kind k){return (unsigned)k<SRI_SIGNAL_COUNT?names[k]:"invalid";}
bool sri_signal_parse(const char *n,sri_signal_kind *k){
 if(!n||!k)return false;
 for(unsigned i=0;i<SRI_SIGNAL_COUNT;i++)if(strcmp(n,names[i])==0){*k=(sri_signal_kind)i;return true;}
 return false;
}
static uint32_t mix(uint32_t x){x^=x>>16;x*=0x7feb352du;x^=x>>15;x*=0x846ca68bu;return x^(x>>16);}
static int8_t code(double x){long v=lround(x);if(v>127)v=127;if(v< -128)v= -128;return (int8_t)v;}
void sri_signal_generate(sri_signal_kind kind,uint32_t seed,uint32_t rate,uint64_t first,sri_iq8 *out,unsigned count){
 const double tau=6.283185307179586476925286766559;
 if(!out||!rate)return;
 for(unsigned j=0;j<count;j++){
  uint64_t n=first+j;uint32_t h=mix((uint32_t)n^(uint32_t)(n>>32)^seed);
  double ni=((double)(h&65535u)/32767.5-1.0),nq=((double)(h>>16)/32767.5-1.0);
  double phase=tau*17.0*(double)(n%512u)/512.0,i=0,q=0;
  if(kind==SRI_SIGNAL_NOISE){i=30*ni;q=30*nq;}
  else if(kind==SRI_SIGNAL_EVENT){
   uint64_t p=n%rate;double amplitude=(p>=rate/4u&&p<rate/4u+rate/20u)?85:1.5;
   phase=tau*2.0*(double)(n%25u)/25.0;i=amplitude*cos(phase)+ni;q=amplitude*sin(phase)+nq;
  }else if(kind==SRI_SIGNAL_MULTITONE){
   double p=tau*(double)(n%25u)/25.0;
   i=62*cos(2*p)+21*cos(-4*p)+9*cos(6*p)+ni;
   q=62*sin(2*p)+21*sin(-4*p)+9*sin(6*p)+nq;
  }else if(kind==SRI_SIGNAL_CHIRP){
   double p=(double)(n%rate);phase=tau*(-0.4*p+0.4*p*p/rate);
   i=85*cos(phase);q=85*sin(phase);
  }else if(kind==SRI_SIGNAL_AM){
   double envelope=50*(1+0.75*sin(tau*(double)(n%128u)/128.0));
   phase=tau*2.0*(double)(n%25u)/25.0;i=envelope*cos(phase);q=envelope*sin(phase);
  }else if(kind==SRI_SIGNAL_FM){
   phase=tau*2.0*(double)(n%25u)/25.0+2.56*sin(tau*(double)(n%128u)/128.0);
   i=85*cos(phase);q=85*sin(phase);
  }else{
   double a=kind==SRI_SIGNAL_CLIPPED?190:85;i=a*cos(phase);q=a*sin(phase);
  }
  out[j].i=code(i);out[j].q=code(q);
 }
}
