#include "sri_wire.h"
#include <string.h>

void sri_put_u16(uint8_t *p, uint16_t x) {
    p[0]=(uint8_t)x; p[1]=(uint8_t)(x>>8);
}
void sri_put_u32(uint8_t *p, uint32_t x) {
    for(unsigned i=0;i<4;++i) p[i]=(uint8_t)(x>>(8*i));
}
void sri_put_u64(uint8_t *p, uint64_t x) {
    for(unsigned i=0;i<8;++i) p[i]=(uint8_t)(x>>(8*i));
}
uint16_t sri_get_u16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0]|(uint16_t)((uint16_t)p[1]<<8));
}
uint32_t sri_get_u32(const uint8_t *p) {
    uint32_t v=0; for(unsigned i=0;i<4;++i) v|=(uint32_t)p[i]<<(8*i);
    return v;
}
uint64_t sri_get_u64(const uint8_t *p) {
    uint64_t v=0; for(unsigned i=0;i<8;++i) v|=(uint64_t)p[i]<<(8*i);
    return v;
}
uint32_t sri_crc32_reference(uint32_t previous, const void *bytes, size_t count) {
    const uint8_t *p=(const uint8_t *)bytes; uint32_t crc=~previous;
    for(size_t i=0;i<count;++i) {
        crc^=p[i];
        for(unsigned bit=0;bit<8;++bit)
            crc=(crc>>1)^(0xedb88320u&(0u-(crc&1u)));
    }
    return ~crc;
}
uint32_t sri_crc32(uint32_t previous,const void *bytes,size_t count) {
    /* 64-byte table: two nibble steps per byte; retain bitwise reference for
     * target/host diagnostics. No target speedup is asserted without timing. */
    static const uint32_t table[16]={
        0x00000000u,0x1db71064u,0x3b6e20c8u,0x26d930acu,
        0x76dc4190u,0x6b6b51f4u,0x4db26158u,0x5005713cu,
        0xedb88320u,0xf00f9344u,0xd6d6a3e8u,0xcb61b38cu,
        0x9b64c2b0u,0x86d3d2d4u,0xa00ae278u,0xbdbdf21cu};
    const uint8_t *p=(const uint8_t *)bytes;uint32_t crc=~previous;
    for(size_t i=0;i<count;++i) {
        crc^=p[i];
        crc=(crc>>4)^table[crc&15u];
        crc=(crc>>4)^table[crc&15u];
    }
    return ~crc;
}
static void export_occupancy_record(sri_export_ring *r,uint32_t used) {
    unsigned bin=0;
    if(used) {bin=1;while(bin<31&&used>(1u<<(bin-1u)))++bin;}
    r->producer.occupancy_histogram[bin]++;
}
sri_lane sri_record_lane(uint8_t kind) {
    if(kind==SRI_RECORD_EVENT||kind==SRI_RECORD_EVENT_META) return SRI_LANE_EVENT;
    if(kind==SRI_RECORD_RAW||kind==SRI_RECORD_CHANNEL) return SRI_LANE_RAW;
    return SRI_LANE_SUMMARY;
}
bool sri_record_header_valid(const sri_record_header *h) {
    if(!h||h->kind<SRI_RECORD_RAW||h->kind>SRI_RECORD_GAP||!h->generation||
       !sri_source_flag_valid(h->flags)||h->payload_bytes>SRI_WIRE_MAX_PAYLOAD||
       !h->sample_rate_hz) return false;
    switch(h->kind) {
    case SRI_RECORD_RAW:
        if(h->encoding!=SRI_ENCODING_IQ8||h->stride!=1||!h->sample_count||
           (uint64_t)h->sample_count*2!=h->payload_bytes) return false;
        break;
    case SRI_RECORD_SPECTRUM:
        if(h->encoding!=SRI_ENCODING_DB_U8||!h->sample_count||
           h->sample_count!=h->payload_bytes) return false;
        break;
    case SRI_RECORD_CHANNEL:
        if(!h->stride||!h->sample_count) return false;
        if(h->encoding==SRI_ENCODING_CF32_LE) {
            if((uint64_t)h->sample_count*8!=h->payload_bytes) return false;
        } else if(h->encoding==SRI_ENCODING_CHANNEL_F32) {
            if(SRI_CHANNEL_PREFIX_BYTES+(uint64_t)h->sample_count*16!=h->payload_bytes) return false;
        } else if(h->encoding==SRI_ENCODING_CHANNEL_IQ16) {
            if(SRI_CHANNEL_PREFIX_BYTES+(uint64_t)h->sample_count*4!=h->payload_bytes) return false;
        } else if(h->encoding==SRI_ENCODING_CHANNEL_F32_VALID) {
            if(h->sample_count>64u || SRI_CHANNEL_VALID_PREFIX_BYTES+(uint64_t)h->sample_count*16!=h->payload_bytes) return false;
        } else return false;
        break;
    case SRI_RECORD_EVENT:
        if(h->encoding!=SRI_ENCODING_EVENT_IQ8||h->stride!=1||!h->sample_count||
           SRI_EVENT_PREFIX_BYTES+(uint64_t)h->sample_count*2!=h->payload_bytes) return false;
        break;
    default:
        if(h->encoding!=SRI_ENCODING_JSON_UTF8||!h->payload_bytes) return false;
        break;
    }
    if(h->kind==SRI_RECORD_RAW||h->kind==SRI_RECORD_CHANNEL||h->kind==SRI_RECORD_EVENT) {
        uint64_t span=(uint64_t)(h->sample_count-1u)*h->stride;
        if(h->first_index>UINT64_MAX-span) return false;
    }
    return true;
}
bool sri_record_payload_valid(const sri_record_header *h, const uint8_t *payload) {
    if(!sri_record_header_valid(h)||!payload) return false;
    if(h->kind==SRI_RECORD_EVENT) {
        uint32_t offset=sri_get_u32(payload+20),total=sri_get_u32(payload+16);
        if(!sri_get_u64(payload)||!total||(uint64_t)offset+h->sample_count>total) return false;
    }
    if(h->kind==SRI_RECORD_CHANNEL && h->encoding==SRI_ENCODING_CHANNEL_F32_VALID) {
        uint64_t valid=sri_get_u64(payload+20);uint32_t flags=sri_get_u32(payload+16);
        if((flags&~1u) || (h->sample_count<64u && (valid>>h->sample_count)) ||
           ((flags&1u)==0u)!=((valid&1u)!=0u)) return false;
    }
    return true;
}
bool sri_wire_header_encode(uint8_t out[SRI_WIRE_HEADER_BYTES],
                            const sri_record_header *h, const uint8_t *payload) {
    if(!out||!sri_record_payload_valid(h,payload)) return false;
    memcpy(out,"SRI2",4); out[4]=SRI_WIRE_VERSION; out[5]=h->kind;
    sri_put_u16(out+6,h->flags); sri_put_u16(out+8,SRI_WIRE_HEADER_BYTES);
    sri_put_u16(out+10,h->encoding); sri_put_u32(out+12,h->payload_bytes);
    sri_put_u32(out+16,h->sequence); sri_put_u32(out+20,h->generation);
    sri_put_u32(out+24,h->epoch); sri_put_u32(out+28,h->config_id);
    sri_put_u64(out+32,h->first_index); sri_put_u64(out+40,h->timestamp_us);
    sri_put_u32(out+48,h->sample_rate_hz); sri_put_u32(out+52,h->stride);
    sri_put_u32(out+56,h->sample_count);
    uint32_t crc=sri_crc32(0,out,60);
    crc=sri_crc32(crc,payload,h->payload_bytes); sri_put_u32(out+60,crc);
    return true;
}
bool sri_wire_header_decode(const uint8_t *bytes, size_t count, sri_record_header *h) {
    if(!bytes||!h||count<SRI_WIRE_HEADER_BYTES||memcmp(bytes,"SRI2",4)||
       bytes[4]!=SRI_WIRE_VERSION||sri_get_u16(bytes+8)!=SRI_WIRE_HEADER_BYTES) return false;
    *h=(sri_record_header){
        .kind=bytes[5],.flags=sri_get_u16(bytes+6),.encoding=sri_get_u16(bytes+10),
        .payload_bytes=sri_get_u32(bytes+12),.sequence=sri_get_u32(bytes+16),
        .generation=sri_get_u32(bytes+20),.epoch=sri_get_u32(bytes+24),
        .config_id=sri_get_u32(bytes+28),.first_index=sri_get_u64(bytes+32),
        .timestamp_us=sri_get_u64(bytes+40),.sample_rate_hz=sri_get_u32(bytes+48),
        .stride=sri_get_u32(bytes+52),.sample_count=sri_get_u32(bytes+56)};
    return sri_record_header_valid(h);
}
bool sri_wire_decode(const uint8_t *bytes, size_t count, sri_record_header *h,
                     const uint8_t **payload) {
    if(!payload||!sri_wire_header_decode(bytes,count,h)||
       count!=SRI_WIRE_HEADER_BYTES+(size_t)h->payload_bytes) return false;
    const uint8_t *p=bytes+SRI_WIRE_HEADER_BYTES;
    if(!sri_record_payload_valid(h,p)) return false;
    uint32_t crc=sri_crc32(sri_crc32(0,bytes,60),p,h->payload_bytes);
    if(crc!=sri_get_u32(bytes+60)) return false;
    *payload=p; return true;
}
size_t sri_wire_encode(uint8_t *out, size_t capacity, const sri_record_header *h,
                       const void *payload) {
    if(!h||capacity<SRI_WIRE_HEADER_BYTES+(size_t)h->payload_bytes||
       !sri_wire_header_encode(out,h,(const uint8_t *)payload)) return 0;
    memcpy(out+SRI_WIRE_HEADER_BYTES,payload,h->payload_bytes);
    return SRI_WIRE_HEADER_BYTES+(size_t)h->payload_bytes;
}
static bool ring_valid(uint8_t *bytes, uint32_t capacity) {
    return capacity==0 ? bytes==NULL :
        bytes&&capacity>=128&&capacity<=(1u<<30)&&!(capacity&(capacity-1u));
}
bool sri_export_init(sri_export *e, uint32_t generation,
                     uint8_t *eb, uint32_t ec, uint8_t *sb, uint32_t sc,
                     uint8_t *rb, uint32_t rc) {
    if(!e||!generation||!ring_valid(eb,ec)||!ring_valid(sb,sc)||!ring_valid(rb,rc)||
       (eb&&eb==sb)||(eb&&eb==rb)||(sb&&sb==rb)) return false;
    memset(e,0,sizeof(*e)); e->generation=generation; e->active_lane=-1;
    uint8_t *mem[SRI_LANE_COUNT]={eb,sb,rb};
    uint32_t cap[SRI_LANE_COUNT]={ec,sc,rc};
    for(unsigned i=0;i<SRI_LANE_COUNT;++i) {
        e->lanes[i].bytes=mem[i]; e->lanes[i].capacity=cap[i];
        sri_atomic_store(&e->lanes[i].head,0);
        sri_atomic_store(&e->lanes[i].tail,0);
    }
    return true;
}
static void ring_copy_in(sri_export_ring *r, uint32_t head,
                         const uint8_t *p, uint32_t n) {
    uint32_t off=head&(r->capacity-1u),first=r->capacity-off;
    if(first>n) first=n;
    memcpy(r->bytes+off,p,first);
    if(n>first) memcpy(r->bytes,p+first,n-first);
}
static void ring_copy_out(const sri_export_ring *r, uint32_t tail,
                          uint8_t *p, uint32_t n) {
    uint32_t off=tail&(r->capacity-1u),first=r->capacity-off;
    if(first>n) first=n;
    memcpy(p,r->bytes+off,first);
    if(n>first) memcpy(p+first,r->bytes,n-first);
}
sri_export_result sri_export_emit(sri_export *e, const sri_record_header *h,
                                   const void *payload) {
    if(!e||!sri_record_payload_valid(h,(const uint8_t *)payload)) {
        if(e) e->invalid_records++;
        return SRI_EXPORT_INVALID;
    }
    if(h->generation!=e->generation) {e->invalid_records++;return SRI_EXPORT_STALE;}
    sri_export_ring *r=&e->lanes[sri_record_lane(h->kind)];
    uint32_t n=SRI_WIRE_HEADER_BYTES+h->payload_bytes;
    sri_record_header assigned=*h;
    assigned.sequence=r->producer.next_sequence++;
    r->producer.offered_records++; r->producer.offered_bytes+=n;
    uint32_t head=sri_atomic_load(&r->head),tail=sri_atomic_load(&r->tail);
    if(n>r->capacity||head-tail>r->capacity-n) {
        r->producer.refused_records++; r->producer.refused_bytes+=n;
        export_occupancy_record(r,head-tail);
        return SRI_EXPORT_FULL;
    }
    uint8_t header[SRI_WIRE_HEADER_BYTES];
    if(!sri_wire_header_encode(header,&assigned,(const uint8_t *)payload)) {
        e->invalid_records++;return SRI_EXPORT_INVALID;
    }
    ring_copy_in(r,head,header,SRI_WIRE_HEADER_BYTES);
    ring_copy_in(r,head+SRI_WIRE_HEADER_BYTES,(const uint8_t *)payload,h->payload_bytes);
    uint32_t used=(head+n)-sri_atomic_load(&r->tail);
    if(used>r->producer.high_water_bytes) r->producer.high_water_bytes=used;
    export_occupancy_record(r,used);
    r->producer.enqueued_records++; r->producer.enqueued_bytes+=n;
    sri_atomic_store(&r->head,head+n);
    return SRI_EXPORT_OK;
}
uint32_t sri_export_occupancy(const sri_export *e, sri_lane lane) {
    if(!e||(unsigned)lane>=SRI_LANE_COUNT) return 0;
    const sri_export_ring *r=&e->lanes[lane];
    uint32_t tail=sri_atomic_load(&r->tail),head=sri_atomic_load(&r->head),used=head-tail;
    return used<=r->capacity?used:r->capacity;
}
bool sri_export_empty(const sri_export *e) {
    if(!e) return true;
    for(unsigned i=0;i<SRI_LANE_COUNT;++i)
        if(sri_export_occupancy(e,(sri_lane)i)) return false;
    return true;
}
size_t sri_export_pump(sri_export *e, size_t budget_bytes,
                       sri_transport_write write, void *context) {
    if(!e||!write||e->faulted) return 0;
    size_t total=0;
    while(total<budget_bytes) {
        if(e->active_lane<0) {
            for(unsigned i=0;i<SRI_LANE_COUNT;++i)
                if(sri_export_occupancy(e,(sri_lane)i)) {e->active_lane=(int)i;break;}
            if(e->active_lane<0) break;
            sri_export_ring *r=&e->lanes[e->active_lane];
            uint32_t tail=sri_atomic_load(&r->tail),head=sri_atomic_load(&r->head);
            uint8_t header[SRI_WIRE_HEADER_BYTES]; sri_record_header decoded;
            if(head-tail<SRI_WIRE_HEADER_BYTES) {e->faulted=true;break;}
            ring_copy_out(r,tail,header,SRI_WIRE_HEADER_BYTES);
            if(!sri_wire_header_decode(header,sizeof(header),&decoded)||
               head-tail<SRI_WIRE_HEADER_BYTES+decoded.payload_bytes) {e->faulted=true;break;}
            e->active_remaining=SRI_WIRE_HEADER_BYTES+decoded.payload_bytes;
        }
        sri_export_ring *r=&e->lanes[e->active_lane];
        uint32_t tail=sri_atomic_load(&r->tail),off=tail&(r->capacity-1u);
        size_t n=r->capacity-off;
        if(n>e->active_remaining) n=e->active_remaining;
        if(n>budget_bytes-total) n=budget_bytes-total;
        size_t accepted=write(context,r->bytes+off,n);
        if(accepted>n) {r->consumer.invalid_writes++;e->faulted=true;break;}
        if(!accepted) {r->consumer.zero_writes++;break;}
        r->consumer.accepted_bytes+=accepted; total+=accepted;
        e->active_remaining-=(uint32_t)accepted;
        sri_atomic_store(&r->tail,tail+(uint32_t)accepted);
        if(!e->active_remaining) {r->consumer.accepted_records++;e->active_lane=-1;}
    }
    return total;
}
bool sri_export_accounting_valid(const sri_export *e) {
    if(!e||e->faulted) return false;
    for(unsigned i=0;i<SRI_LANE_COUNT;++i) {
        const sri_export_ring *r=&e->lanes[i];
        uint32_t used=sri_atomic_load(&r->head)-sri_atomic_load(&r->tail);
        uint64_t occupancy_count=0;
        for(unsigned j=0;j<32;++j) occupancy_count+=r->producer.occupancy_histogram[j];
        if(occupancy_count!=r->producer.offered_records||used>r->capacity||
           r->producer.offered_records!=r->producer.enqueued_records+r->producer.refused_records||
           r->producer.offered_bytes!=r->producer.enqueued_bytes+r->producer.refused_bytes||
           r->producer.enqueued_bytes!=r->consumer.accepted_bytes+used) return false;
    }
    return true;
}
