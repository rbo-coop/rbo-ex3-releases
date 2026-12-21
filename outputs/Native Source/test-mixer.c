#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <stdint.h>
#include <time.h>
#include <math.h>

static void put32(uint8_t *p, uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
static void put16(uint8_t *p, uint16_t v){p[0]=v;p[1]=v>>8;}
static uint8_t *makeWav(int frames, int channels, int tone, int *length){
    int bytes=frames*channels*2, n=44+bytes;
    uint8_t *d=malloc((size_t)n);
    memcpy(d,"RIFF",4); put32(d+4,36+bytes); memcpy(d+8,"WAVEfmt ",8);
    put32(d+16,16); put16(d+20,1); put16(d+22,channels); put32(d+24,22050);
    put32(d+28,22050*channels*2); put16(d+32,channels*2); put16(d+34,16);
    memcpy(d+36,"data",4); put32(d+40,bytes);
    for(int i=0;i<frames;i++){
        int16_t s=(int16_t)(sin(i*tone*2*3.14159265/22050)*12000);
        for(int c=0;c<channels;c++){put16(d+44+(i*channels+c)*2,(uint16_t)s);}
    }
    *length=n; return d;
}
static int fail(const char *msg){fprintf(stderr,"FAIL: %s\n",msg);return 1;}

int main(void){
    setenv("EX3_TEST_MUTE","1",1);
    void *lib=dlopen("work/ex3window.dylib",RTLD_NOW);
    if(!lib)lib=dlopen("../../work/ex3window.dylib",RTLD_NOW);
    if(!lib){fprintf(stderr,"dlopen %s\n",dlerror());return 1;}
    int (*playCue)(int,const void*,int,int)=dlsym(lib,"playCue");
    void (*followCue)(int,const void*,int)=dlsym(lib,"followCue");
    void (*stopCue)(int)=dlsym(lib,"stopCue");
    int (*cuePlaying)(int)=dlsym(lib,"cuePlaying");
    void (*pumpCues)(void)=dlsym(lib,"pumpCues");
    void (*cueFadeBind)(int,int,int)=dlsym(lib,"cueFadeBind");
    void (*cueFadeSet)(int,int,int,int,int)=dlsym(lib,"cueFadeSet");
    void (*cueFadeArm)(int,int)=dlsym(lib,"cueFadeArm");
    int (*cueFadeCurrent)(int)=dlsym(lib,"cueFadeCurrent");
    int (*playingFrames)(int)=dlsym(lib,"playingFrames");
    int (*musicEnvelope)(int)=dlsym(lib,"musicEnvelope");
    int (*cueCached)(const void*,int)=dlsym(lib,"cueCached");
    int (*lastDecodeMicros)(void)=dlsym(lib,"lastDecodeMicros");
    int (*decodeCount)(void)=dlsym(lib,"decodeCount");
    if(!playCue||!followCue||!pumpCues||!cueFadeSet||!musicEnvelope||!cueCached)return fail("missing symbols");

    int introLen,loopLen,nextLen;
    uint8_t *intro=makeWav(4410,1,440,&introLen);
    uint8_t *loop=makeWav(8820,1,660,&loopLen);
    uint8_t *next=makeWav(6000,1,880,&nextLen);
    // New PCM for each slot: a fallback to NSSound must fail this check.
    const int slots[]={1024,1025,1302,6302,9999};
    for(int i=0;i<5;i++){
        int bytes=0;
        uint8_t *effect=makeWav(16000,1,370+i*17,&bytes);
        if(playCue(slots[i],effect,bytes,0)!=1 || !cueCached(effect,bytes))
            return fail("sparse effect channel bypassed PCM cache");
        stopCue(slots[i]);free(effect);
    }
    puts("PASS: high effect channels use the PCM mixer");
    followCue(-1,NULL,0);
    if(playCue(-1,intro,introLen,0)!=1)return fail("intro");
    followCue(-1,loop,loopLen);
    int handed=0;
    for(int n=0;n<150;n++){
        usleep(20000); pumpCues();
        if(playingFrames(-1)==8820){handed=1;break;}
    }
    printf("intro then loop: %s (frames %d)\n",handed?"yes":"no",playingFrames(-1));
    if(!handed)return fail("loop did not start");

    if(playCue(-1,next,nextLen,1)!=1)return fail("track change");
    int inAt[5],outAt[5];
    const int waits[]={50,200,250,250,300};
    for(int i=0;i<5;i++){
        usleep(waits[i]*1000);
        inAt[i]=musicEnvelope(0); outAt[i]=musicEnvelope(1);
        printf("crossfade +%d ms in %d out %d\n",(i==0?50:i==1?250:i==2?500:i==3?750:1050),inAt[i],outAt[i]);
    }
    if(!(inAt[0]<inAt[2] && inAt[2]<inAt[4] && outAt[0]>outAt[2] && outAt[2]>outAt[4] && inAt[2]>100 && outAt[2]>100))
        return fail("crossfade did not ramp both voices");

    cueFadeBind(0x14,3,0);
    cueFadeSet(0x14,0,-5000,-50,1);
    cueFadeArm(0x14,1);
    int cbAt[4];
    for(int i=0;i<4;i++){
        usleep(250000);
        cbAt[i]=cueFadeCurrent(0x14);
        printf("ramp +%d ms %d cb playing %d\n",(i+1)*250,cbAt[i],cuePlaying(-1));
    }
    if(!(cbAt[0]<0 && cbAt[1]<cbAt[0]-400 && cbAt[2]<cbAt[1]-400 && cbAt[3]<cbAt[2]-400))
        return fail("centibel ramp did not step");
    int done=0;
    for(int n=0;n<20 && !done;n++){
        usleep(100000);
        if(cueFadeCurrent(0x14)<=-5000 && !cuePlaying(-1))done=1;
    }
    printf("ramp finished at %d cb playing %d\n",cueFadeCurrent(0x14),cuePlaying(-1));
    if(!done)return fail("ramp did not stop the voice at -5000");

    int bigFrames=2900000, bigLen=0;
    uint8_t *big=makeWav(bigFrames,2,220,&bigLen);
    uint8_t *big2=malloc((size_t)bigLen);
    memcpy(big2,big,(size_t)bigLen);
    double t0=0,t1=0;
    struct timespec a,b;
    clock_gettime(CLOCK_MONOTONIC,&a);
    if(playCue(-1,big,bigLen,1)!=1)return fail("large play");
    clock_gettime(CLOCK_MONOTONIC,&b);
    double mainMs=(b.tv_sec-a.tv_sec)*1000.0+(b.tv_nsec-a.tv_nsec)/1e6;
    clock_gettime(CLOCK_MONOTONIC,&a);
    int spins=0;
    while(!cueCached(big,bigLen)){
        if(++spins>5000)return fail("decode did not finish");
        usleep(1000);
    }
    clock_gettime(CLOCK_MONOTONIC,&b);
    double readyMs=(b.tv_sec-a.tv_sec)*1000.0+(b.tv_nsec-a.tv_nsec)/1e6;
    int decodes=decodeCount(), micros=lastDecodeMicros();
    clock_gettime(CLOCK_MONOTONIC,&a);
    if(playCue(-1,big2,bigLen,1)!=1)return fail("cached play");
    clock_gettime(CLOCK_MONOTONIC,&b);
    double hitMs=(b.tv_sec-a.tv_sec)*1000.0+(b.tv_nsec-a.tv_nsec)/1e6;
    printf("first-play main %.2f ms, decode off-frame %.2f ms (worker %d us), cached %.2f ms, decodes %d -> %d\n",
        mainMs,readyMs,micros,hitMs,decodes,decodeCount());
    if(!(mainMs<30 && hitMs<10 && decodeCount()==decodes && micros>mainMs*1000*0.5))
        return fail("first-play cost was not moved off the caller");
    (void)t0;(void)t1; stopCue(-1); free(intro); free(loop); free(next); free(big); free(big2);
    printf("PASS: music fade and clip cache\n");
    return 0;
}
