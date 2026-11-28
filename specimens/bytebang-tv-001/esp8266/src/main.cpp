// SPDX-License-Identifier: LGPL-2.1-or-later
// Original bounded internal-DMA specimen, with register setup informed by the
// Arduino ESP8266 core's LGPL I2S driver (Hristo Gochkov, 2015) and Espressif TRM.
// See ../NOTICE.md. No GPIO mux to I2S is performed: GPIO3 remains UART RX.
#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <esp8266_peri.h>
extern "C" {
#include <ets_sys.h>
#include <osapi.h>
#include <user_interface.h>
}
#include <errno.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include "../../common/bytebang_core.h"
#include "../../common/bytebang_protocol.h"
#include "elapsed_clock.h"

using namespace bytebang;
namespace {
constexpr unsigned SLOT_COUNT=8, MAX_WORDS=160;
struct DmaDescriptor {
    uint32_t size:12, length:12, reserved:5, sub_sof:1, eof:1;
    volatile uint32_t owner:1;
    uint32_t *buffer;
    DmaDescriptor *next;
};
static_assert(sizeof(DmaDescriptor)==12,"ESP8266 SLC descriptor layout");
alignas(4) DmaDescriptor descriptors[SLOT_COUNT];
alignas(4) uint32_t buffers[SLOT_COUNT][MAX_WORDS];
uint8_t scratch[MAX_WORDS*4];
volatile bool ready[SLOT_COUNT];
volatile uint8_t queue[SLOT_COUNT], read_pos=0,write_pos=0,expected_eof=0;
volatile uint32_t completed=0,underruns=0,descriptor_errors=0,stop_us=0;
volatile bool running=false,expired=false,faulted=false;
Config cfg=make_config(Profile::PAL625,4000000,160,120);
Scene scene=Scene::PLASMA;
Encoding encoder=Encoding::PDM;
EncoderState encoder_state;
StreamGuard gate;
uint32_t next_line=0,next_frame=0,render_us=0,max_render_us=0,min_heap=0;
bytebang_esp8266::ElapsedClock elapsed_clock;
char input[160];size_t input_len=0;bool discard_line=false;
char reply[1536], output_queue[2048];uint16_t output_read=0,output_write=0;
uint32_t serial_reply_drops=0;
const char *active_command="EVENT";
void emit(const char *format,...) {
    va_list args;va_start(args,format);
    const int n=vsnprintf(reply,sizeof reply,format,args);va_end(args);
    if(n<0 || unsigned(n)>=sizeof reply || unsigned(uint16_t(output_write-output_read))+unsigned(n)>sizeof output_queue) {
        ++serial_reply_drops;return;
    }
    for(int i=0;i<n;++i)output_queue[output_write++%sizeof output_queue]=reply[i];
}
void service_output() {
    unsigned available=unsigned(Serial.availableForWrite());
    if(available>32)available=32;
    while(available-- && output_read!=output_write)Serial.write(uint8_t(output_queue[output_read++%sizeof output_queue]));
}

void IRAM_ATTR halt_dma_isr() {
    I2SC &= ~(I2STXS|I2SRXS);
    SLCRXL |= SLCRXLE; SLCTXL |= SLCTXLE;
    SLCIE=0;
    if(running)elapsed_clock.halt(system_get_time());
    running=false;
}
void IRAM_ATTR dma_isr() {
    const uint32_t status=SLCIS;
    SLCIC=0xffffffffU;
    if(!running)return;
    if(int32_t(system_get_time()-stop_us)>=0) {expired=true;halt_dma_isr();return;}
    if(status&(SLCIRXDER|SLCITXDER|SLCITXDE|SLCIRXU)) {
        ++descriptor_errors;faulted=true;halt_dma_isr();return;
    }
    if(status&SLCIRXEOF) {
        const uintptr_t address=uintptr_t(SLCRXEDA);
        // Avoid non-power-of-two division helpers in interrupt context.
        uint8_t index=0xff;
        for(uint8_t i=0;i<SLOT_COUNT;++i)if(address==uintptr_t(&descriptors[i]))index=i;
        if(index==0xff) {++descriptor_errors;faulted=true;halt_dma_isr();return;}
        if(index!=expected_eof || !ready[index]) {
            ++descriptor_errors;faulted=true;halt_dma_isr();return;
        }
        ++completed;ready[index]=false;expected_eof=uint8_t((index+1)%SLOT_COUNT);
        // A late producer is a recorded discontinuity. Do not silently replay stale data.
        if(!ready[expected_eof] || uint8_t(write_pos-read_pos)>=SLOT_COUNT-1) {
            ++underruns;faulted=true;halt_dma_isr();return;
        }
        queue[write_pos%SLOT_COUNT]=index;++write_pos;
    }
}
void stop_dma() {
    ETS_SLC_INTR_DISABLE();
    halt_dma_isr();SLCIC=0xffffffffU;
    elapsed_clock.acknowledge();gate.stop();
}
bool fill_slot(unsigned index) {
    const uint32_t before=system_get_time();
    const size_t n=render_line(cfg,scene,next_frame,uint16_t(next_line),encoder,encoder_state,scratch,sizeof scratch);
    if(n!=cfg.line_bits/8U)return false;
    pack_i2s_words(scratch,buffers[index],n/4);
    const uint32_t dt=system_get_time()-before;render_us+=dt;if(dt>max_render_us)max_render_us=dt;
    if(++next_line==cfg.total_lines) {next_line=0;++next_frame;}
    const bool protect=running;
    if(protect)ETS_SLC_INTR_DISABLE();
    descriptors[index].owner=1;
    __asm__ __volatile__("memw" ::: "memory");
    ready[index]=true;
    if(protect)ETS_SLC_INTR_ENABLE();
    return true;
}
bool supported_rate(uint32_t r) {
    return r==4000000U || r==8000000U || r==10000000U || r==16000000U ||
           r==20000000U || r==40000000U || r==80000000U;
}
bool start_dma() {
    if(!validate(cfg) || !supported_rate(cfg.bit_rate))return false;
    if(!gate.start(millis()))return false;
    ETS_SLC_INTR_DISABLE();
    halt_dma_isr();
    read_pos=write_pos=expected_eof=0;completed=underruns=descriptor_errors=0;
    expired=faulted=false;render_us=max_render_us=0;next_line=next_frame=0;encoder_state.reset();
    min_heap=ESP.getFreeHeap();
    for(unsigned i=0;i<SLOT_COUNT;++i) {
        ready[i]=false;
        if(!fill_slot(i)) {gate.stop();return false;}
        descriptors[i].size=cfg.line_bits/8U;descriptors[i].length=cfg.line_bits/8U;
        descriptors[i].reserved=0;descriptors[i].sub_sof=0;descriptors[i].eof=1;descriptors[i].owner=1;
        descriptors[i].buffer=buffers[i];descriptors[i].next=&descriptors[(i+1)%SLOT_COUNT];
    }
    // Peripheral setup only. No pinMode/PIN_FUNC_SELECT call targets I2S data/clocks.
    I2S_CLK_ENABLE();
    I2SC=I2SRST;I2SC=0;I2SIE=0;I2SIC=0x3f;
    I2SFC=(I2SFC&~(I2SDE|(I2STXFMM<<I2STXFM)|(I2SRXFMM<<I2SRXFM)))|I2SDE;
    I2SCC&=~((I2STXCMM<<I2STXCM)|(I2SRXCMM<<I2SRXCM));
    // Nominal bitclock = 160 MHz / divider. This is register arithmetic, not observed output.
    I2SC=I2SRF|I2SMR|I2SRSM|(1U<<I2SBD)|((160000000U/cfg.bit_rate)<<I2SCD);
    SLCC0|=SLCRXLR|SLCTXLR;SLCC0&=~(SLCRXLR|SLCTXLR);
    SLCC0=(SLCC0&~(SLCMM<<SLCM))|(1U<<SLCM);
    SLCRXDC=(SLCRXDC|SLCBINR|SLCBTNR)&~(SLCBRXFE|SLCBRXEM|SLCBRXFM);
    SLCIC=0xffffffffU;
    // I2S TX consumes the SLC RX link. TX link is an unused valid descriptor.
    SLCRXL=uint32_t(uintptr_t(&descriptors[0]))&0x000fffffU;
    SLCTXL=uint32_t(uintptr_t(&descriptors[1]))&0x000fffffU;
    ETS_SLC_INTR_ATTACH(dma_isr,NULL);
    SLCIE=SLCIRXEOF|SLCIRXDER|SLCITXDER|SLCITXDE|SLCIRXU;
    __asm__ __volatile__("memw" ::: "memory");
    const uint32_t started=system_get_time();
    elapsed_clock.start(started);stop_us=started+gate.duration*1000U;
    running=true;
    SLCTXL|=SLCTXLS;SLCRXL|=SLCRXLS;
    // Enable the peripheral before unmasking: a pending fault ISR may halt it,
    // and no remaining start instruction may undo that halt.
    I2SC|=I2STXS;ETS_SLC_INTR_ENABLE();
    return true;
}
void service_dma() {
    if(!running)return;
    if(int32_t(system_get_time()-stop_us)>=0) {expired=true;stop_dma();return;}
    if(read_pos!=write_pos) {
        ETS_SLC_INTR_DISABLE();
        const unsigned slot=queue[read_pos%SLOT_COUNT];++read_pos;
        ETS_SLC_INTR_ENABLE();
        if(!fill_slot(slot)) {faulted=true;stop_dma();}
    }
    const uint32_t heap=ESP.getFreeHeap();if(heap<min_heap)min_heap=heap;
}
const char *state_name() {
    if(running)return "RUNNING";
    if(faulted)return "FAULT";
    return gate.state==StreamGuard::State::ARMED ? "ARMED" : "STOPPED";
}
void error(const char *code) {
    gate.reject();
    emit("{\"protocol\":\"BYTEBANG/1\",\"ok\":false,\"command\":\"%s\",\"error\":\"%s\",\"state\":\"%s\"}\n",active_command,code,state_name());
}
void status(const char *command) {
    if(running) {
        emit("{\"protocol\":\"BYTEBANG/1\",\"ok\":true,\"command\":\"%s\",\"source\":\"LIVE_DEVICE\",\"evidence\":\"DEVICE_TELEMETRY\",\"state\":\"RUNNING\",\"backend\":\"I2S-SLC-INTERNAL\",\"gpio_output\":false,\"lines_completed\":%lu,\"underruns\":%lu,\"serial_reply_drops\":%lu}\n",command,(unsigned long)completed,(unsigned long)underruns,(unsigned long)serial_reply_drops);
        return;
    }
    const uint32_t elapsed=elapsed_clock.elapsed(system_get_time());
    const uint32_t words=cfg.line_bits/32U;
    emit("{\"protocol\":\"BYTEBANG/1\",\"ok\":true,\"command\":\"%s\",\"source\":\"LIVE_DEVICE\",\"evidence\":\"DEVICE_TELEMETRY\",\"firmware\":\"bytebang-esp8266-%s\",\"chip\":\"ESP8266\",\"backend\":\"I2S-SLC-INTERNAL\",\"state\":\"%s\",\"running\":%s,\"radio\":\"OFF\",\"gpio_output\":false,\"format\":\"%s\",\"scene\":\"%s\",\"encoder\":\"%s\",\"width\":%u,\"height\":%u,\"nominal_bitrate\":%lu,\"line_bits\":%lu,\"total_lines\":%u,\"lines_completed\":%lu,\"bytes_completed\":%lu,\"elapsed_us\":%lu,\"underruns\":%lu,\"descriptor_errors\":%lu,\"expired\":%s,\"heap\":%lu,\"min_heap\":%lu,\"render_us\":%lu,\"max_render_us\":%lu,\"cpu_mhz\":%u,\"cpu_utilisation\":null,\"thermal_c\":null,\"serial_reply_drops\":%lu,\"dma_bytes\":%u,\"digital_output\":\"NOT_RUN\"}\n",
        command,BYTEBANG_FIRMWARE_VERSION,state_name(),running?"true":"false",profile_name(cfg.profile),scene_name(scene),encoding_name(encoder),cfg.width,cfg.height,
        (unsigned long)cfg.bit_rate,(unsigned long)cfg.line_bits,cfg.total_lines,(unsigned long)completed,(unsigned long)(completed*words*4U),
        (unsigned long)elapsed,(unsigned long)underruns,(unsigned long)descriptor_errors,expired?"true":"false",(unsigned long)ESP.getFreeHeap(),
        (unsigned long)min_heap,(unsigned long)render_us,(unsigned long)max_render_us,ESP.getCpuFreqMHz(),(unsigned long)serial_reply_drops,unsigned(sizeof buffers+sizeof descriptors));
}
void benchmark(uint32_t count) {
    uint32_t hash=2166136261U;EncoderState state;
    const uint32_t begin=system_get_time();
    for(uint32_t i=0;i<count;++i) {
        const size_t n=render_line(cfg,scene,i/cfg.total_lines,uint16_t(i%cfg.total_lines),encoder,state,scratch,sizeof scratch);
        for(size_t j=0;j<n;++j)hash=(hash^scratch[j])*16777619U;
        if(!(i%8U))yield();
    }
    const uint32_t us=system_get_time()-begin;
    emit("{\"protocol\":\"BYTEBANG/1\",\"ok\":true,\"command\":\"BENCH\",\"evidence\":\"DEVICE_TELEMETRY\",\"scope\":\"generation_only_no_dma\",\"lines\":%lu,\"elapsed_us\":%lu,\"fnv1a32\":%lu,\"nominal_bitrate\":%lu,\"heap\":%lu,\"radio\":\"OFF\",\"gpio_output\":false}\n",(unsigned long)count,(unsigned long)us,(unsigned long)hash,(unsigned long)cfg.bit_rate,(unsigned long)ESP.getFreeHeap());
}
void command(char *line,size_t length) {
    const Command cmd=parse_command(line,length);
    active_command=cmd.name;
    if(cmd.kind==CommandKind::INVALID) {error(cmd.error);return;}
    if(cmd.kind==CommandKind::STOP) {stop_dma();status("STOP");return;}
    if(cmd.kind==CommandKind::INFO || cmd.kind==CommandKind::STATUS) {status(cmd.name);return;}
    if(cmd.kind==CommandKind::CONFIG) {
        if(running) {error("BUSY");return;}
        if(!supported_rate(cmd.config.bit_rate)) {error("UNSUPPORTED_RATE");return;}
        gate.stop();faulted=false;cfg=cmd.config;scene=cmd.scene;encoder=cmd.encoding;status("CONFIG");return;
    }
    if(cmd.kind==CommandKind::ARM) {
        if(running || !gate.arm(millis(),cmd.argument)) {error("INVALID_ARM");return;}
        faulted=false;status("ARM");return;
    }
    if(cmd.kind==CommandKind::START) {
        if(running || !start_dma()) {error("NOT_ARMED_OR_START_FAILED");return;}
        status("START");return;
    }
    if(cmd.kind==CommandKind::BENCH) {
        if(running) {error("BUSY");return;}
        gate.stop();benchmark(cmd.argument);return;
    }
}

}
void preinit() { ESP8266WiFiClass::preinitWiFiOff(); }
void setup() {
    WiFi.persistent(false);WiFi.mode(WIFI_OFF);wifi_set_opmode_current(NULL_MODE);
    Serial.begin(115200);Serial.setTimeout(10);
    min_heap=ESP.getFreeHeap();status("EVENT");
}
void loop() {
    service_dma();service_output();
    if(!running && elapsed_clock.pending) {stop_dma();status("EVENT");}
    if(!running)gate.poll(millis());
    // Bound command work per loop so a large host write cannot starve the DMA feeder.
    for(unsigned count=0;count<16 && Serial.available();++count) {
        const char ch=char(Serial.read());
        if(ch=='\n') {
            if(discard_line) {active_command="EVENT";error("COMMAND_TOO_LONG");}
            else {input[input_len]=0;command(input,input_len);}
            input_len=0;discard_line=false;
        } else if(!discard_line) {
            if(input_len+1>=sizeof input) {discard_line=true;input_len=0;}
            else input[input_len++]=ch;
        }
    }
    if(!running)yield();
}
