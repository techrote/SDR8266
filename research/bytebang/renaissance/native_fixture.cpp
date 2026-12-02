#include "portable_encoder.h"
#include <cstdio>
#include <vector>
#include <cassert>
using namespace bytebang_renaissance;
struct Sink{
 std::vector<uint8_t> bytes;size_t count=0;
 void operator()(uint8_t bit){assert(bit<=1);if(!(count&7))bytes.push_back(0);bytes.back()|=uint8_t(bit<<(7-(count&7)));++count;}
};
int main(){
 for(int mode=0;mode<6;++mode){
  Encoder e(static_cast<Mode>(mode),16,123);Sink sink;uint32_t seed=42;
  for(size_t i=0;i<8197;++i){seed=seed*1664525u+1013904223u;assert(e.push(seed>>16,sink));}
  assert(e.finish(sink));assert(!e.push(0,sink));assert(!e.finish(sink));assert(sink.count==8197);
  std::printf("%d ",mode);for(uint8_t b:sink.bytes)std::printf("%02x",unsigned(b));std::puts("");
 }
 Encoder bad(SD1,7);Sink sink;assert(!bad.push(0,sink));Encoder bounded(SD1);assert(!bounded.push(65537,sink));
 std::printf("state_bytes %zu\n",sizeof(Encoder));
}
