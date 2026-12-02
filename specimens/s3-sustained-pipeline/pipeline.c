#include "pipeline.h"
#include <math.h>
#include <string.h>
#define PI 3.14159265358979323846
_Static_assert(sizeof(lab_iq)==2, "IQ8 must contain two bytes");
bool lab_queue_init(lab_queue *q, lab_block *const *slots, unsigned capacity) {
    if (!q) return false;
    memset(q,0,sizeof(*q));
    if (!slots || !capacity || capacity>LAB_SLOTS) return false;
    for (unsigned i=0;i<capacity;i++) {
        if (!slots[i]) return false;
        for (unsigned j=0;j<i;j++) if (slots[i]==slots[j]) return false;
    }
    for (unsigned i=0;i<capacity;i++) q->slots[i]=slots[i];
    q->capacity=capacity; return true;
}
bool lab_offer(lab_queue *q, const lab_block *b) {
    if (!q || !q->capacity || !b) return false;
    q->offered++;
    if (q->used==q->capacity) { q->dropped++; return false; }
    memcpy(q->slots[q->head],b,sizeof(*b));
    q->copied_bytes+=sizeof(*b);
    q->head=(q->head+1)%q->capacity; q->used++;
    if (q->used>q->high) q->high=q->used;
    return true;
}
const lab_block *lab_peek(lab_queue *q) {
    if (!q || !q->used || q->borrowed) return NULL;
    q->borrowed=true; return q->slots[q->tail];
}
bool lab_release(lab_queue *q) {
    if (!q || !q->borrowed) return false;
    q->borrowed=false; q->tail=(q->tail+1)%q->capacity;
    q->used--; q->released++; return true;
}
bool lab_valid_fft(unsigned n) { return n==128 || n==256 || n==512; }
float lab_window_select(const lab_iq *x, unsigned n, float *work, lab_window_kind kind) {
    if (!lab_valid_fft(n) || !x || !work || (kind!=LAB_HANN && kind!=LAB_RECT)) return 0;
    float sum=0;
    for (unsigned i=0;i<n;i++) {
        float w=kind==LAB_RECT?1.0f:0.5f-0.5f*cosf((float)(2*PI*i/n));
        sum+=w; work[2*i]=w*x[i].i/128.0f; work[2*i+1]=w*x[i].q/128.0f;
    }
    return sum*sum;
}
float lab_window(const lab_iq *x, unsigned n, float *work) {
    return lab_window_select(x,n,work,LAB_HANN);
}
void lab_power(const float *work,unsigned n,float norm,float *power) {
    for (unsigned i=0;i<n;i++) power[i]=(work[2*i]*work[2*i]+work[2*i+1]*work[2*i+1])/norm;
}
bool lab_fft_select(const lab_iq *x,unsigned n,float *a,float *power,lab_window_kind kind) {
    if (!power) return false;
    float norm=lab_window_select(x,n,a,kind); if (!norm) return false;
    for (unsigned i=1,j=0;i<n;i++) {
        unsigned bit=n>>1; while (j&bit) { j^=bit; bit>>=1; }
        j^=bit;
        if (i<j) for (unsigned k=0;k<2;k++) { float z=a[2*i+k]; a[2*i+k]=a[2*j+k]; a[2*j+k]=z; }
    }
    for (unsigned len=2;len<=n;len*=2) {
        for (unsigned j=0;j<len/2;j++) {
            float wr=cosf((float)(-2*PI*j/len)), wi=sinf((float)(-2*PI*j/len));
            for (unsigned i=j;i<n;i+=len) {
                unsigned k=i+len/2; float re=wr*a[2*k]-wi*a[2*k+1], im=wr*a[2*k+1]+wi*a[2*k];
                float u=a[2*i], v=a[2*i+1]; a[2*i]=u+re; a[2*i+1]=v+im; a[2*k]=u-re; a[2*k+1]=v-im;
            }
        }
    }
    lab_power(a,n,norm,power); return true;
}
bool lab_fft(const lab_iq *x,unsigned n,float *a,float *power) {
    return lab_fft_select(x,n,a,power,LAB_HANN);
}
bool lab_decim_init(lab_decimator *d,unsigned factor) {
    if (!d) return false;
    memset(d,0,sizeof(*d));
    if (factor!=2 && factor!=4) return false;
    d->factor=factor; float sum=0; double fc=0.40/factor;
    for (unsigned k=0;k<LAB_TAPS;k++) {
        int m=(int)k-(int)(LAB_TAPS/2);
        double sinc=m?sin(2*PI*fc*m)/(PI*m):2*fc;
        d->h[k]=(float)(sinc*(0.54-0.46*cos(2*PI*k/(LAB_TAPS-1))));
        sum+=d->h[k];
    }
    for(unsigned k=0;k<LAB_TAPS;k++) { d->h[k]/=sum; d->hq[k]=(int32_t)lroundf(32768*d->h[k]); }
    return true;
}
void lab_decim_reset(lab_decimator *d) {
    d->pos=d->filled=0; d->seen=0; memset(d->history,0,sizeof(d->history));
}
static int8_t clip(long v) { return (int8_t)(v>127?127:v< -128?-128:v); }
static long round_q15(int64_t v) { return (long)(v>=0?(v+16384)/32768:-((-v+16384)/32768)); }
bool lab_decim_feed(lab_decimator *d,lab_iq x,lab_iq *fp,lab_iq *fixed) {
    if (!d || !d->factor || !fp || !fixed) return false;
    d->history[d->pos]=x; d->pos=(d->pos+1)%LAB_TAPS;
    if (d->filled<LAB_TAPS) d->filled++;
    uint64_t idx=d->seen++;
    if (d->filled<LAB_TAPS || idx%d->factor) return false;
    float i=0,q=0; int64_t fi=0,fq=0;
    for (unsigned k=0;k<LAB_TAPS;k++) {
        lab_iq s=d->history[(d->pos+k)%LAB_TAPS];
        i+=d->h[k]*s.i; q+=d->h[k]*s.q; fi+=(int64_t)d->hq[k]*s.i; fq+=(int64_t)d->hq[k]*s.q;
    }
    *fp=(lab_iq){clip(lroundf(i)),clip(lroundf(q))};
    *fixed=(lab_iq){clip(round_q15(fi)),clip(round_q15(fq))};
    return true;
}
bool lab_trigger_init(lab_trigger *t,uint32_t low,uint32_t high) {
    if (!t) return false;
    memset(t,0,sizeof(*t));
    if (low>=high || high>32768) return false;
    t->low=low;t->high=high;return true;
}
void lab_trigger_feed(lab_trigger *t,uint64_t index,lab_iq x) {
    if (!t || !t->high || t->complete) return;
    if (t->started && index!=t->next) { uint32_t low=t->low,high=t->high; lab_trigger_init(t,low,high); }
    t->started=true;t->next=index+1;
    if (t->active) {
        t->event[t->retained++]=x;
        if(t->retained==LAB_PRE+1+LAB_POST) {t->complete=true;t->active=false;}
        return;
    }
    uint32_t e=(uint32_t)((int)x.i*x.i+(int)x.q*x.q);
    if(e<=t->low)t->armed=true;
    if(t->armed && e>=t->high && t->count==LAB_PRE && index>=LAB_PRE) {
        for(unsigned k=0;k<LAB_PRE;k++)t->event[k]=t->pre[(t->pos+k)%LAB_PRE];
        t->first=index-LAB_PRE;t->trigger=index;t->event[LAB_PRE]=x;t->retained=LAB_PRE+1;t->active=true;
        return;
    }
    t->pre[t->pos]=x;t->pos=(t->pos+1)%LAB_PRE;if(t->count<LAB_PRE)t->count++;
}
