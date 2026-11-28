#include "bytebang_core.h"
#include "bytebang_protocol.h"
#include "../../../specimens/bytebang-tv-001/esp8266/src/elapsed_clock.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <chrono>
#include <vector>
using namespace bytebang;
static void encoders() {
    for (unsigned level=0;level<256;++level) {
        EncoderState sd,pdm,pwm;
        unsigned sd_count=0,pdm_count=0,pwm_count=0;
        for (unsigned i=0;i<65280;++i) {
            sd_count+=encode_bit(uint8_t(level),Encoding::SIGMA_DELTA,sd);
            pdm_count+=encode_bit(uint8_t(level),Encoding::PDM,pdm);
            pwm_count+=encode_bit(uint8_t(level),Encoding::PWM,pwm);
            assert(sd.error>=0 && sd.error<255);
        }
        assert(sd_count==level*256U);
        assert(pdm_count==(level==255 ? 65280U : level*255U));
        const unsigned expected=((level*8U+127U)/255U)*(65280U/8U);
        assert(pwm_count==expected);
    }
    // Continuous state must produce exactly the same waveform across arbitrary chunks.
    for (unsigned mode=0;mode<3;++mode) {
        EncoderState a,b;
        uint8_t whole[64]={},chunked[64]={};
        write_run(93,0,512,Encoding(mode),a,whole);
        write_run(93,0,77,Encoding(mode),b,chunked);
        write_run(93,77,191,Encoding(mode),b,chunked);
        write_run(93,191,512,Encoding(mode),b,chunked);
        assert(!memcmp(whole,chunked,sizeof whole));
        assert(a.error==b.error && a.phase==b.phase);
    }
}
static bool oracle_sync(unsigned line,unsigned bit,unsigned rate) {
    const unsigned bits=rate/15625U,half=bits/2;
    const unsigned halfline=line*2U+(bit>=half);
    const unsigned within=bit%half,fieldhalf=halfline%625U;
    const unsigned eq=unsigned((uint64_t(rate)*235+50000000ULL)/100000000ULL);
    const unsigned hs=unsigned((uint64_t(rate)*47+5000000ULL)/10000000ULL);
    if (fieldhalf<5 || (fieldhalf>=10 && fieldhalf<15)) return within<eq;
    if (fieldhalf<10) return within<half-hs;
    return bit<hs;
}
static void timing() {
    const unsigned rates[]={4000000,8000000,10000000,16000000,20000000,40000000,80000000};
    for (unsigned r:rates) {
        const Config c=make_config(Profile::PAL625,r,64,48);
        assert(validate(c));
        assert(uint64_t(c.line_bits)*625U*25U==r);
        for (unsigned line=0;line<625;++line)
            for(unsigned bit=0;bit<c.line_bits;++bit)
                assert(is_sync(c,uint16_t(line),bit)==oracle_sync(line,bit,r));
        unsigned rows=0;
        for(unsigned line=0;line<625;++line) if(active_row(c,uint16_t(line))>=0) ++rows;
        assert(rows==576);
        assert(active_row(c,22)==0 && active_row(c,309)==574);
        assert(active_row(c,335)==1 && active_row(c,622)==575);
        const Config p=make_config(Profile::PAL312,r,64,48);
        assert(validate(p) && p.total_lines==312 && p.active_lines==288);
    }
    Config tal=make_config(Profile::TAL,8000000,160,120);
    assert(validate(tal) && tal.total_lines==160);
    for(unsigned line=0;line<3;++line) for(unsigned bit=0;bit<tal.line_bits;++bit)
        assert(is_sync(tal,uint16_t(line),bit)==(bit<tal.line_bits-tal.hsync_bits));
    tal.line_bits=1024; tal.active_bits=700; tal.active_start_bits=100;
    assert(validate(tal));
}
static void render() {
    const unsigned rates[]={4000000,8000000,20000000,80000000};
    for (unsigned rate:rates) for(unsigned p=0;p<3;++p) for(unsigned m=0;m<3;++m) {
        Config c=make_config(Profile(p),rate,64,48);
        EncoderState actual,reference;
        std::vector<uint8_t> encoded(c.line_bits/8),expected(encoded.size());
        for (unsigned line=0;line<c.total_lines;++line) {
            assert(render_line(c,Scene::PLASMA,7,uint16_t(line),Encoding(m),actual,encoded.data(),encoded.size())==encoded.size());
            for(unsigned i=0;i<c.line_bits;++i) {
                const uint8_t bit=encode_bit(signal_level(c,Scene::PLASMA,7,uint16_t(line),i),Encoding(m),reference);
                const uint8_t got=uint8_t((encoded[i/8]>>(7-i%8))&1U);
                assert(got==bit);
            }
        }
        assert(actual.error==reference.error && actual.phase==reference.phase);
    }
    for(unsigned s=0;s<3;++s) {
        unsigned changes=0;
        for(unsigned y=0;y<48;++y) for(unsigned x=0;x<64;++x)
            changes+=pixel(Scene(s),uint16_t(x),uint16_t(y),0,64,48)!=pixel(Scene(s),uint16_t(x),uint16_t(y),13,64,48);
        assert(changes>1000);
    }
    uint8_t bytes[]={0x12,0x34,0x56,0x78};uint32_t word=0;
    pack_i2s_words(bytes,&word,1);assert(word==0x12345678U);
}
static void invalid() {
    Config good=make_config(Profile::PAL625,8000000,160,120),c=good;
    assert(validate(c));
    c.width=0;assert(!validate(c));c=good;c.width=321;assert(!validate(c));
    c=good;c.height=241;assert(!validate(c));c=good;c.bit_rate=UINT32_MAX;assert(!validate(c));
    c=good;c.line_bits=5121;assert(!validate(c));c=good;c.line_bits=0;assert(!validate(c));
    c=good;c.hsync_bits=0;assert(!validate(c));c=good;c.active_bits=UINT32_MAX;assert(!validate(c));
    c=good;c.total_lines=624;assert(!validate(c));c=good;c.profile=Profile(99);assert(!validate(c));
    uint8_t out[640];memset(out,0x69,sizeof out);EncoderState st;
    assert(!render_line(good,Scene::PLASMA,0,625,Encoding::PDM,st,out,sizeof out));
    assert(!render_line(good,Scene::PLASMA,0,0,Encoding::PDM,st,out,1));
    assert(!render_line(good,Scene(99),0,0,Encoding::PDM,st,out,sizeof out));
    assert(!render_line(good,Scene::PLASMA,0,0,Encoding(99),st,out,sizeof out));
    assert(!render_line(good,Scene::PLASMA,0,0,Encoding::PDM,st,NULL,sizeof out));
    for(uint8_t b:out)assert(b==0x69);
}
static void clock_checks() {
    bytebang_esp8266::ElapsedClock clock;
    assert(clock.elapsed(700)==0 && !clock.pending);
    clock.start(0);assert(clock.active && clock.elapsed(40)==40);
    clock.halt(70);assert(!clock.active && clock.pending);
    assert(clock.elapsed(90000)==70);
    clock.halt(100000);assert(clock.elapsed(120000)==70);
    clock.acknowledge();assert(!clock.pending && clock.elapsed(130000)==70);
    clock.start(UINT32_MAX-49U);assert(clock.elapsed(0)==50);
    clock.halt(100);assert(clock.elapsed(50000)==150);
    clock.acknowledge();clock.start(60000);assert(clock.elapsed(60002)==2);
    clock.halt(60003);assert(clock.elapsed(90000)==3);
}
static void guard() {
    StreamGuard g;
    assert(!g.start(0));assert(!g.arm(0,99));assert(!g.arm(0,5001));
    assert(g.arm(0,100));assert(!g.start(5000));
    assert(g.arm(UINT32_MAX-10,100));assert(g.start(UINT32_MAX-5));
    assert(g.poll(93));assert(!g.poll(94));
    assert(g.arm(1000,5000));assert(g.start(1001));assert(!g.arm(1100,100));
    g.complete(true);g.complete(false);assert(g.completions==2 && g.underruns==1);
    assert(g.state==StreamGuard::State::FAULT);assert(!g.poll(1100));
    g.stop();assert(g.arm(1200,100));assert(g.start(1200));assert(g.underruns==0);
    g.stop();g.complete(false);assert(g.underruns==0);
}
static Command parse_text(const char *text) {
    char line[160];const size_t n=strlen(text);assert(n<sizeof line);
    memcpy(line,text,n+1);return parse_command(line,n);
}
static void protocol() {
    assert(parse_text("INFO").kind==CommandKind::INFO);
    assert(parse_text("  STATUS  ").kind==CommandKind::STATUS);
    assert(parse_text("ARM\t100\r").argument==100);
    assert(parse_text("ARM 5000").kind==CommandKind::ARM);
    assert(parse_text("BENCH 625").kind==CommandKind::BENCH);
    Command c=parse_text("CONFIG PAL625 KALEIDO SIGMA_DELTA 160 120 20000000");
    assert(c.kind==CommandKind::CONFIG && c.config.line_bits==1280 && c.scene==Scene::KALEIDO);
    const char *bad[]={"", "ARM", "ARM -1", "ARM +100", "ARM 99", "ARM 5001", "ARM 4294967296",
        "ARM 100junk", "ARM 100 200", "START now", "INFO x", "STOP 1", "BENCH 0", "BENCH 626",
        "CONFIG PAL625 PLASMA PDM 0 120 8000000", "CONFIG PAL625 PLASMA PDM 160 0 8000000",
        "CONFIG PAL625 PLASMA PDM 321 120 8000000", "CONFIG PAL625 PLASMA PDM 160 241 8000000",
        "CONFIG PAL625 PLASMA PDM 160 120 999999999999999999999999", "CONFIG X PLASMA PDM 160 120 8000000",
        "CONFIG TAL UNKNOWN PDM 64 48 8000000", "CONFIG TAL GATE X 64 48 8000000", "TX", "START\nSTOP",
        "I\"NFO", "A B C D E F G H I"};
    for(const char *text:bad) {
        Command rejected=parse_text(text);assert(rejected.kind==CommandKind::INVALID);
        StreamGuard g;assert(g.arm(0,100));g.reject();assert(!g.start(1));
    }
    char embedded[]={'A','R','M',0,' ','1','0','0',0};
    assert(parse_command(embedded,8).kind==CommandKind::INVALID);
    char too_long[161];memset(too_long,'A',160);too_long[160]=0;
    assert(parse_command(too_long,160).kind==CommandKind::INVALID);
    assert(parse_command(NULL,1).kind==CommandKind::INVALID);
    StreamGuard g;assert(g.arm(0,100));assert(!g.arm(1,99));assert(!g.start(2));
    uint32_t n=0;assert(decimal_u32("4294967295",n) && n==UINT32_MAX);
    assert(!decimal_u32("4294967296",n));
}
static void benchmark() {
    printf("{\"evidence\":\"NATIVE PASS\",\"scope\":\"host CPU only\",\"results\":[");
    bool first=true;
    for(unsigned rate:{4000000U,8000000U,20000000U,80000000U}) for(unsigned mode=0;mode<3;++mode) {
        Config c=make_config(Profile::PAL625,rate,160,120);EncoderState s;uint8_t out[640];uint32_t hash=2166136261U;
        auto begin=std::chrono::steady_clock::now();
        for(unsigned i=0;i<625;++i) {
            render_line(c,Scene::PLASMA,0,uint16_t(i),Encoding(mode),s,out,sizeof out);
            for(unsigned j=0;j<c.line_bits/8;++j)hash=(hash^out[j])*16777619U;
        }
        const double sec=std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();
        printf("%s{\"rate\":%u,\"encoder\":\"%s\",\"lines\":625,\"seconds\":%.9f,\"lines_per_second\":%.3f,\"fnv1a32\":%u}",first?"":",",rate,encoding_name(Encoding(mode)),sec,625/sec,hash);first=false;
    }
    printf("]}\n");
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    if(!strcmp(argv[1],"encoders"))encoders();
    else if(!strcmp(argv[1],"timing"))timing();
    else if(!strcmp(argv[1],"render"))render();
    else if(!strcmp(argv[1],"invalid"))invalid();
    else if(!strcmp(argv[1],"guard"))guard();
    else if(!strcmp(argv[1],"clock"))clock_checks();
    else if(!strcmp(argv[1],"protocol"))protocol();
    else if(!strcmp(argv[1],"benchmark")){benchmark();return 0;}
    else return 2;
    printf("{\"case\":\"%s\",\"status\":\"PASS\",\"evidence\":\"NATIVE PASS\"}\n",argv[1]);return 0;
}
