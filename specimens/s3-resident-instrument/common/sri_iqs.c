#include "sri_iqs.h"
#include "sri_wire.h"
#include <string.h>
const char *sri_iqs_status_name(sri_iqs_status s) {
    static const char *const names[]={"OK","NEED_MORE","BACKPRESSURE","INVALID",
        "CRC","UNSUPPORTED","REORDERED","CONFIG_CHANGE","TRUNCATED","EPOCH_OVERFLOW"};
    return (unsigned)s<sizeof(names)/sizeof(names[0])?names[s]:"UNKNOWN";
}
static sri_iqs_status parse_header(const uint8_t *p,sri_iqs_frame *f,size_t *n) {
    if(memcmp(p,"IQS1",4)) return SRI_IQS_INVALID;
    *f=(sri_iqs_frame){.sequence=sri_get_u32(p+4),.first_index=sri_get_u64(p+8),
        .count=sri_get_u16(p+16),.bits=p[18],.flags=p[19],
        .decimation=sri_get_u16(p+20),.gain=p[22],.shift=p[23]};
    if(f->bits!=8) return SRI_IQS_UNSUPPORTED;
    if(!f->count||f->count>SRI_IQS_MAX_PAIRS||f->decimation<64||
       f->decimation>1024||(f->decimation&(f->decimation-1u))||
       f->shift>24||(f->flags&~3u)||f->first_index>UINT64_MAX-f->count)
        return SRI_IQS_INVALID;
    *n=SRI_IQS_HEADER_BYTES+(size_t)f->count*2u+4u;
    return SRI_IQS_OK;
}
sri_iqs_status sri_iqs_decode_frame(const uint8_t *p,size_t n,sri_iqs_frame *f,
                                   const uint8_t **payload,size_t *frame_bytes) {
    if(!p||!f||!payload||!frame_bytes) return SRI_IQS_INVALID;
    *frame_bytes=0;*payload=NULL;
    if(n<SRI_IQS_HEADER_BYTES) return SRI_IQS_NEED_MORE;
    size_t wanted=0;sri_iqs_status s=parse_header(p,f,&wanted);
    if(s!=SRI_IQS_OK) return s;
    *frame_bytes=wanted;
    if(n<wanted) return SRI_IQS_NEED_MORE;
    if(sri_crc32(0,p,wanted-4)!=sri_get_u32(p+wanted-4)) return SRI_IQS_CRC;
    *payload=p+SRI_IQS_HEADER_BYTES;
    return SRI_IQS_OK;
}
bool sri_iqs_init(sri_iqs_reader *r,const sri_iqs_config *c) {
    if(!r||!c||!c->generation||!c->sample_rate_hz) return false;
    sri_iqs_config config=*c; /* permit resetting with &reader.config */
    memset(r,0,sizeof(*r));r->config=config;r->current_epoch=config.epoch;
    r->wanted=SRI_IQS_HEADER_BYTES;
    return true;
}
static sri_iqs_status deliver(sri_iqs_reader *r,sri_iqs_sink sink,void *ctx) {
    sri_iqs_frame f;const uint8_t *payload=NULL;size_t frame_bytes=0;
    sri_iqs_status s=sri_iqs_decode_frame(r->bytes,r->fill,&f,&payload,&frame_bytes);
    if(s!=SRI_IQS_OK) return s;
    uint32_t sequence_delta=1;
    bool gap=(f.flags&1u)!=0;
    if(r->started) {
        if(f.decimation!=r->previous.decimation||f.shift!=r->previous.shift)
            return SRI_IQS_CONFIG_CHANGE;
        sequence_delta=f.sequence-r->previous.sequence; /* uint32 wrap valid */
        if(!sequence_delta||sequence_delta>0x7fffffffu||f.first_index<r->next_index)
            return SRI_IQS_REORDERED;
        gap|=sequence_delta!=1||f.first_index!=r->next_index;
    }
    uint32_t epoch=r->current_epoch;
    if(r->started&&gap) {
        if(epoch==UINT32_MAX)return SRI_IQS_EPOCH_OVERFLOW;
        epoch++;
    }
    sri_sample_meta m={.first_index=f.first_index,.timestamp_us=0,
        .generation=r->config.generation,.epoch=epoch,
        .config_id=r->config.config_id,.sample_rate_hz=r->config.sample_rate_hz,
        .count=f.count,.flags=(uint16_t)(SRI_FLAG_REPLAY|(gap?SRI_FLAG_GAP_BEFORE:0))};
    for(unsigned i=0;i<f.count;++i) {
        /* memcpy gives the byte representation of signed IQ8 without an
         * implementation-defined unsigned-to-signed conversion. */
        memcpy(&r->samples[i].i,payload+2u*i,1);
        memcpy(&r->samples[i].q,payload+2u*i+1u,1);
    }
    if(!sink(ctx,&m,r->samples,&f)) {r->stats.sink_refusals++;return SRI_IQS_BACKPRESSURE;}
    if(r->started) {
        if(f.first_index>r->next_index) {
            r->stats.sample_gaps++;r->stats.missing_samples+=f.first_index-r->next_index;
        }
        if(sequence_delta>1) {
            r->stats.sequence_gaps++;r->stats.missing_records+=sequence_delta-1u;
        }
        if(f.gain!=r->previous.gain) r->stats.gain_changes++;
    }
    if(f.flags&1u) r->stats.acquisition_gap_flags++;
    if(f.flags&2u) r->stats.raw_drop_flags++;
    r->stats.accepted_frames++;r->stats.accepted_samples+=f.count;
    r->previous=f;r->next_index=f.first_index+f.count;r->started=true;r->current_epoch=epoch;
    r->fill=0;r->wanted=SRI_IQS_HEADER_BYTES;
    return SRI_IQS_OK;
}
sri_iqs_status sri_iqs_feed(sri_iqs_reader *r,const uint8_t *p,size_t n,size_t *used,
                           sri_iqs_sink sink,void *ctx) {
    if(used) *used=0;
    if(!r||(!p&&n)||!used||!sink||r->finished||!r->config.generation)
        return SRI_IQS_INVALID;
    if(r->fault!=SRI_IQS_OK) return r->fault;
    for(;;) {
        if(r->fill==r->wanted) {
            if(r->wanted==SRI_IQS_HEADER_BYTES) {
                sri_iqs_frame f;size_t wanted=0;
                sri_iqs_status s=parse_header(r->bytes,&f,&wanted);
                if(s!=SRI_IQS_OK) {r->fault=s;return s;}
                r->wanted=wanted;
            } else {
                sri_iqs_status s=deliver(r,sink,ctx);
                if(s!=SRI_IQS_OK) {
                    if(s!=SRI_IQS_BACKPRESSURE) r->fault=s;
                    return s;
                }
            }
        }
        if(*used==n) return r->fill?SRI_IQS_NEED_MORE:SRI_IQS_OK;
        size_t amount=r->wanted-r->fill;
        if(amount>n-*used) amount=n-*used;
        memcpy(r->bytes+r->fill,p+*used,amount);
        r->fill+=amount;*used+=amount;
    }
}
sri_iqs_status sri_iqs_finish(sri_iqs_reader *r) {
    if(!r||!r->config.generation) return SRI_IQS_INVALID;
    if(r->fault!=SRI_IQS_OK) return r->fault;
    if(r->fill==r->wanted&&r->fill>SRI_IQS_HEADER_BYTES) return SRI_IQS_BACKPRESSURE;
    if(r->fill) return r->fault=SRI_IQS_TRUNCATED;
    r->finished=true;return SRI_IQS_OK;
}
