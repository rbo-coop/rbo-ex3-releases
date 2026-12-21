#import <Cocoa/Cocoa.h>
#import <AudioToolbox/AudioToolbox.h>
#import <stdatomic.h>
#import <QuartzCore/QuartzCore.h>
#import <GameController/GameController.h>
#import <math.h>
#import <pthread.h>
#import <dispatch/dispatch.h>
static NSWindow *window;
static NSView *view;
static CALayer *screenLayer;
static CATextLayer *fpsLayer;
static int fpsVisible=1;
static unsigned fpsLastShown;
static BOOL fpsUseVisible;
static double fpsLastTime;
static BOOL inFullScreenTransition;
#include "EX3DisplayHD.h"
static int keys;
static BOOL done;
@interface EX3WindowDelegate : NSObject<NSWindowDelegate>
@end
@implementation EX3WindowDelegate
- (void)windowWillEnterFullScreen:(NSNotification *)n {
    inFullScreenTransition = YES;
    window.contentResizeIncrements = NSMakeSize(1, 1);
}
- (void)windowDidEnterFullScreen:(NSNotification *)n {
    inFullScreenTransition = NO;
    [window makeKeyAndOrderFront:nil];
}
- (void)windowWillExitFullScreen:(NSNotification *)n {
    inFullScreenTransition = YES;
}
- (void)windowDidExitFullScreen:(NSNotification *)n {
    inFullScreenTransition = NO;
    if (!fillScreen) window.contentAspectRatio = NSMakeSize(4, 3);
    [window makeKeyAndOrderFront:nil];
}
- (void)windowDidFailToEnterFullScreen:(NSWindow *)w {
    inFullScreenTransition = NO;
    if (!fillScreen) window.contentAspectRatio = NSMakeSize(4, 3);
}
- (void)windowDidFailToExitFullScreen:(NSWindow *)w {
    inFullScreenTransition = NO;
}
- (void)windowWillClose:(NSNotification *)n {
    done = YES;
}
@end
static EX3WindowDelegate *windowDelegate;
static atomic_bool muted;
// EX3 uses sparse effect IDs (Poring 1302, GO 6302). Reserve the
// music buses beyond the full 10,000-channel EX3 sound table.
enum { EffectLimit=10000, Ambient=EffectLimit, Music=Ambient+1, VoiceCount=Music+1, Repeat=0x10000,
       AsyncBytes=2*1024*1024, FadeSlots=128, CrossfadeSamples=22050 };
