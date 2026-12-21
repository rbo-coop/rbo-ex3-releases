#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
static pthread_mutex_t imageLock=PTHREAD_MUTEX_INITIALIZER;

static pthread_cond_t frameArrived=PTHREAD_COND_INITIALIZER;
static unsigned generation;
static uint64_t lastPushNS;
static int lastPushScale;
enum { BasePixels=640*480 };
static uint32_t surfacesLAN[2][BasePixels*4];
static unsigned scalesLAN[2]={1,1};
static void pushImage(const uint32_t *src,int scale){
 if(scale!=1 && scale!=2)return;
 // Throttle host 120 FPS capture to 60 FPS for online WebRTC/VP8 streaming,
 // while always forwarding resolution switches immediately.
 uint64_t now=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
 if(scale==lastPushScale && lastPushNS && now-lastPushNS<14000000ULL)return;
 if(pthread_mutex_trylock(&imageLock))return;
 lastPushNS=now;
 lastPushScale=scale;
 unsigned i=(generation+1)&1;
 scalesLAN[i]=scale;
 memcpy(surfacesLAN[i],src,BasePixels*scale*scale*sizeof(*src));
 generation++;
 pthread_cond_signal(&frameArrived);
 pthread_mutex_unlock(&imageLock);
}
// Read dimensions and pixels together so a menu/battle switch never
// copies a double-resolution frame into the smaller destination.
static void copyLAN(unsigned i,void *sd,void *hd){
 const uint32_t *src=surfacesLAN[i];
 if(scalesLAN[i]==1)memcpy(sd,src,BasePixels*4);
 else if(hd)memcpy(hd,src,BasePixels*16);
 else {
  // Compatibility with 640x480 clients. Average each 2x2 block.
  for(int y=0;y<480;y++)for(int x=0;x<640;x++){
   const uint32_t *q=src+2560*y+x*2;
   uint32_t value=0;
   for(unsigned shift=0;shift<32;shift+=8){
    unsigned sum=2;
    for(int j=0;j<4;j++)sum+=(q[(j/2)*1280+(j%2)]>>shift)&255;
    value|=(sum>>2)<<shift;
   }
   ((uint32_t *)sd)[640*y+x]=value;
  }
 }
}
unsigned freshFrame(void *sd,void *hd,unsigned previous,unsigned *scale){
 pthread_mutex_lock(&imageLock);
 if(previous==generation){
    struct timespec timeout={0,80000000};
    pthread_cond_timedwait_relative_np(&frameArrived,&imageLock,&timeout);
 }
 unsigned current=(previous && generation-previous==2)?previous+1:generation;
 *scale=scalesLAN[current&1];
 copyLAN(current&1,sd,hd);
 pthread_mutex_unlock(&imageLock);
 return current;
}
unsigned freshImage(void *out,unsigned previous){
 unsigned scale;
 return freshFrame(out,NULL,previous,&scale);
}
unsigned nextImage(void *out){
 pthread_mutex_lock(&imageLock);
 unsigned current=generation;
 copyLAN(current&1,out,NULL);
 pthread_mutex_unlock(&imageLock);
 return current;
}
static int16_t audioLAN[4096];
static atomic_uint wr,rd;
static void pushPCM(int16_t *src,unsigned n){
 unsigned w=atomic_load(&wr);
 if(w-atomic_load(&rd)+n>4096)return;
 for(unsigned i=0;i<n;i++)audioLAN[(w+i)&4095]=src[i];
 atomic_store(&wr,w+n);
}
int readPCM(int16_t *out){
 unsigned r=atomic_load(&rd),available=atomic_load(&wr)-r;
 if(available>2205)r+=available-882;
 if(available<441)return 0;
 for(unsigned i=0;i<441;i++)out[i]=audioLAN[(r+i)&4095];
 atomic_store(&rd,r+441);
 return 441;
}
