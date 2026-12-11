/* Full-record double convolution oracle, independent of streaming FIR state. */
#include "sri_multistage.h"
#include <math.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdalign.h>
#define PI 3.14159265358979323846264338327950288
#define CHECK(c) do { if (!(c)) { fprintf(stderr,"FAIL %s:%d: %s\n",__FILE__,__LINE__,#c); exit(1); } } while (0)
#define COUNT 8192u
typedef struct { double i,q; uint64_t index; } reference_sample;
static reference_sample reference[2][COUNT];
static sri_iq8 input[COUNT];
static alignas(16) unsigned char memory[2][8192];
static double max_float_error,max_fixed_error;
static unsigned total_samples,partitions;
static unsigned periodic_demod_cases;
static double periodic_max_rms,periodic_max_mean,periodic_max_envelope_error;
static sri_multistage_config configs[3] = {
    {125000,5123.75f,2,{4,4,0},{33,65,0},{0,0,0},SRI_CHANNEL_F32,true},
    {125000,5123.75f,2,{4,8,0},{33,129,0},{0,0,0},SRI_CHANNEL_F32,true},
    {125000,5123.75f,3,{4,4,4},{33,33,65},{0,0,0},SRI_CHANNEL_F32,true}
};
static sri_sample_meta metadata(uint64_t start,unsigned count) {
    sri_sample_meta m; memset(&m,0,sizeof(m));
    m.first_index=start; m.count=(uint16_t)count; m.sample_rate_hz=125000;
    m.generation=19; m.epoch=11; m.config_id=33; m.flags=SRI_FLAG_SYNTHETIC;
    return m;
}
static void coefficients(unsigned n,unsigned factor,float cutoff,double *h) {
    double sum=0, fc=cutoff?cutoff:(double)(0.4f/(float)factor);
    for(unsigned k=0;k<n;++k) {
        int m=(int)k-(int)(n/2);
        h[k]=(m?sin(2*PI*fc*m)/(PI*m):2*fc)*(0.54-0.46*cos(2*PI*k/(n-1)));
        sum+=h[k];
    }
    for(unsigned k=0;k<n;++k)h[k]/=sum;
}
static unsigned make_reference(const sri_multistage_config *c,uint64_t origin,unsigned *bank) {
    uint32_t phase_step=(uint32_t)llround(-(double)c->center_hz*4294967296.0/c->sample_rate_hz);
    for(unsigned j=0;j<COUNT;++j) {
        uint32_t phase=(uint32_t)(origin+j)*phase_step;
        double a=2*PI*phase/4294967296.0;
        double i=input[j].i/128.0,q=input[j].q/128.0;
        reference[0][j]=(reference_sample){i*cos(a)-q*sin(a),q*cos(a)+i*sin(a),origin+j};
    }
    unsigned source=0,count=COUNT;
    for(unsigned stage=0;stage<c->stages;++stage) {
        double h[SRI_FIR_MAX_TAPS]; coefficients(c->taps[stage],c->decimation[stage],c->cutoff[stage],h);
        unsigned outputs=0;
        for(unsigned j=c->taps[stage]-1;j<count;++j) {
            if(j%c->decimation[stage])continue;
            double re=0,im=0;
            for(unsigned k=0;k<c->taps[stage];++k) {
                re+=h[k]*reference[source][j-k].i;
                im+=h[k]*reference[source][j-k].q;
            }
            reference[1-source][outputs++]=(reference_sample){re,im,reference[source][j].index};
        }
        count=outputs; source=1-source;
    }
    *bank=source; return count;
}
typedef struct {const sri_multistage_config *config;unsigned count,bank,offset;bool fixed;uint32_t delay,stride;} oracle;
static bool compare(void *opaque,const sri_channel_result *sample) {
    oracle *o=opaque; CHECK(o->offset<o->count);
    reference_sample *r=&reference[o->bank][o->offset++];
    CHECK(sample->input_index==r->index);
    CHECK(sample->center_index+o->delay==r->index && sample->group_delay==o->delay);
    CHECK(sample->stride==o->stride && sample->epoch==11 && sample->generation==19);
    double error=fmax(fabs(sample->i-r->i),fabs(sample->q-r->q));
    if(o->fixed){if(error>max_fixed_error)max_fixed_error=error;CHECK(error<0.0012);}
    else{if(error>max_float_error)max_float_error=error;CHECK(error<0.00005);}
    if(o->offset==1)CHECK(!sample->fm_valid);
    if(o->config->demodulate)CHECK(fabs(sample->envelope-hypot(sample->i,sample->q))<2e-7);
    ++total_samples; return true;
}
static void oracle_campaign(void) {
    for(unsigned fixed=0;fixed<4;++fixed)for(unsigned which=0;which<3;++which)for(unsigned fixture=0;fixture<3;++fixture) {
        sri_multistage_config c=configs[which]; c.backend=(sri_channel_backend)fixed;
        uint32_t rng=8927+fixture;
        for(unsigned j=0;j<COUNT;++j) {
            if(fixture==0) {
                double a=2*PI*5300.0*j/c.sample_rate_hz;
                input[j]=(sri_iq8){(int8_t)lround(83*cos(a)),(int8_t)lround(83*sin(a))};
            } else if(fixture==1) {
                rng=1664525u*rng+1013904223u; input[j].i=(int8_t)(rng>>24);
                rng=1664525u*rng+1013904223u; input[j].q=(int8_t)(rng>>24);
            } else input[j]=(sri_iq8){j&1?INT8_MIN:INT8_MAX,j&2?INT8_MAX:INT8_MIN};
        }
        uint64_t origin=UINT64_MAX-COUNT-123;
        oracle o; memset(&o,0,sizeof(o)); o.config=&c;o.fixed=(fixed&1u)!=0;
        o.count=make_reference(&c,origin,&o.bank);
        o.stride=1;
        for(unsigned k=0;k<c.stages;++k){o.delay+=o.stride*(c.taps[k]/2u);o.stride*=c.decimation[k];}
        sri_multistage s; size_t bytes=sri_multistage_workspace_size(&c);
        CHECK(bytes<sizeof(memory[0]));
        CHECK(sri_multistage_init(&s,&c,memory[0],bytes));
        unsigned offset=0;const unsigned parts[]={1,37,509,4,73,256,127};unsigned p=0;
        while(offset<COUNT) {
            unsigned n=parts[p++%7];if(n>COUNT-offset)n=COUNT-offset;
            sri_sample_meta m=metadata(origin+offset,n);
            CHECK(sri_multistage_feed(&s,&m,input+offset,compare,&o)==SRI_DSP_OK);offset+=n;
        }
        CHECK(o.count==o.offset && s.outputs==o.count && s.accepted==s.outputs);
        CHECK(s.group_delay==o.delay && s.total_decimation==o.stride);
    }
}
typedef struct {unsigned count;sri_channel_result samples[1024];} capture;
static bool record(void *context,const sri_channel_result *r) {
    capture *c=context;CHECK(c->count<1024);c->samples[c->count++]=*r;return true;
}
static bool refuse(void *context,const sri_channel_result *r){(void)context;(void)r;return false;}
static void lifecycle(void) {
    for(unsigned fixed=0;fixed<4;++fixed)for(unsigned config=0;config<3;++config) {
        sri_multistage_config c=configs[config];c.backend=(sri_channel_backend)fixed;
        sri_multistage a,b;capture *ac=calloc(1,sizeof(*ac)),*bc=calloc(1,sizeof(*bc));CHECK(ac&&bc);
        CHECK(sri_multistage_init(&a,&c,memory[0],sizeof(memory[0])));
        CHECK(sri_multistage_init(&b,&c,memory[1],sizeof(memory[1])));
        sri_sample_meta m=metadata(0,COUNT);CHECK(sri_multistage_feed(&a,&m,input,record,ac)==SRI_DSP_OK);
        for(unsigned offset=0;offset<COUNT;) {
            unsigned n=offset%257+1;if(n>COUNT-offset)n=COUNT-offset;
            m=metadata(offset,n);CHECK(sri_multistage_feed(&b,&m,input+offset,record,bc)==SRI_DSP_OK);offset+=n;
        }
        CHECK(ac->count==bc->count && memcmp(ac->samples,bc->samples,ac->count*sizeof(ac->samples[0]))==0);
        m=metadata(COUNT+1,16);CHECK(sri_multistage_feed(&a,&m,input,NULL,NULL)==SRI_DSP_DISCONTINUITY);
        m.first_index=COUNT;m.generation++;CHECK(sri_multistage_feed(&a,&m,input,NULL,NULL)==SRI_DSP_DISCONTINUITY);
        sri_multistage_reset(&a);m=metadata(40000,COUNT);m.flags|=SRI_FLAG_END_EPOCH;
        CHECK(sri_multistage_feed(&a,&m,input,refuse,NULL)==SRI_DSP_OK && a.rejected>0);
        m=metadata(40000+COUNT,1);CHECK(sri_multistage_feed(&a,&m,input,NULL,NULL)==SRI_DSP_DISCONTINUITY);
        sri_multistage_reset(&a);m=metadata(UINT64_MAX,1);
        CHECK(sri_multistage_feed(&a,&m,input,NULL,NULL)==SRI_DSP_INDEX_OVERFLOW);
        CHECK(!sri_multistage_init(&a,&c,memory[0]+1,sizeof(memory[0])-1));
        CHECK(!sri_multistage_init(&a,&c,memory[0],sri_multistage_workspace_size(&c)-1));
        ++partitions;free(ac);free(bc);
    }
}
static double magnitude(const double *h,unsigned n,double frequency) {
    double r=0,i=0;for(unsigned k=0;k<n;++k){r+=h[k]*cos(2*PI*k*frequency);i+=h[k]*sin(2*PI*k*frequency);}return hypot(r,i);
}
static double cascade(const sri_multistage_config *c,double h[3][SRI_FIR_MAX_TAPS],double f) {
    double value=1;unsigned factor=1;
    for(unsigned k=0;k<c->stages;++k){value*=magnitude(h[k],c->taps[k],factor*f);factor*=c->decimation[k];}return value;
}
static void responses(void) {
    printf("\"responses\":[");
    for(unsigned v=0;v<3;++v) {
        sri_multistage_config *c=&configs[v];double h[3][SRI_FIR_MAX_TAPS];unsigned factor=1,delay=0;
        double macs=0;
        for(unsigned k=0;k<c->stages;++k){coefficients(c->taps[k],c->decimation[k],c->cutoff[k],h[k]);delay+=factor*(c->taps[k]/2);factor*=c->decimation[k];macs+=(double)c->taps[k]/factor;}
        double worst=0;
        for(unsigned j=0;j<=16384;++j){double f=0.5/factor+(0.5-0.5/factor)*j/16384;double m=cascade(c,h,f);if(m>worst)worst=m;}
        double stopdb=20*log10(worst),passdb=20*log10(cascade(c,h,0.2/factor));
        CHECK(stopdb<-40 && fabs(passdb)<0.1);
        printf("%s{\"factor\":%u,\"group_delay_input_samples\":%u,\"workspace_f32_bytes\":%zu,\"complex_fir_macs_per_input\":%.9g,\"pass_0p2_over_D_db\":%.9g,\"worst_stop_db\":%.9g}",v?",":"",factor,delay,sri_multistage_workspace_size(c),macs,passdb,stopdb);
    }
    printf("]");
}
typedef struct {unsigned outputs,valid;double error_sum,error_squares,envelope_sum;} demod_oracle;
static bool periodic_demod_sink(void *context,const sri_channel_result *r) {
    demod_oracle *o=context;
    CHECK(isfinite(r->i)&&isfinite(r->q)&&isfinite(r->envelope)&&isfinite(r->fm_hz));
    ++o->outputs;o->envelope_sum+=r->envelope;
    if(r->fm_valid) {
        double error=r->fm_hz-244.140625;
        o->error_sum+=error;o->error_squares+=error*error;++o->valid;
    }
    return true;
}
static void periodic_demod(void) {
    for(unsigned k=0;k<512;++k) {
        double angle=2*PI*41*k/512;
        input[k]=(sri_iq8){(int8_t)lround(89*cos(angle)),(int8_t)lround(89*sin(angle))};
    }
    for(unsigned k=512;k<COUNT;++k)input[k]=input[k%512];
    for(unsigned profile=0;profile<2;++profile)for(unsigned backend=0;backend<4;++backend) {
        sri_multistage_config c=configs[profile];c.center_hz=9765.625f;c.backend=(sri_channel_backend)backend;
        sri_multistage s;CHECK(sri_multistage_init(&s,&c,memory[0],sizeof(memory[0])));
        demod_oracle o={0,0,0,0,0};
        for(unsigned first=0;first<COUNT;first+=512) {
            sri_sample_meta m=metadata(first,512);
            CHECK(sri_multistage_feed(&s,&m,input+first,periodic_demod_sink,&o)==SRI_DSP_OK);
        }
        CHECK(o.valid>100);
        double mean=fabs(o.error_sum/o.valid),rms=sqrt(o.error_squares/o.valid);
        double envelope=fabs(o.envelope_sum/o.outputs-89.0/128.0);
        CHECK(mean<1 && rms<5 && envelope<0.01);
        if(mean>periodic_max_mean)periodic_max_mean=mean;
        if(rms>periodic_max_rms)periodic_max_rms=rms;
        if(envelope>periodic_max_envelope_error)periodic_max_envelope_error=envelope;
        ++periodic_demod_cases;
    }
}
int main(void) {
    oracle_campaign();lifecycle();periodic_demod();
    printf("{\"status\":\"PASS\",\"evidence_kind\":\"native-production-C-independent-multistage-oracles\",\"target_execution\":false,\"reference_samples\":%u,\"max_f32_error\":%.12g,\"max_q15_error\":%.12g,\"partition_comparisons\":%u,\"periodic_demod_cases\":%u,\"periodic_max_mean_frequency_error_hz\":%.12g,\"periodic_max_rms_frequency_error_hz\":%.12g,\"periodic_max_mean_envelope_error\":%.12g,",total_samples,max_float_error,max_fixed_error,partitions,periodic_demod_cases,periodic_max_mean,periodic_max_rms,periodic_max_envelope_error);
    responses();puts("}");return 0;
}
