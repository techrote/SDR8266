#ifndef BYTEBANG_PROTOCOL_H
#define BYTEBANG_PROTOCOL_H
#include "bytebang_core.h"
namespace bytebang {
enum class CommandKind : uint8_t { INVALID, INFO, STATUS, CONFIG, ARM, START, STOP, BENCH };
struct Command {
    CommandKind kind;
    const char *name;
    const char *error;
    Config config;
    Scene scene;
    Encoding encoding;
    uint32_t argument;
    Command() : kind(CommandKind::INVALID),name("UNKNOWN"),error("INVALID_COMMAND"),
                config(),scene(Scene::PLASMA),encoding(Encoding::PDM),argument(0) {}
};
inline bool decimal_u32(const char *s,uint32_t &result) {
    if(!s || !*s)return false;
    uint32_t v=0;
    while(*s) {
        if(*s<'0' || *s>'9')return false;
        const uint32_t digit=uint32_t(*s++-'0');
        if(v>(UINT32_MAX-digit)/10U)return false;
        v=v*10U+digit;
    }
    result=v;return true;
}
// Mutates one bounded line in place. Caller supplies length+1 writable bytes.
// Embedded NUL/control/non-ASCII bytes and extra tokens are rejected.
inline Command parse_command(char *line,size_t length) {
    Command out;
    if(!line || !length || length>=160) {out.error="INVALID_LINE";return out;}
    for(size_t i=0;i<length;++i)
        if((uint8_t(line[i])<32 && line[i]!='\t' && line[i]!='\r') || uint8_t(line[i])>126) {
            out.error="INVALID_BYTE";return out;
        }
    line[length]=0;
    char *token[8]={};unsigned count=0;size_t at=0;
    while(at<length) {
        while(at<length && (line[at]==' '||line[at]=='\t'||line[at]=='\r'))line[at++]=0;
        if(at==length)break;
        if(count==8) {out.error="TOO_MANY_ARGUMENTS";return out;}
        token[count++]=line+at;
        while(at<length && line[at]!=' '&&line[at]!='\t'&&line[at]!='\r')++at;
    }
    if(!count)return out;
    const char *names[]={"INFO","STATUS","CONFIG","ARM","START","STOP","BENCH"};
    CommandKind kind=CommandKind::INVALID;
    for(unsigned i=0;i<7;++i)if(!strcmp(token[0],names[i])) {kind=CommandKind(i+1);out.name=names[i];}
    if(kind==CommandKind::INVALID)return out;
    out.error="INVALID_ARGUMENTS";
    if(kind==CommandKind::INFO || kind==CommandKind::STATUS || kind==CommandKind::START || kind==CommandKind::STOP) {
        if(count!=1)return out;
    } else if(kind==CommandKind::CONFIG) {
        Profile p;uint32_t w,h,rate;
        if(count!=7 || !parse_profile(token[1],p) || !parse_scene(token[2],out.scene) ||
           !parse_encoding(token[3],out.encoding) || !decimal_u32(token[4],w) ||
           !decimal_u32(token[5],h) || !decimal_u32(token[6],rate) || w>320 || h>240)return out;
        out.config=make_config(p,rate,uint16_t(w),uint16_t(h));
        if(!validate(out.config))return out;
    } else {
        if(count!=2 || !decimal_u32(token[1],out.argument))return out;
        if(kind==CommandKind::ARM && (out.argument<100 || out.argument>5000))return out;
        if(kind==CommandKind::BENCH && (!out.argument || out.argument>625))return out;
    }
    out.kind=kind;out.error=nullptr;return out;
}
}
#endif
