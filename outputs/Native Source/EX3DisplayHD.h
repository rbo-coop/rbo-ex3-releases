// Included by EX3Window.m. EX3 keeps its original logical viewport.
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
static CAMetalLayer *displayHD;
static id<MTLCommandQueue> displayQueue;
static id<MTLRenderPipelineState> displayPipeline;
static int quality=2;
static int fillScreen=1;
static int lastQuality=-1;
static id<MTLTexture> uploads[3];
static dispatch_semaphore_t available[3];
static unsigned currentUpload;
static dispatch_queue_t presenter;
static atomic_uint displayCompleted,displayMissed;
unsigned framesCompleted(void){return atomic_load(&displayCompleted);}
unsigned framesMissed(void){return atomic_load(&displayMissed);}
static atomic_uint presentedFrames,noTimestamp;
static atomic_uint_fast64_t lastDisplayUS;
static atomic_uint longGaps;
unsigned framesVisible(void){return atomic_load(&presentedFrames);}
unsigned framesWithoutTimestamp(void){return atomic_load(&noTimestamp);}
unsigned gapsOver25ms(void){return atomic_load(&longGaps);}
void selectDisplayMode(int mode){if(mode>=0 && mode<=2)quality=mode;}
static NSString *screenShader =
@"#include <metal_stdlib>\n"
"using namespace metal;\n"
"struct Out { float4 pos [[position]]; float2 uv; };\n"
"vertex Out screen(uint i [[vertex_id]]) {\n"
" float2 p=float2((i<<1)&2,i&2); return {float4(p*float2(2,-2)+float2(-1,1),0,1),p}; }\n"
"float gap(float3 a,float3 b){return dot(abs(a-b),float3(.30,.50,.20));}\n"
"fragment float4 enhance(Out f [[stage_in]], texture2d<float> src [[texture(0)]],constant float4& opt [[buffer(0)]]){\n"
" float2 uv=(f.uv-.5)*opt.xy+.5; if(any(uv<0)||any(uv>=1)) return float4(0,0,0,1);\n"
" constexpr sampler point(filter::nearest,address::clamp_to_edge);\n"
" constexpr sampler linear(filter::linear,address::clamp_to_edge);\n"
" float2 sz=float2(src.get_width(),src.get_height()); float2 p=uv*sz;\n"
" float2 c=floor(p)+.5, d=p-c, step=select(float2(-1),float2(1),d>=0);\n"
" float3 mid=src.sample(point,c/sz).rgb; if(opt.z==0) return float4(mid,1);\n"
// Keep flat areas sharp. Blend across a stair corner only if the two
// adjacent samples agree and both opposite edges continue the contour.
" float2 dx=float2(step.x,0)/sz, dy=float2(0,step.y)/sz; float2 t=c/sz;\n"
" float3 a=src.sample(point,t+dx).rgb, b=src.sample(point,t+dy).rgb;\n"
" float3 x=src.sample(point,t-dx).rgb, y=src.sample(point,t-dy).rgb;\n"
" float contrast=min(gap(mid,a),gap(mid,b));\n"
" float edge=smoothstep(.035,.17,contrast-gap(a,b)*1.7)*smoothstep(.04,.18,min(gap(a,x),gap(b,y)));\n"
" float2 w=smoothstep(float2(.10),float2(.85),abs(d));\n"
" float3 base=src.sample(linear,(c+step*w)/sz).rgb;\n"
" float3 slope=mix(mid,(a+b)*.5,smoothstep(.32,.96,abs(d.x)+abs(d.y)));\n"
" return float4(mix(base,slope,edge*.88),1); }\n";
static BOOL prepareDisplay(void){
    id<MTLDevice> device=MTLCreateSystemDefaultDevice();
    if(!device)return NO;
    NSError *error=nil;
    id<MTLLibrary> lib=[device newLibraryWithSource:screenShader options:nil error:&error];
    if(!lib){NSLog(@"EX3 shader %@",error);return NO;}
    MTLRenderPipelineDescriptor *desc=[MTLRenderPipelineDescriptor new];
    desc.vertexFunction=[lib newFunctionWithName:@"screen"];
    desc.fragmentFunction=[lib newFunctionWithName:@"enhance"];
    desc.colorAttachments[0].pixelFormat=MTLPixelFormatBGRA8Unorm;
    displayPipeline=[device newRenderPipelineStateWithDescriptor:desc error:&error];
    displayQueue=[device newCommandQueue];
    if(!displayPipeline||!displayQueue){NSLog(@"EX3 pipeline %@",error);return NO;}
    presenter=dispatch_queue_create("local.rbo.display",dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL,QOS_CLASS_USER_INTERACTIVE,0));
    displayHD=[CAMetalLayer layer];
    displayHD.device=device;
    displayHD.pixelFormat=MTLPixelFormatBGRA8Unorm;
    displayHD.opaque=YES;
    displayHD.maximumDrawableCount=3;
    for(int i=0;i<3;i++)available[i]=dispatch_semaphore_create(1);
    return YES;
}
int battleScale(void){return quality==2?2:1;}
static void submitHD(const void *pixels,int scale){
    CGSize size=[view convertSizeToBacking:view.bounds.size];
    if(size.width<1||size.height<1||window.miniaturized)return;
    if(!CGSizeEqualToSize(size,displayHD.drawableSize))displayHD.drawableSize=size;
    int w=640*scale,h=480*scale;
    unsigned index=currentUpload%3;
    dispatch_semaphore_t ready=available[index];
    // The compositor can stall during activation and display changes.
    // Bound outstanding frames and never block the simulation on nextDrawable.
    if(dispatch_semaphore_wait(ready,DISPATCH_TIME_NOW)){displayMissed++;return;}
    currentUpload++;
    if(uploads[index].width!=w){
        MTLTextureDescriptor *desc=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:w height:h mipmapped:NO];
        desc.storageMode=MTLStorageModeShared;desc.usage=MTLTextureUsageShaderRead;
        uploads[index]=[displayHD.device newTextureWithDescriptor:desc];
    }
    id<MTLTexture> tex=uploads[index];
    if(!tex){displayMissed++;dispatch_semaphore_signal(ready);return;}
    [tex replaceRegion:MTLRegionMake2D(0,0,w,h) mipmapLevel:0 withBytes:pixels bytesPerRow:w*4];
    int mode=quality;
    dispatch_async(presenter,^{ @autoreleasepool {
    id<CAMetalDrawable> target=[displayHD nextDrawable];
    if(!target){displayMissed++;dispatch_semaphore_signal(ready);return;}
    id<MTLCommandBuffer> cb=[displayQueue commandBuffer];
    MTLRenderPassDescriptor *rp=[MTLRenderPassDescriptor renderPassDescriptor];
    rp.colorAttachments[0].texture=target.texture;
    rp.colorAttachments[0].loadAction=MTLLoadActionDontCare;
    rp.colorAttachments[0].storeAction=MTLStoreActionStore;
    id<MTLRenderCommandEncoder> enc=[cb renderCommandEncoderWithDescriptor:rp];
    float ratio=(float)size.width*3/(size.height*4);
    float opts[4]={fillScreen?1.0f:fmaxf(1,ratio),fillScreen?1.0f:fmaxf(1,1/ratio),(float)mode,0};
    [enc setRenderPipelineState:displayPipeline];
    [enc setFragmentTexture:tex atIndex:0];
    [enc setFragmentBytes:opts length:sizeof(opts) atIndex:0];
    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [enc endEncoding];
    [target addPresentedHandler:^(id<MTLDrawable> d){
        uint64_t stamp=(uint64_t)(d.presentedTime*1000000.);
        if(!stamp){noTimestamp++;return;}
        uint64_t prev=atomic_exchange(&lastDisplayUS,stamp);
        if(prev && stamp>prev+25000)longGaps++;
        presentedFrames++;
    }];
    [cb presentDrawable:target];
    [cb addCompletedHandler:^(id<MTLCommandBuffer> buffer){if(buffer.status==MTLCommandBufferStatusCompleted)displayCompleted++;else displayMissed++;dispatch_semaphore_signal(ready);}];
    [cb commit];
    }});
    if(lastQuality!=quality){
        fprintf(stderr,"EX3 Metal mode %d, source %dx%d, display %.0fx%.0f\n",quality,w,h,size.width,size.height);
        lastQuality=quality;
    }
}
