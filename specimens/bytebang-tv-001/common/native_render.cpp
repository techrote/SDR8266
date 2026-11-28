// Native raw-bitstream renderer for independent host-decoder qualification.
#include "bytebang_core.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <limits.h>
using namespace bytebang;
static bool number(const char *s,uint32_t &n) {
    if(!s || *s<'0' || *s>'9')return false;
    char *end=NULL;errno=0;unsigned long long v=strtoull(s,&end,10);
    if(errno || *end || v>UINT32_MAX)return false;
    n=uint32_t(v);return true;
}
int main(int argc,char **argv) {
    if(argc!=10) {
        fprintf(stderr,"usage: native_render OUTPUT.bin PAL625|PAL312|TAL PLASMA|GATE|KALEIDO|TESTCARD PWM|PDM|SIGMA_DELTA BITRATE WIDTH HEIGHT FIRST_FRAME FRAME_COUNT\n");return 2;
    }
    Profile profile;Scene scene;Encoding encoding;uint32_t rate,width,height,first,frames;
    if(!parse_profile(argv[2],profile)||!parse_scene(argv[3],scene)||!parse_encoding(argv[4],encoding)||
       !number(argv[5],rate)||!number(argv[6],width)||!number(argv[7],height)||
       !number(argv[8],first)||!number(argv[9],frames)||width>320||height>240||!frames||frames>8||first>UINT32_MAX-frames) {
        fprintf(stderr,"invalid arguments\n");return 2;
    }
    const Config c=make_config(profile,rate,uint16_t(width),uint16_t(height));
    if(!validate(c)) {fprintf(stderr,"invalid geometry/rate\n");return 2;}
    FILE *exists=fopen(argv[1],"rb");if(exists) {fclose(exists);fprintf(stderr,"refusing existing output\n");return 2;}
    FILE *f=fopen(argv[1],"wb");if(!f) {perror("open output");return 2;}
    EncoderState state;uint8_t line[640];uint32_t hash=2166136261U;size_t bytes=0;
    for(uint32_t frame=first;frame<first+frames;++frame) for(uint16_t y=0;y<c.total_lines;++y) {
        const size_t n=render_line(c,scene,frame,y,encoding,state,line,sizeof line);
        if(!n || fwrite(line,1,n,f)!=n) {fclose(f);fprintf(stderr,"render/write failed\n");return 1;}
        bytes+=n;for(size_t j=0;j<n;++j)hash=(hash^line[j])*16777619U;
    }
    if(fclose(f)) {perror("close output");return 1;}
    printf("{\"evidence\":\"NATIVE PASS\",\"algorithm\":\"portable_cpp_core\",\"bit_order\":\"MSB_FIRST\",\"profile\":\"%s\",\"scene\":\"%s\",\"encoder\":\"%s\",\"bitrate\":%u,\"line_bits\":%u,\"total_lines\":%u,\"width\":%u,\"height\":%u,\"first_frame\":%u,\"frames\":%u,\"bytes\":%zu,\"fnv1a32\":%u}\n",profile_name(profile),scene_name(scene),encoding_name(encoding),rate,c.line_bits,c.total_lines,width,height,first,frames,bytes,hash);
    return 0;
}
