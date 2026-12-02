#ifndef BYTEBANG_RENAISSANCE_PORTABLE_ENCODER_H
#define BYTEBANG_RENAISSANCE_PORTABLE_ENCODER_H
#include <stdint.h>
#include <stddef.h>
namespace bytebang_renaissance {
enum Mode { PWM, PDM, SD1, LEAKY_SD2, STOCHASTIC, ORDERED };
struct Encoder {
 static const uint32_t Q=65536, LIMIT=8000000;
 Mode mode; uint8_t word, pending; uint32_t seed,total,sum;
 int32_t e1,e2,peak; bool closed,failed;
 Encoder(Mode m,uint8_t w=16,uint32_t s=123456789)
 : mode(m),word(w),pending(0),seed(s),total(0),sum(0),e1(0),e2(0),peak(0),closed(false),
 failed(m<PWM||m>ORDERED||(w!=8&&w!=16&&w!=32)||s==0) {}
 uint32_t random16(){seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return seed>>16;}
 template<class Sink> void flush(Sink &sink){
  if(!pending)return;
  uint32_t count=(sum+Q/2)/Q, n=pending;
  for(uint32_t j=0;j<n;++j)sink(uint8_t(mode==PWM?j<count:(j+1)*count/n!=j*count/n));
  pending=0;sum=0;
 }
 template<class Sink> bool push(uint32_t x,Sink &sink){
  if(closed||failed||total>=LIMIT||x>Q)return false;
  uint32_t i=total++; uint8_t q=0;
  if(mode==PWM||mode==PDM){sum+=x;if(++pending==word)flush(sink);return true;}
  if(mode==SD1){int32_t v=int32_t(x)+e1;q=uint8_t(v>=int32_t(Q));e1=v-int32_t(q*Q);}
  else if(mode==LEAKY_SD2){int32_t v=int32_t(x)+e1+(e1-e2)/2;q=uint8_t(v>=int32_t(Q/2));int32_t e=v-int32_t(q*Q);if(e>4*int32_t(Q)||e< -4*int32_t(Q)){failed=true;return false;}e2=e1;e1=e;}
  else if(mode==STOCHASTIC)q=uint8_t(x>random16());
  else {static const uint8_t order[16]={0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5};q=uint8_t(x>uint32_t(order[i&15])*4096+2048);}
  int32_t magnitude=e1<0?-e1:e1;if(magnitude>peak)peak=magnitude;sink(q);return true;
 }
 template<class Sink> bool finish(Sink &sink){if(closed||failed)return false;closed=true;flush(sink);return true;}
};
}
#endif
