#ifndef BYTEBANG_CORE_H
#define BYTEBANG_CORE_H
// Original BYTEBANG portable algorithms. No SDK, heap allocation, or RF code.
// Wire convention: bit 7 of byte 0 is transmitted first.
#include <stddef.h>
#include <stdint.h>
#include <string.h>

namespace bytebang {
enum class Profile : uint8_t { PAL625, PAL312, TAL };
enum class Scene : uint8_t { PLASMA, GATE, KALEIDO, TESTCARD };
enum class Encoding : uint8_t { PWM, PDM, SIGMA_DELTA };
struct Config {
    Profile profile;
    uint32_t bit_rate;
    uint16_t width, height, total_lines;
    uint32_t line_bits, hsync_bits, active_start_bits, active_bits;
    uint16_t active_start_line, active_lines;
    bool reverse_x, reverse_y;
};
inline uint32_t ns_bits(uint32_t rate, uint32_t ns) {
    return uint32_t((uint64_t(rate) * ns + 500000000ULL) / 1000000000ULL);
}
inline Config make_config(Profile p, uint32_t bit_rate = 80000000,
                          uint16_t width = 160, uint16_t height = 120) {
    Config c = {};
    c.profile = p; c.bit_rate = bit_rate; c.width = width; c.height = height;
    c.line_bits = ns_bits(bit_rate, 64000);
    c.hsync_bits = ns_bits(bit_rate, 4700);
    c.active_start_bits = ns_bits(bit_rate, 10500);
    c.active_bits = ns_bits(bit_rate, 52000);
    if (p == Profile::PAL625) {
        c.total_lines = 625; c.active_start_line = 22; c.active_lines = 576;
    } else if (p == Profile::PAL312) {
        c.total_lines = 312; c.active_start_line = 22; c.active_lines = 288;
    } else {
        c.active_start_line = 16; c.active_lines = height;
        c.total_lines = uint16_t((uint32_t(height) + 47U) & ~15U);
    }
    return c;
}
inline bool validate(const Config &c) {
    if (unsigned(c.profile) > unsigned(Profile::TAL) || c.bit_rate < 1000000U ||
        c.bit_rate > 80000000U || !c.width || c.width > 320 ||
        !c.height || c.height > 240 || c.total_lines < 32 || c.total_lines > 625 ||
        c.line_bits < 64 || c.line_bits > 5120 || (c.line_bits & 31U) ||
        !c.hsync_bits || c.hsync_bits >= c.line_bits / 4 ||
        c.active_start_bits < c.hsync_bits || !c.active_bits ||
        c.active_bits < c.width || c.active_start_bits >= c.line_bits ||
        c.active_bits > c.line_bits - c.active_start_bits ||
        !c.active_lines || c.active_start_line < 8) return false;
    if (c.profile == Profile::PAL625 || c.profile == Profile::PAL312) {
        if (uint64_t(c.line_bits) * 1000000ULL != uint64_t(c.bit_rate) * 64ULL ||
            c.hsync_bits != ns_bits(c.bit_rate, 4700) ||
            c.active_start_bits != ns_bits(c.bit_rate, 10500) ||
            c.active_bits != ns_bits(c.bit_rate, 52000) ||
            c.active_start_line != 22) return false;
        return c.profile == Profile::PAL625 ?
            c.total_lines == 625 && c.active_lines == 576 :
            c.total_lines == 312 && c.active_lines == 288;
    }
    return uint32_t(c.active_start_line) + c.active_lines <= c.total_lines;
}
inline const char *profile_name(Profile p) {
    return p == Profile::PAL625 ? "PAL625" : p == Profile::PAL312 ? "PAL312" : "TAL";
}
inline const char *scene_name(Scene s) {
    return s == Scene::PLASMA ? "PLASMA" : s == Scene::GATE ? "GATE" :
           s == Scene::KALEIDO ? "KALEIDO" : "TESTCARD";
}
inline const char *encoding_name(Encoding e) {
    return e == Encoding::PWM ? "PWM" : e == Encoding::PDM ? "PDM" : "SIGMA_DELTA";
}
inline bool parse_profile(const char *s, Profile &p) {
    if (!strcmp(s,"PAL625")) p=Profile::PAL625;
    else if (!strcmp(s,"PAL312")) p=Profile::PAL312;
    else if (!strcmp(s,"TAL")) p=Profile::TAL;
    else return false;
    return true;
}
inline bool parse_scene(const char *s, Scene &v) {
    if (!strcmp(s,"PLASMA")) v=Scene::PLASMA;
    else if (!strcmp(s,"GATE")) v=Scene::GATE;
    else if (!strcmp(s,"KALEIDO")) v=Scene::KALEIDO;
    else if (!strcmp(s,"TESTCARD")) v=Scene::TESTCARD;
    else return false;
    return true;
}
inline bool parse_encoding(const char *s, Encoding &v) {
    if (!strcmp(s,"PWM")) v=Encoding::PWM;
    else if (!strcmp(s,"PDM")) v=Encoding::PDM;
    else if (!strcmp(s,"SIGMA_DELTA")) v=Encoding::SIGMA_DELTA;
    else return false;
    return true;
}
struct EncoderState {
    int32_t error;
    uint8_t phase;
    EncoderState() : error(0), phase(0) {}
    void reset() { error=0; phase=0; }
};
inline uint8_t reverse8(uint8_t v) {
    v = uint8_t(((v & 0x55U) << 1) | ((v >> 1) & 0x55U));
    v = uint8_t(((v & 0x33U) << 2) | ((v >> 2) & 0x33U));
    return uint8_t((v << 4) | (v >> 4));
}
inline uint8_t encode_bit(uint8_t level, Encoding method, EncoderState &s) {
    uint8_t value;
    if (method == Encoding::SIGMA_DELTA) {
        s.error += level;
        value = uint8_t(s.error >= 255);
        if (value) s.error -= 255;
    } else if (method == Encoding::PWM) {
        const uint16_t count = uint16_t((uint16_t(level) * 8U + 127U) / 255U);
        value = uint8_t((s.phase & 7U) < count);
    } else {
        // Ordered distributed-density sequence. Endpoints are exact; period256.
        value = uint8_t(level == 255 || reverse8(s.phase) < level);
    }
    ++s.phase;
    return value;
}
inline uint8_t triangle(uint32_t phase) {
    const uint16_t v = uint16_t(phase & 511U);
    return uint8_t(v < 256 ? v : 511-v);
}
inline uint8_t pixel(Scene scene, uint16_t x, uint16_t y, uint32_t frame,
                     uint16_t width, uint16_t height) {
    const uint32_t t = frame & 65535U;
    if (scene == Scene::PLASMA)
        return uint8_t((uint16_t(triangle(uint32_t(x)*7U+t*3U)) +
                       triangle(uint32_t(y)*9U+t*2U) +
                       triangle(uint32_t(x+y)*4U+t*5U)) / 3U);
    int32_t dx = int32_t(x)*2-int32_t(width), dy = int32_t(y)*2-int32_t(height);
    uint32_t ax=uint32_t(dx < 0 ? -dx : dx), ay=uint32_t(dy < 0 ? -dy : dy);
    if (scene == Scene::GATE) {
        uint32_t radius = ax > ay ? ax : ay;
        uint32_t z = 4096U / (radius+8U);
        return uint8_t((((z+t*3U) >> 3) & 1U) ?
                       (128U+triangle(z+t*2U)/2U) : triangle(ax+ay+t)/3U);
    }
    if (scene == Scene::KALEIDO) {
        if (ay > ax) { const uint32_t v=ax; ax=ay; ay=v; }
        return triangle(ax*9U+ay*5U+(ax*ay>>2)+t*4U);
    }
    const uint32_t bar = uint32_t(x)*8U/width;
    if (uint32_t(y)*4U/height == 3U) return uint8_t(((x/4U+y/4U+t/2U)&1U)*255U);
    return uint8_t(bar*255U/7U);
}
inline int32_t active_row(const Config &c, uint16_t line) {
    if (c.profile == Profile::PAL625) {
        if (line >= 22 && line < 310) return int32_t(line-22)*2;
        if (line >= 335 && line < 623) return int32_t(line-335)*2+1;
        return -1;
    }
    if (line < c.active_start_line || line >= c.active_start_line+c.active_lines)
        return -1;
    return line-c.active_start_line;
}
inline bool is_sync(const Config &c, uint16_t line, uint32_t bit) {
    const uint32_t half = c.line_bits/2;
    const uint32_t h = uint32_t(line)*2U + uint32_t(bit >= half);
    const uint32_t q = bit % half;
    if (c.profile == Profile::PAL625 || c.profile == Profile::PAL312) {
        const uint32_t local = c.profile == Profile::PAL625 ? h%625U : h;
        if (local < 5 || (local >= 10 && local < 15))
            return q < ns_bits(c.bit_rate,2350);
        if (local < 10) return q < half-c.hsync_bits;
    } else if (line < 3) {
        return bit < c.line_bits-c.hsync_bits;
    }
    return bit < c.hsync_bits;
}
inline uint8_t signal_level(const Config &c, Scene scene, uint32_t frame,
                            uint16_t line, uint32_t bit) {
    if (is_sync(c,line,bit)) return 0;
    const int32_t row = active_row(c,line);
    if (row < 0 || bit < c.active_start_bits || bit >= c.active_start_bits+c.active_bits)
        return 77; // normalised blanking/black: 0.3 of full white excursion.
    uint16_t x=uint16_t((bit-c.active_start_bits)*c.width/c.active_bits);
    uint16_t y=uint16_t(uint32_t(row)*c.height/c.active_lines);
    if (c.reverse_x) x=uint16_t(c.width-1U-x);
    if (c.reverse_y) y=uint16_t(c.height-1U-y);
    const uint8_t luma=pixel(scene,x,y,frame,c.width,c.height);
    return uint8_t(77U+(uint16_t(luma)*178U+127U)/255U);
}
// Encoder-specialised run writer: pixels and sync edges retain exact bit boundaries.
inline void write_run(uint8_t level, uint32_t begin, uint32_t end, Encoding method,
                      EncoderState &state, uint8_t *out) {
    static const uint8_t distributed[9]={0x00,0x80,0x88,0xa8,0xaa,0xea,0xee,0xfe,0xff};
    uint32_t i=begin;
    while (i<end && (i&7U)) {
        out[i>>3] |= uint8_t(encode_bit(level,method,state) << (7U-(i&7U))); ++i;
    }
    while (i+8U<=end) {
        uint8_t packed=0;
        if (method==Encoding::PWM && !(state.phase&7U)) {
            const unsigned n=(unsigned(level)*8U+127U)/255U;
            packed=uint8_t(0xffU << (8U-n)); state.phase=uint8_t(state.phase+8U);
        } else if (method==Encoding::PDM && !(state.phase&7U)) {
            int count=(int(level)-int(reverse8(state.phase))+31)/32;
            if (count<0) count=0;
            if (count>8 || level==255) count=8;
            packed=distributed[count]; state.phase=uint8_t(state.phase+8U);
        } else {
            for (unsigned k=0;k<8;++k) packed=uint8_t((packed<<1)|encode_bit(level,method,state));
        }
        out[i>>3]=packed; i+=8U;
    }
    while (i<end) {
        out[i>>3] |= uint8_t(encode_bit(level,method,state) << (7U-(i&7U))); ++i;
    }
}
// No dynamic storage. Scene evaluated once per source pixel, not per output bit.
// State spans consecutive lines; all blanking and sync edges are bit-exact.
inline size_t render_line(const Config &c, Scene scene, uint32_t frame, uint16_t line,
                          Encoding method, EncoderState &state, uint8_t *out, size_t cap) {
    if (!validate(c) || unsigned(scene)>unsigned(Scene::TESTCARD) ||
        unsigned(method)>unsigned(Encoding::SIGMA_DELTA) || line>=c.total_lines ||
        !out || cap<c.line_bits/8U || state.error<0 || state.error>=255) return 0;
    const size_t n=c.line_bits/8U;
    memset(out,0,n);
    const uint32_t half=c.line_bits/2U;
    const int32_t row=active_row(c,line);
    uint16_t y=row<0 ? 0 : uint16_t(uint32_t(row)*c.height/c.active_lines);
    if (c.reverse_y) y=uint16_t(c.height-1U-y);
    uint32_t i=0;
    while (i<c.line_bits) {
        const bool second=i>=half;
        const uint32_t h=uint32_t(line)*2U+unsigned(second);
        const uint32_t local=c.profile==Profile::PAL625 ? h%625U : h;
        uint32_t sync_start=0, sync_end=c.hsync_bits;
        if (c.profile!=Profile::TAL && local<15) {
            sync_start=second ? half : 0;
            sync_end=sync_start+((local>=5 && local<10) ? half-c.hsync_bits : ns_bits(c.bit_rate,2350));
        } else if (c.profile==Profile::TAL && line<3) sync_end=c.line_bits-c.hsync_bits;
        uint32_t end=c.line_bits;
        uint8_t level=77;
        if (i>=sync_start && i<sync_end) { level=0; end=sync_end; }
        else if (row>=0 && i>=c.active_start_bits && i<c.active_start_bits+c.active_bits) {
            const uint32_t x=(i-c.active_start_bits)*c.width/c.active_bits;
            end=c.active_start_bits+((x+1U)*c.active_bits+c.width-1U)/c.width;
            const uint16_t sx=c.reverse_x ? uint16_t(c.width-1U-x) : uint16_t(x);
            level=uint8_t(77U+(uint16_t(pixel(scene,sx,y,frame,c.width,c.height))*178U+127U)/255U);
        } else if (row>=0 && i<c.active_start_bits) end=c.active_start_bits;
        // Never leap over the second half-line's vertical pulse.
        if (i<half && end>half) end=half;
        if (end<=i) return 0;
        write_run(level,i,end,method,state,out);
        i=end;
    }
    return n;
}
inline uint32_t load_be32(const uint8_t *p) {
    return (uint32_t(p[0])<<24)|(uint32_t(p[1])<<16)|(uint32_t(p[2])<<8)|p[3];
}
// Arduino ESP8266 I2S sends two 16-bit samples per FIFO word. With RIGHT_FIRST
// configured as in the backend, the upper halfword is sent first; MSB first.
inline void pack_i2s_words(const uint8_t *bytes, uint32_t *words, size_t count) {
    for (size_t i=0;i<count;++i) words[i]=load_be32(bytes+4*i);
}
// Host-testable admission/state model. A queued DMA descriptor must not be reused
// until completion; a miss stops the experiment rather than silently repeating it.
class StreamGuard {
public:
    enum class State : uint8_t { STOPPED, ARMED, RUNNING, FAULT };
    State state;
    uint32_t deadline, duration, completions, underruns;
    StreamGuard() : state(State::STOPPED),deadline(0),duration(0),completions(0),underruns(0) {}
    bool arm(uint32_t now,uint32_t ms) {
        if (state==State::RUNNING) return false;
        if (ms<100 || ms>5000) {stop(); return false;}
        state=State::ARMED; deadline=now+5000U; duration=ms; return true;
    }
    bool start(uint32_t now) {
        if (state!=State::ARMED || int32_t(now-deadline)>=0) {stop(); return false;}
        state=State::RUNNING; deadline=now+duration; completions=0; underruns=0; return true;
    }
    bool poll(uint32_t now) {
        if ((state==State::RUNNING || state==State::ARMED) && int32_t(now-deadline)>=0) stop();
        return state==State::RUNNING;
    }
    void complete(bool next_ready) {
        if (state!=State::RUNNING) return;
        ++completions;
        if (!next_ready) {++underruns; state=State::FAULT;}
    }
    void reject() {if (state==State::ARMED) stop();}
    void stop() {state=State::STOPPED;}
};
} // namespace bytebang
#endif