// FUN_00466be0 / FUN_00466c10 / FUN_00466c40. Centibels, one step per 1/60 s,
// matching FUN_00466ab0 on the sound clock from FUN_0046a800(..., 1, 60).
typedef struct { atomic_int active,current,target,step,stopWhenDone,kind,channel; } FadeSlot;
static FadeSlot fades[FadeSlots];
static atomic_int busCb[2];
static atomic_int voiceCb[VoiceCount];
static atomic_int voiceEpoch[VoiceCount];
static atomic_int voiceSerial[VoiceCount];
static atomic_int playSerial,shownEnv[2],shownFrames[2],lastDecodeUs,decodeRuns;
static int silenceRequested(void){
    return getenv("EX3_MUTE")!=NULL || getenv("EX3_TEST_MUTE")!=NULL;
}
static float cueVolume(int channel){
    if(muted)return 0;
    float base=channel<0?0.16f:0.40f;
    int cb=0;
    if(channel==-1)cb=atomic_load(&busCb[0]);
    else if(channel==-2)cb=atomic_load(&busCb[1]);
    else if((unsigned)channel<(unsigned)VoiceCount)cb=atomic_load(&voiceCb[channel]);
    return cb?base*powf(10.f,cb/2000.f):base;
}
static NSMutableDictionary<NSNumber *,NSSound *> *sounds;
static NSData *followData[2];
static int followWait[2];
static int musicIndex(int channel){return channel==-1?0:channel==-2?1:-1;}
int playCue(int channel,const void *data,int length,int loop);
static int playLarge(int voice,const uint8_t *data,int length,NSData *held,int loop);
static atomic_int voiceAlive[2];
static void pushSoundVolumes(void){
    if(!sounds)return;
    int hot=0;
    for(int s=0;s<FadeSlots && !hot;s++)hot=atomic_load(&fades[s].active)==1;
    if(!hot)return;
    for(NSNumber *channel in sounds)sounds[channel].volume=cueVolume(channel.intValue);
}
static void advanceMusic(void){
    if(!sounds)return;
    pushSoundVolumes();
    for(int i=0;i<2;i++){
        if(!followData[i])continue;
        int channel=i?-2:-1;
        NSSound *sound=sounds[@(channel)];
        // The intro plays on the mixer. The wait stays full while that voice
        // is alive, so the loop starts on the next poll after it ends.
        if((sound && sound.playing) || atomic_load(&voiceAlive[i])){followWait[i]=8;continue;}
        if(followWait[i]++<8)continue;
        NSData *data=followData[i];
        followData[i]=nil;
        playCue(channel,data.bytes,(int)data.length,1);
    }
}
void followCue(int channel,const void *data,int length){
 @autoreleasepool {
    int i=musicIndex(channel);
    if(i<0)return;
    followData[i]=(data&&length>0)?[NSData dataWithBytes:data length:length]:nil;
    followWait[i]=0;
    // The loop is decoded here, off the frame that will later start it.
    if(followData[i].length>=AsyncBytes)
        playLarge(-1,followData[i].bytes,(int)followData[i].length,followData[i],0);
 }
}
typedef struct {
    unsigned long long key,hash; int16_t *pcm; int frames;
    atomic_int ready; int voice,loop,serial,epoch;
} Clip;
static Clip clips[512];
static NSData *clipHold[512];
static atomic_int clipCount;
static pthread_mutex_t clipLock=PTHREAD_MUTEX_INITIALIZER;
// The audio callback owns playback state. The host publishes commands
// (clip index + 1 with a loop bit, or -1 for stop) after decoding.
typedef struct { Clip *clip; int pos,loop; atomic_int command; } MixVoice;
static MixVoice mixVoices[VoiceCount];
static float envNow[VoiceCount],envStep[VoiceCount];
typedef struct { Clip *clip; int pos,loop; float env,step; } Tail;
static Tail tails[2];
static atomic_bool ambientActive;
static AudioQueueRef mixer;
static int ensureMixer(void);
static void postPlay(int voice,int clip,int loop,int epoch){
    if(voice<0||voice>=VoiceCount)return;
    if(atomic_load(&voiceEpoch[voice])!=epoch)return;
    int cmd=(clip+1)|(loop?Repeat:0);
    atomic_store_explicit(&mixVoices[voice].command,cmd,memory_order_release);
    if(atomic_load(&voiceEpoch[voice])!=epoch){
        int expected=cmd;
        atomic_compare_exchange_strong_explicit(&mixVoices[voice].command,&expected,-1,memory_order_acq_rel,memory_order_acquire);
        return;
    }
    int slot=voice==Music?0:voice==Ambient?1:-1;
    if(slot>=0)atomic_store(&voiceAlive[slot],1);
    if(voice==Ambient)ambientActive=true;
}
static void postStop(int voice){
    if(voice<0||voice>=VoiceCount)return;
    atomic_fetch_add(&voiceEpoch[voice],1);
    atomic_store_explicit(&mixVoices[voice].command,-1,memory_order_release);
    int slot=voice==Music?0:voice==Ambient?1:-1;
    if(slot>=0)atomic_store(&voiceAlive[slot],0);
    if(voice==Ambient)ambientActive=false;
}
static int fadeActive(int bus){
    for(int s=0;s<FadeSlots;s++){
        if(atomic_load(&fades[s].active)!=1||atomic_load(&fades[s].kind)!=3)continue;
        if((atomic_load(&fades[s].channel)==8?1:0)==bus)return 1;
    }
    return 0;
}
static int16_t inPCM[8192];
static atomic_uint inRd, inWr;
static void tickFades(int frames){
    static int acc;
    acc+=frames*2;
    int ticks=acc/735; acc-=ticks*735;
    if(ticks<=0)return;
    for(int s=0;s<FadeSlots;s++){
        if(atomic_load_explicit(&fades[s].active,memory_order_acquire)!=1)continue;
        int cur=atomic_load(&fades[s].current),target=atomic_load(&fades[s].target),step=atomic_load(&fades[s].step);
        long next=(long)cur+(long)step*ticks; int done=0;
        if(step<0){ if(next<=target){next=target;done=1;} }
        else if(step>0){ if(next>=target){next=target;done=1;} }
        else if(cur==target)done=1;
        if(next>0)next=0; if(next<-10000)next=-10000;
        atomic_store(&fades[s].current,(int)next);
        int kind=atomic_load(&fades[s].kind),ch=atomic_load(&fades[s].channel);
        if(kind==3)atomic_store(&busCb[ch==8?1:0],(int)next);
        else if((kind==1||kind==2)&&ch>=0&&ch<VoiceCount)atomic_store(&voiceCb[ch],(int)next);
        if(!done)continue;
        atomic_store(&fades[s].active,2);
        if(atomic_load(&fades[s].stopWhenDone)!=1)continue;
        if(kind==3)postStop(ch==8?Ambient:Music);
        else if((kind==1||kind==2)&&ch>=0&&ch<VoiceCount)postStop(ch);
    }
}
static float voiceGain(int i){
    float base=(i==Ambient||i==Music)?0.16f:0.40f;
    int cb=i==Music?atomic_load(&busCb[0]):i==Ambient?atomic_load(&busCb[1]):atomic_load(&voiceCb[i]);
    return cb?base*powf(10.f,cb/2000.f):base;
}
static float softLimitMac(float x){
    const float knee=23500.f, head=32767.f-knee;
    if(x>knee){float o=(x-knee)/head; return knee+head*(o/(1.f+o));}
    if(x<-knee){float o=(-x-knee)/head; return -knee-head*(o/(1.f+o));}
    return x;
}
static void mixRender(void *user,AudioQueueRef queue,AudioQueueBufferRef buffer){
    int frames=buffer->mAudioDataBytesCapacity/2;
    int16_t *out=buffer->mAudioData;
    float bgmAcc[1024], sfxAcc[1024];
    int cap=frames<1024?frames:1024;
    memset(bgmAcc,0,(size_t)cap*sizeof(float));
    memset(sfxAcc,0,(size_t)cap*sizeof(float));
    int activeSfx=0;
    tickFades(frames);
    for(int i=0;i<VoiceCount;i++){
        MixVoice *v=mixVoices+i;
        // Skip idle channels without a read-modify-write on every slot.
        int cmd=atomic_load_explicit(&v->command,memory_order_acquire);
        if(!cmd && !v->clip)continue;
        if(cmd)cmd=atomic_exchange_explicit(&v->command,0,memory_order_acq_rel);
        if(cmd<0){
            v->clip=NULL;
            if(i==Music){envNow[i]=0;envStep[i]=0;tails[0].clip=NULL;}
            if(i==Ambient){envNow[i]=0;envStep[i]=0;tails[1].clip=NULL;}
        }else if(cmd>0){
            int idx=(cmd&65535)-1,n=atomic_load(&clipCount);
            Clip *next=(idx>=0&&idx<n&&atomic_load_explicit(&clips[idx].ready,memory_order_acquire)==1)?&clips[idx]:NULL;
            if(next){
                int bus=i==Music?0:i==Ambient?1:-1;
                if(bus>=0&&v->clip&&v->clip!=next){
                    tails[bus].clip=v->clip; tails[bus].pos=v->pos; tails[bus].loop=v->loop;
                    tails[bus].env=envNow[i]>0?envNow[i]:1.f;
                    tails[bus].step=-1.f/CrossfadeSamples;
                    envNow[i]=0; envStep[i]=1.f/CrossfadeSamples;
                }else if(bus>=0){envNow[i]=1;envStep[i]=0;}
                if(bus>=0&&!fadeActive(bus))atomic_store(&busCb[bus],0);
                v->clip=next; v->loop=cmd&Repeat; v->pos=0;
            }
        }
        if(!v->clip)continue;
        int shaped=i==Music||i==Ambient;
        if(!shaped)activeSfx++;
        float *dst=shaped?bgmAcc:sfxAcc;
        int16_t *pcm=v->clip->pcm;
        int total=v->clip->frames,pos=v->pos,loop=v->loop;
        float g=voiceGain(i),e=shaped?envNow[i]:1.f,es=shaped?envStep[i]:0.f;
        for(int s=0;s<cap;s++){
            if(pos>=total){ if(!loop)break; pos=0; }
            dst[s]+=(float)pcm[pos]*g*e;
            pos++;
            e+=es;
            if(es>0&&e>=1){e=1;es=0;}
            if(es<0&&e<=0){e=0;es=0;}
        }
        v->pos=pos;
        if(shaped){envNow[i]=e;envStep[i]=es;}
        if(!loop&&pos>=total)v->clip=NULL;
        if(i==Music)atomic_store(&voiceAlive[0],v->clip!=NULL);
        if(i==Ambient)atomic_store(&voiceAlive[1],v->clip!=NULL);
    }
    for(int bus=0;bus<2;bus++){
        Tail *t=tails+bus;
        if(!t->clip)continue;
        float g=voiceGain(bus?Ambient:Music),e=t->env,es=t->step;
        int16_t *pcm=t->clip->pcm; int total=t->clip->frames,pos=t->pos,loop=t->loop;
        for(int s=0;s<cap && e>0;s++){
            if(pos>=total){ if(!loop)break; pos=0; }
            bgmAcc[s]+=(float)pcm[pos]*g*e;
            pos++; e+=es; if(e<0)e=0; if(e>1)e=1;
        }
        t->pos=pos; t->env=e;
        if(e<=0||(!loop&&pos>=total))t->clip=NULL;
    }
    float sfxScale=(activeSfx>2)?(1.f/sqrtf((float)activeSfx*0.5f)):1.f;
    unsigned rd=atomic_load_explicit(&inRd,memory_order_relaxed);
    unsigned wr=atomic_load_explicit(&inWr,memory_order_acquire);
    for(int s=0;s<cap;s++){
        float sample=bgmAcc[s]+sfxAcc[s]*sfxScale;
        if((int)(wr-rd)>0){sample+=(float)inPCM[rd&8191];rd++;}
        sample=softLimitMac(sample);
        out[s]=sample>32767.f?32767:sample<-32768.f?-32768:(int16_t)sample;
    }
    atomic_store_explicit(&inRd,rd,memory_order_release);
    atomic_store(&shownEnv[0],(int)(envNow[Music]*1000));
    atomic_store(&shownEnv[1],tails[0].clip?(int)(tails[0].env*1000):0);
    atomic_store(&shownFrames[0],mixVoices[Music].clip?mixVoices[Music].clip->frames:0);
    atomic_store(&shownFrames[1],mixVoices[Ambient].clip?mixVoices[Ambient].clip->frames:0);
    if(muted)memset(out,0,(size_t)frames*2);
    buffer->mAudioDataByteSize=frames*2;
    AudioQueueEnqueueBuffer(queue,buffer,0,NULL);
}
void pushStreamPCM(const int16_t *pcm,int count){
    if(!pcm||count<=0)return;
    if(count>4096)count=4096;
    unsigned wr=atomic_load_explicit(&inWr,memory_order_relaxed);
    unsigned rd=atomic_load_explicit(&inRd,memory_order_acquire);
    /* Keep stream audio within ~100ms (2205 samples at 22050 Hz) to avoid drift after jitter. */
    if((int)(wr-rd)+count>2205){
        atomic_store_explicit(&inRd,wr+(unsigned)count-2205,memory_order_release);
    }
    for(int i=0;i<count;i++)inPCM[(wr+(unsigned)i)&8191]=pcm[i];
    atomic_store_explicit(&inWr,wr+(unsigned)count,memory_order_release);
}
static int guestKeys[2],guestPulse[2];
static void guestKey(unsigned code,BOOL down){
    // Ordered like EX3's direction bits and eight pad buttons.
    static const unsigned char codes[2][12]={
      {37,38,34,40,32,31,16,35,4,41,11,45},
      {88,86,91,87,89,92,75,67,82,65,69,78}
    };
    for(int p=0;p<2;p++)for(int b=0;b<12;b++)if(code==codes[p][b]){
        if(down)guestKeys[p]|=1<<b;else guestKeys[p]&=~(1<<b);
    }
}
static int readGamepad(NSUInteger idx){
    NSArray<GCController *> *pads=GCController.controllers;
    if(idx>=pads.count)return 0;
    GCController *ctrl=pads[idx];
    GCExtendedGamepad *g=ctrl.extendedGamepad;
    int bits=0;
    if(g){
        float x=g.leftThumbstick.xAxis.value,y=g.leftThumbstick.yAxis.value;
        if(g.dpad.right.pressed||x>.38f)bits|=1;
        if(g.dpad.left.pressed||x<-.38f)bits|=2;
        if(g.dpad.up.pressed||y>.38f)bits|=4;
        if(g.dpad.down.pressed||y<-.38f)bits|=8;
        if(g.buttonA.pressed)bits|=16;
        if(g.buttonB.pressed)bits|=32;
        if(g.buttonX.pressed)bits|=64;
        if(g.buttonY.pressed)bits|=128;
        if(g.buttonMenu.pressed)bits|=256;
        if(@available(macOS 10.15, *)){
            if(g.buttonOptions && g.buttonOptions.pressed)bits|=128;
        }
        if(g.leftShoulder.pressed)bits|=512;
        if(g.rightShoulder.pressed)bits|=1024;
        if(g.leftTrigger.value>.4f)bits|=2048;
        if(g.rightTrigger.value>.4f)bits|=64;
        return bits;
    }
    GCMicroGamepad *m=ctrl.microGamepad;
    if(m){
        float x=m.dpad.xAxis.value,y=m.dpad.yAxis.value;
        if(x>.38f)bits|=1;
        if(x<-.38f)bits|=2;
        if(y>.38f)bits|=4;
        if(y<-.38f)bits|=8;
        if(m.buttonA.pressed)bits|=16;
        if(m.buttonX.pressed)bits|=32;
        if(m.buttonMenu.pressed)bits|=256;
    }
    return bits;
}
static int prevPad0=0;
int guestPad(int player){
 @autoreleasepool {
    if(player<1 || player>2 || !window.keyWindow)return 0;
    int bits=guestKeys[player-1]|guestPulse[player-1];
    return bits|readGamepad((NSUInteger)player);
 }
}
static int keyMap[12] = {124, 123, 126, 125, 6, 7, 8, 9, 0, 1, 2, 3};
static atomic_int lastRawKey = -1;
void setKeyMap(const int *codes, int count) {
    if (!codes || count <= 0) return;
    if (count > 12) count = 12;
    for (int i = 0; i < count; i++) {
        if (codes[i] >= 0) keyMap[i] = codes[i];
    }
    keys = 0;
}
int popRawKey(void) {
    return atomic_exchange(&lastRawKey, -1);
}
static int mask(unsigned code) {
    if (code == 36 || code == 76) return 16;
    if (code == 53) return 0x10000;
    if (code == 120) return 0x200000;
    for (int i = 0; i < 12; i++) {
        if ((int)code == keyMap[i]) return 1 << i;
    }
    if (code == 19) return 0x80000;
    if (code == 20) return 0x100000;
    if (code == 40) return 0x20000;
    return 0;
}
void openWindow(void) {
 @autoreleasepool {
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
    [NSApp finishLaunching];
    [NSThread currentThread].qualityOfService=NSQualityOfServiceUserInteractive;
    static id gameActivity;
    gameActivity=[NSProcessInfo.processInfo beginActivityWithOptions:
        NSActivityUserInitiatedAllowingIdleSystemSleep|NSActivityLatencyCritical
        reason:@"Real-time EX3 input and rendering"];
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,1280,720)
      styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskMiniaturizable|NSWindowStyleMaskResizable
      backing:NSBackingStoreBuffered defer:NO];
    window.title=@"Ragnarok Battle Offline EX3   ·   Arrows   Z X C V   A S D F   ·   K clears the part   ·   Esc pause menu";
    if(!fillScreen)window.contentAspectRatio=NSMakeSize(4,3);
    window.collectionBehavior|=NSWindowCollectionBehaviorFullScreenPrimary;
    windowDelegate=[EX3WindowDelegate new];
    window.delegate=windowDelegate;
    window.releasedWhenClosed=NO;
    if(!NSApp.mainMenu){
        NSMenu *bar=[NSMenu new];
        NSMenuItem *appItem=[NSMenuItem new];
        NSMenu *appMenu=[NSMenu new];
        [appMenu addItemWithTitle:@"Quit Ragnarok Battle Offline" action:@selector(terminate:) keyEquivalent:@"q"];
        appItem.submenu=appMenu;
        [bar addItem:appItem];
        NSMenuItem *viewItem=[NSMenuItem new];
        NSMenu *viewMenu=[[NSMenu alloc] initWithTitle:@"View"];
        NSMenuItem *fsItem=[viewMenu addItemWithTitle:@"Enter Full Screen" action:@selector(toggleFullScreen:) keyEquivalent:@"f"];
        fsItem.keyEquivalentModifierMask=NSEventModifierFlagCommand|NSEventModifierFlagControl;
        viewItem.submenu=viewMenu;
        [bar addItem:viewItem];
        NSApp.mainMenu=bar;
    }
    view=[[NSView alloc] initWithFrame:window.contentView.bounds];
    screenLayer=prepareDisplay()?displayHD:[CALayer layer];
    screenLayer.contentsGravity=fillScreen?kCAGravityResize:kCAGravityResizeAspect;
    screenLayer.magnificationFilter=kCAFilterNearest;
    screenLayer.opaque=YES;
    fpsLayer=[CATextLayer layer];
    fpsLayer.font=(__bridge CFTypeRef)@"Menlo-Bold";
    fpsLayer.fontSize=12.0;
    fpsLayer.foregroundColor=[NSColor colorWithRed:0.60 green:0.88 blue:0.78 alpha:0.95].CGColor;
    fpsLayer.backgroundColor=[NSColor colorWithWhite:0.0 alpha:0.55].CGColor;
    fpsLayer.cornerRadius=5.0;
    fpsLayer.alignmentMode=kCAAlignmentCenter;
    fpsLayer.contentsScale=window.backingScaleFactor?:2.0;
    fpsLayer.frame=NSMakeRect(8,view.bounds.size.height-26,68,20);
    fpsLayer.autoresizingMask=kCALayerMaxXMargin|kCALayerMinYMargin;
    fpsLayer.hidden=!fpsVisible;
    fpsLayer.string=@"-- FPS";
    [screenLayer addSublayer:fpsLayer];
    fpsLastShown=framesVisible();
    fpsLastTime=CACurrentMediaTime();
    view.layer=screenLayer;
    view.wantsLayer=YES;
    window.contentView=view;window.backgroundColor=NSColor.blackColor;
    [window center];[window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
    [GCController startWirelessControllerDiscoveryWithCompletionHandler:nil];
    if(silenceRequested())muted=YES;
    if(!muted)ensureMixer();
 }
}
static int naming,directName;
static unsigned char nameQueue[32];
static int nameHead,nameTail;
void setFpsVisible(int visible){
 @autoreleasepool {
    fpsVisible=visible?1:0;
    if(fpsLayer){
        [CATransaction begin];
        [CATransaction setDisableActions:YES];
        fpsLayer.hidden=!fpsVisible;
        [CATransaction commit];
    }
 }
}
void nameEntry(int active){
    if(active==naming)return;
    naming=active;directName=active;keys=0;nameHead=nameTail=0;
}
int typingName(void){return naming&&directName;}
int nextNameKey(void){return nameHead==nameTail?0:nameQueue[nameHead++%32];}
int pollKeys(void) {
 @autoreleasepool {
    advanceMusic();
    // A full press and release can arrive in one event drain. Deliver its
    // down edge for one sample without leaving the held state set.
    int taps=0, guestTaps[2]={0,0};
    NSEvent *e;
    while ((e=[NSApp nextEventMatchingMask:NSEventMaskAny untilDate:NSDate.distantPast inMode:NSDefaultRunLoopMode dequeue:YES])) {
        if(e.type==NSEventTypeKeyDown || e.type==NSEventTypeKeyUp) {
            guestKey(e.keyCode,e.type==NSEventTypeKeyDown);
            if(e.type==NSEventTypeKeyDown && !e.isARepeat)
                for(int p=0;p<2;p++) guestTaps[p]|=guestKeys[p]&0xff0;
            if(e.type==NSEventTypeKeyUp)keys&=~mask(e.keyCode);
            else if(!e.isARepeat) {
                NSEventModifierFlags mods=e.modifierFlags&NSEventModifierFlagDeviceIndependentFlagsMask;
                if(e.keyCode==12 && (mods&NSEventModifierFlagCommand)){done=YES;continue;}
                if((e.keyCode==3 && (mods&(NSEventModifierFlagCommand|NSEventModifierFlagControl))==(NSEventModifierFlagCommand|NSEventModifierFlagControl)) ||
                   ((e.keyCode==36||e.keyCode==76) && (mods&NSEventModifierFlagOption)) ||
                   e.keyCode==103){
                    [window toggleFullScreen:nil];
                    continue;
                }
                if(naming && e.keyCode==48){directName=!directName;keys=0;continue;}
                if(typingName() && !(e.modifierFlags&NSEventModifierFlagCommand)){
                    NSString *text=e.charactersIgnoringModifiers;
                    int code=e.keyCode==53?27:e.keyCode==51?8:e.keyCode==36||e.keyCode==76?13:
                        text.length==1?[text characterAtIndex:0]:0;
                    if((code==8||code==13||code==27||(code>=32&&code<127)) && nameTail-nameHead<32)
                        nameQueue[nameTail++%32]=code;
                    continue;
                }
                if(!naming && !(e.modifierFlags&NSEventModifierFlagCommand)){
                    if(!e.isARepeat)atomic_store(&lastRawKey,(int)e.keyCode);
                    if(e.keyCode==18)quality=0; // 1
                    if(e.keyCode==21)quality=1; // 4
                    if(e.keyCode==23)quality=2; // 5
                    if(e.keyCode==22 && !e.isARepeat){ // 6: toggle fill vs 4:3
                        fillScreen=!fillScreen;
                        screenLayer.contentsGravity=fillScreen?kCAGravityResize:kCAGravityResizeAspect;
                        if(fillScreen)window.contentResizeIncrements=NSMakeSize(1,1);
                        else window.contentAspectRatio=NSMakeSize(4,3);
                    }
                }
                if(e.keyCode==46){
                    muted=!muted;
                    for(NSNumber *channel in sounds)sounds[channel].volume=cueVolume(channel.intValue);
                }
                keys|=mask(e.keyCode);
                taps|=mask(e.keyCode)&0xff0;
            }
        } else [NSApp sendEvent:e];
    }
    [NSApp updateWindows];
    if(fpsLayer){
        double now=CACurrentMediaTime();
        double dt=now-fpsLastTime;
        if(dt>=0.5){
            unsigned vis=framesVisible();
            if(vis && !fpsUseVisible){fpsUseVisible=YES;fpsLastShown=vis;}
            unsigned cur=fpsUseVisible?vis:framesCompleted();
            unsigned shown=cur>=fpsLastShown?cur-fpsLastShown:0;
            int fps=(int)llround(shown/dt);
            fpsLastShown=cur;
            fpsLastTime=now;
            [CATransaction begin];
            [CATransaction setDisableActions:YES];
            fpsLayer.contentsScale=window.backingScaleFactor?:2.0;
            fpsLayer.frame=NSMakeRect(8,view.bounds.size.height-26,68,20);
            fpsLayer.hidden=!fpsVisible;
            fpsLayer.string=[NSString stringWithFormat:@"%d FPS",fps];
            [CATransaction commit];
        }
    }
    if(done || (!window.visible && !window.miniaturized && !inFullScreenTransition))return -1;
    // 0x40000 marks a window that is not key, so the battle host can hold the
    // frame. 0x10000 stays set too: menus outside battle still treat it as pause.
    if(!window.keyWindow){keys=0;guestKeys[0]=guestKeys[1]=0;prevPad0=0;return 0x10000|0x40000;}
    for(int p=0;p<2;p++) guestPulse[p]=guestTaps[p];
    int pad=naming?0:readGamepad(0);
    int padTaps=(pad&~prevPad0)&0xff0;
    prevPad0=pad;
    return keys|taps|pad|padTaps;
 }
}
void presentSized(const void *pixels,int scale) {
 if(displayHD){ @autoreleasepool {submitHD(pixels,scale);} return; }
 @autoreleasepool {
    CFDataRef data=CFDataCreate(NULL,pixels,640*480*4*scale*scale);
    CGDataProviderRef provider=CGDataProviderCreateWithCFData(data);
    CGColorSpaceRef cs=CGColorSpaceCreateDeviceRGB();
    CGImageRef img=CGImageCreate(640*scale,480*scale,8,32,2560*scale,cs,kCGBitmapByteOrder32Little|kCGImageAlphaNoneSkipFirst,provider,NULL,false,kCGRenderingIntentDefault);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    screenLayer.contents=(__bridge id)img;
    [CATransaction commit];
    [CATransaction flush];
    CGImageRelease(img);CGColorSpaceRelease(cs);CGDataProviderRelease(provider);CFRelease(data);
 }
}
void present(const void *pixels){presentSized(pixels,1);}
void caption(const char *text) {
 @autoreleasepool {
    if(text && (strncmp(text,"Save failed",11)==0 ||
                strncmp(text,"Cannot read save",16)==0 ||
                strncmp(text,"Build not saved",15)==0)){
        NSString *msg=[NSString stringWithUTF8String:text];
        if(msg){window.title=[NSString stringWithFormat:@"RBO EX3 - %@",msg];return;}
    }
    window.title=@"RBO EX3";
 }
}
static void clearBusFades(int channel){
    int bus=musicIndex(channel);
    if(bus<0)return;
    for(int s=0;s<FadeSlots;s++){
        if(atomic_load(&fades[s].kind)!=3)continue;
        if((atomic_load(&fades[s].channel)==8?1:0)==bus){
            atomic_store(&fades[s].active,0);
            atomic_store(&fades[s].stopWhenDone,0);
        }
    }
    atomic_store(&busCb[bus],0);
}
void stopCue(int channel) {
 @autoreleasepool {
    clearBusFades(channel);
    int index=channel==-1?Music:channel==-2?Ambient:channel;
    if(index>=0 && index<VoiceCount)postStop(index);
    int music=musicIndex(channel);
    if(music>=0){followData[music]=nil;followWait[music]=0;}
    [sounds[@(channel)] stop];
    [sounds removeObjectForKey:@(channel)];
 }
}
static int ensureMixer(void){
    if(mixer)return 1;
    AudioStreamBasicDescription fmt={0};
    fmt.mSampleRate=22050; fmt.mFormatID=kAudioFormatLinearPCM;
    fmt.mFormatFlags=kLinearPCMFormatFlagIsSignedInteger|kLinearPCMFormatFlagIsPacked;
    fmt.mChannelsPerFrame=1; fmt.mBitsPerChannel=16; fmt.mFramesPerPacket=1;
    fmt.mBytesPerFrame=2; fmt.mBytesPerPacket=2;
    if(AudioQueueNewOutput(&fmt,mixRender,NULL,NULL,NULL,0,&mixer))return 0;
    for(int i=0;i<3;i++){
        AudioQueueBufferRef buffer=NULL;
        if(AudioQueueAllocateBuffer(mixer,512*2,&buffer))return 0;
        buffer->mAudioDataByteSize=512*2;
        memset(buffer->mAudioData,0,512*2);
        AudioQueueEnqueueBuffer(mixer,buffer,0,NULL);
    }
    if(AudioQueueStart(mixer,NULL)){AudioQueueDispose(mixer,true);mixer=NULL;return 0;}
    return 1;
}
static int16_t *convertClip(const uint8_t *data,int length,int *frames){
    if(length<44 || memcmp(data,"RIFF",4) || memcmp(data+8,"WAVE",4))return NULL;
    int pos=12, format=0, channels=0, rate=0, bits=0; const uint8_t *raw=NULL; int rawBytes=0;
    while(pos+8<=length){
        const uint8_t *chunk=data+pos; int size=chunk[4]|chunk[5]<<8|chunk[6]<<16|chunk[7]<<24; pos+=8;
        if(size<0 || pos+size>length)return NULL;
        if(!memcmp(chunk,"fmt ",4) && size>=16){
            format=data[pos]|data[pos+1]<<8; channels=data[pos+2]|data[pos+3]<<8;
            rate=data[pos+4]|data[pos+5]<<8|data[pos+6]<<16|data[pos+7]<<24;
            bits=data[pos+14]|data[pos+15]<<8;
        } else if(!memcmp(chunk,"data",4)){ raw=data+pos; rawBytes=size; }
        pos+=size+(size&1);
    }
    int width=channels*(bits/8);
    if(format!=1 || !raw || width<1 || channels<1 || channels>2 || (bits!=8 && bits!=16) || rate<8000)return NULL;
    int srcFrames=rawBytes/width;
    if(rate==22050 && bits==16 && (channels==1 || channels==2)){
        int16_t *dst=malloc((size_t)srcFrames*2); if(!dst)return NULL;
        if(channels==1)memcpy(dst,raw,(size_t)srcFrames*2);
        else for(int i=0;i<srcFrames;i++){
            const uint8_t *p=raw+i*4;
            int mixed=((int16_t)(p[0]|p[1]<<8)+(int16_t)(p[2]|p[3]<<8))/2;
            dst[i]=mixed;
        }
        *frames=srcFrames; return dst;
    }
    int dstFrames=(int)((double)srcFrames*22050.0/rate+0.5); if(dstFrames<1)return NULL;
    int16_t *dst=malloc((size_t)dstFrames*2); if(!dst)return NULL;
    for(int i=0;i<dstFrames;i++){
        double at=(double)i*rate/22050.0; int i0=(int)at; if(i0>=srcFrames)i0=srcFrames-1;
        int i1=i0+1<srcFrames?i0+1:i0; double frac=at-i0;
        double sample=0;
        for(int side=0;side<2;side++){
            int index=side?i1:i0; double value=0;
            for(int ch=0;ch<channels;ch++){
                const uint8_t *p=raw+(index*channels+ch)*(bits/8);
                value+=bits==16?(int16_t)(p[0]|p[1]<<8):(p[0]-128)*256;
            }
            sample+=((side?frac:1-frac)*value)/channels;
        }
        int mixed=(int)sample; dst[i]=mixed>32767?32767:mixed<-32768?-32768:mixed;
    }
    *frames=dstFrames; return dst;
}
static uint32_t cueHash(const uint8_t *data,int length){
    uint32_t hash=2166136261u^(uint32_t)length;
    for(int i=0;i<length;i++)hash=(hash^data[i])*16777619u;
    return hash;
}
// Large loops are found without walking the whole file. The full hash is
// stored beside the downmix once the decode queue has finished.
static unsigned long long cheapKey(const uint8_t *data,int length){
    uint32_t h=2166136261u^(uint32_t)length;
    int head=length<8192?length:8192;
    for(int i=0;i<head;i++)h=(h^data[i])*16777619u;
    if(length>8192){
        for(int i=length-8192;i<length;i++)h=(h^data[i])*16777619u;
        for(int at=0;at<length;at+=65536)
            for(int j=0;j<16&&at+j<length;j++)h=(h^data[at+j])*16777619u;
    }
    return ((unsigned long long)length<<32)|h;
}
static int findClip(unsigned long long key){
    int n=atomic_load(&clipCount);
    for(int i=0;i<n;i++)if(clips[i].key==key)return i;
    return -1;
}
static dispatch_queue_t decodeQueue;
static void finishDecode(int index){
    NSData *held=clipHold[index];
    const uint8_t *data=held.bytes; int length=held?(int)held.length:0;
    double t0=CACurrentMediaTime();
    unsigned long long hash=0; int frames=0; int16_t *pcm=NULL;
    if(data&&length>=44){
        hash=((unsigned long long)length<<32)|cueHash(data,length);
        pcm=convertClip(data,length,&frames);
    }
    atomic_store(&lastDecodeUs,(int)((CACurrentMediaTime()-t0)*1000000.0));
    atomic_fetch_add(&decodeRuns,1);
    pthread_mutex_lock(&clipLock);
    int voice=clips[index].voice,loop=clips[index].loop,serial=clips[index].serial,epoch=clips[index].epoch;
    clipHold[index]=nil;
    if(!pcm||frames<=0){
        free(pcm);
        atomic_store(&clips[index].ready,-1);
        pthread_mutex_unlock(&clipLock);
        if(voice>=0&&atomic_load(&voiceSerial[voice])==serial){
            int slot=voice==Music?0:voice==Ambient?1:-1;
            if(slot>=0)atomic_store(&voiceAlive[slot],0);
        }
        return;
    }
    clips[index].hash=hash; clips[index].pcm=pcm; clips[index].frames=frames;
    atomic_store_explicit(&clips[index].ready,1,memory_order_release);
    pthread_mutex_unlock(&clipLock);
    if(voice>=0&&atomic_load(&voiceSerial[voice])==serial)postPlay(voice,index,loop,epoch);
}
static int playLarge(int voice,const uint8_t *data,int length,NSData *held,int loop){
    if(!data||length<44||memcmp(data,"RIFF",4)||memcmp(data+8,"WAVE",4))return 0;
    if(voice>=VoiceCount)return 0;
    unsigned long long key=cheapKey(data,length);
    int serial=0,epoch=0;
    if(voice>=0){
        if(!ensureMixer())return 0;
        serial=atomic_fetch_add(&playSerial,1)+1;
        epoch=atomic_load(&voiceEpoch[voice]);
        atomic_store(&voiceSerial[voice],serial);
    }
    pthread_mutex_lock(&clipLock);
    int idx=findClip(key);
    if(idx>=0&&atomic_load(&clips[idx].ready)==1){
        pthread_mutex_unlock(&clipLock);
        if(voice>=0)postPlay(voice,idx,loop,epoch);
        return 1;
    }
    if(idx>=0){
        if(voice>=0){clips[idx].voice=voice;clips[idx].loop=loop;clips[idx].serial=serial;clips[idx].epoch=epoch;}
        pthread_mutex_unlock(&clipLock);
        if(voice>=0){int slot=voice==Music?0:voice==Ambient?1:-1; if(slot>=0)atomic_store(&voiceAlive[slot],1);}
        return 1;
    }
    int n=atomic_load(&clipCount);
    if(n>=512){pthread_mutex_unlock(&clipLock);return 0;}
    if(!held)held=[NSData dataWithBytes:data length:length];
    if(!held){pthread_mutex_unlock(&clipLock);return 0;}
    clips[n].key=key; clips[n].hash=0; clips[n].pcm=NULL; clips[n].frames=0;
    clips[n].voice=voice; clips[n].loop=loop; clips[n].serial=serial; clips[n].epoch=epoch;
    atomic_store(&clips[n].ready,0);
    clipHold[n]=held;
    atomic_store(&clipCount,n+1);
    pthread_mutex_unlock(&clipLock);
    if(voice>=0){int slot=voice==Music?0:voice==Ambient?1:-1; if(slot>=0)atomic_store(&voiceAlive[slot],1);}
    static dispatch_once_t once;
    dispatch_once(&once,^{decodeQueue=dispatch_queue_create("ex3.bgm.decode",DISPATCH_QUEUE_SERIAL);});
    int index=n;
    dispatch_async(decodeQueue,^{finishDecode(index);});
    return 1;
}
static int playPCM(int channel,const uint8_t *data,int length,unsigned long long key,int loop){
    int voice=channel==-1?Music:channel==-2?Ambient:channel;
    if(voice<0||voice>=VoiceCount)return 0;
    pthread_mutex_lock(&clipLock);
    int clip=findClip(key);
    if(clip<0){
        if(atomic_load(&clipCount)>=512){pthread_mutex_unlock(&clipLock);return 0;}
        int frames=0;
        int16_t *pcm=convertClip(data,length,&frames);
        if(!pcm||frames<=0){free(pcm);pthread_mutex_unlock(&clipLock);return 0;}
        clip=atomic_load(&clipCount);
        clips[clip].key=key; clips[clip].hash=key; clips[clip].pcm=pcm; clips[clip].frames=frames;
        atomic_store(&clips[clip].ready,1);
        atomic_store(&clipCount,clip+1);
    }else if(atomic_load(&clips[clip].ready)!=1){
        pthread_mutex_unlock(&clipLock);return 0;
    }
    pthread_mutex_unlock(&clipLock);
    if(!ensureMixer())return 0;
    int serial=atomic_fetch_add(&playSerial,1)+1;
    int epoch=atomic_load(&voiceEpoch[voice]);
    atomic_store(&voiceSerial[voice],serial);
    postPlay(voice,clip,loop,epoch);
    return 1;
}
int playCue(int channel,const void *data,int length,int loop) {
 @autoreleasepool {
    if(silenceRequested())muted=YES;
    if(!sounds)sounds=[NSMutableDictionary dictionary];
    static NSMutableDictionary<NSNumber *,NSSound *> *decoded;
    static NSMutableDictionary<NSNumber *,NSNumber *> *channelCue;
    if(!decoded){decoded=[NSMutableDictionary dictionary];channelCue=[NSMutableDictionary dictionary];}
    if(channel==-1||channel==-2)clearBusFades(channel);
    NSNumber *slot=@(channel);
    if(length>=AsyncBytes){
        int voice=channel==-1?Music:channel==-2?Ambient:channel;
        if(!playLarge(voice,data,length,nil,loop))return 0;
        if(channel<0&&sounds[slot]){[sounds[slot] stop];[sounds removeObjectForKey:slot];}
        return 1;
    }
    unsigned long long ident=((unsigned long long)length<<32)|cueHash(data,length);
    if(playPCM(channel,data,length,ident,loop)){
        if(channel<0 && sounds[slot]){[sounds[slot] stop];[sounds removeObjectForKey:slot];}
        return 1;
    }
    if(channel==-2 && ambientActive)stopCue(channel);
    NSNumber *key=@(ident);
    NSSound *sound=sounds[slot];
    if(sound && [channelCue[slot] isEqualToNumber:key]){
        [sound stop];
        sound.currentTime=0;
        sound.volume=cueVolume(channel);
        sound.loops=loop!=0;
        return [sound play];
    }
    [sound stop];
    [sounds removeObjectForKey:slot];
    NSSound *master=decoded[key];
    if(!master){
        master=[[NSSound alloc] initWithData:[NSData dataWithBytes:data length:length]];
        if(!master)return -1;
        decoded[key]=master;
    }
    sound=[master copy];
    if(!sound)return -1;
    sounds[slot]=sound;
    channelCue[slot]=key;
    sound.volume=cueVolume(channel);
    sound.loops=loop!=0;
    return [sound play];
 }
}
int cuePlaying(int channel) {
 @autoreleasepool {
    int slot=musicIndex(channel);
    if(slot>=0 && atomic_load(&voiceAlive[slot]))return 1;
    return (channel==-2 && ambientActive) || [sounds[@(channel)] isPlaying];
 }
}
void cueFadeBind(int slot,int kind,int channel){
    if(slot<0||slot>=FadeSlots)return;
    atomic_store(&fades[slot].active,0);
    atomic_store(&fades[slot].current,0);
    atomic_store(&fades[slot].target,0);
    atomic_store(&fades[slot].step,0);
    atomic_store(&fades[slot].stopWhenDone,0);
    atomic_store(&fades[slot].kind,kind);
    atomic_store(&fades[slot].channel,channel);
}
void cueFadeSet(int slot,int start,int target,int step,int flags){
    if(slot<0||slot>=FadeSlots)return;
    int kind=atomic_load(&fades[slot].kind),ch=atomic_load(&fades[slot].channel),current=start;
    if(start>0){
        if(kind==3)current=atomic_load(&busCb[ch==8?1:0]);
        else if(ch>=0&&ch<VoiceCount)current=atomic_load(&voiceCb[ch]);
    }
    atomic_store(&fades[slot].current,current);
    atomic_store(&fades[slot].target,target);
    atomic_store(&fades[slot].step,step);
    atomic_store(&fades[slot].stopWhenDone,flags==1);
}
void cueFadeArm(int slot,int state){
    if(slot<0||slot>=FadeSlots)return;
    atomic_store(&fades[slot].active,state);
    if(state!=1)return;
    int cur=atomic_load(&fades[slot].current),kind=atomic_load(&fades[slot].kind),ch=atomic_load(&fades[slot].channel);
    if(kind==3)atomic_store(&busCb[ch==8?1:0],cur);
    else if((kind==1||kind==2)&&ch>=0&&ch<VoiceCount)atomic_store(&voiceCb[ch],cur);
}
int cueFadeCurrent(int slot){return slot<0||slot>=FadeSlots?0:atomic_load(&fades[slot].current);}
int playingFrames(int channel){
    int slot=channel==-1?0:channel==-2?1:-1;
    return slot<0?0:atomic_load(&shownFrames[slot]);
}
int musicEnvelope(int which){return atomic_load(&shownEnv[which&1]);}
int cueCached(const void *data,int length){
    if(!data||length<44)return 0;
    unsigned long long key=length>=AsyncBytes?cheapKey(data,length):((unsigned long long)length<<32)|cueHash(data,length);
    pthread_mutex_lock(&clipLock);
    int idx=findClip(key);
    int hit=idx>=0&&atomic_load(&clips[idx].ready)==1;
    pthread_mutex_unlock(&clipLock);
    return hit;
}
int lastDecodeMicros(void){return atomic_load(&lastDecodeUs);}
int decodeCount(void){return atomic_load(&decodeRuns);}
void pumpCues(void){advanceMusic();}
