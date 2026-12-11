#!/usr/bin/env python3
"""Compile the actual prepared receiver's spool header function and verify it
against independently packed Python bytes after configuration changes."""
import argparse
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib

def function(source, name):
    start=source.index("static void "+name+"(")
    at=source.index("{",start);depth=1;end=at+1
    while depth:
        if source[end]=="{":depth+=1
        if source[end]=="}":depth-=1
        end+=1
    return source[start:end]

def check(firmware, compiler):
    source=(firmware/"main/targets/esp32s3/receiver.c").read_text()
    captured=source.index("spool_capture_frequency_mhz = frequency_mhz;")
    capture=source.index("static bool handle_spool_capture(void)")
    radio_start=source.index("if (!rx_radio_start(true))",capture)
    assert capture<captured<radio_start
    functions="\n".join(function(source,n) for n in ["spool_put_u16","spool_put_u32","spool_put_u64","spool_make_header"])
    prelude=r'''
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#define SPOOL_HEADER_BYTES 88u
#define SPOOL_CAPTURE_MS 4500u
static uint8_t spool_capture_id[16];
static uint32_t spool_capture_frequency_mhz,frequency_mhz;
typedef struct {uint32_t frame_count,stream_bytes,overflow_count,drop_count,stream_crc32;
 uint64_t sample_count,elapsed_us;uint16_t guard_flags;} ring_iqs_spool_info_t;
static uint32_t esp_rom_crc32_le(uint32_t old,const void *data,size_t n) {
 const uint8_t *p=data;uint32_t c=~old;
 while(n--){c^=*p++;for(unsigned j=0;j<8;j++)c=(c>>1)^((c&1)?0xedb88320u:0);}
 return ~c;
}
'''
    main=r'''
int main(void) {
 for(unsigned i=0;i<16;i++)spool_capture_id[i]=(uint8_t)i;
 frequency_mhz=2412;spool_capture_frequency_mhz=frequency_mhz;
 ring_iqs_spool_info_t info={.frame_count=1099,.sample_count=562616,.stream_bytes=1156004,
 .elapsed_us=4500001,.guard_flags=7,.stream_crc32=0x12345678};
 uint8_t before[88],after[88];spool_make_header(before,&info);
 for(unsigned f=2400;f<=2484;f++) {
  frequency_mhz=f;spool_make_header(after,&info);
  assert(!memcmp(before,after,88));
 }
 assert(frequency_mhz==2484);
 for(unsigned i=0;i<88;i++){printf("%02x",after[i]);}
 puts("");return 0;
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        src=Path(tmp)/"metadata.c";exe=Path(tmp)/"metadata"
        src.write_text(prelude+functions+main)
        subprocess.run([compiler,"-std=c11","-O2","-Wall","-Wextra","-Werror",str(src),"-o",str(exe)],check=True)
        actual=bytes.fromhex(subprocess.check_output([str(exe)],text=True).strip())
    expected=bytearray(88)
    struct.pack_into("<4sHH16sIIQIIIQIIIHBBBBHI",expected,0,b"SPH1",1,88,bytes(range(16)),
        0x3f,1099,562616,1156004,0,0,4500001,4500,2412,16000000,128,8,7,6,0,7,0x12345678)
    struct.pack_into("<I",expected,84,zlib.crc32(expected[:84]))
    assert actual==expected,(actual.hex(),expected.hex())
    print("Prepared receiver metadata PASS: original header function, 85 post-capture frequency changes, independent bytes/CRC")

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("firmware",type=Path);ap.add_argument("--cc",default="cc")
    a=ap.parse_args();check(a.firmware,a.cc)
