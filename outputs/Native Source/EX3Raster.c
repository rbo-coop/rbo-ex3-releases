#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#define EX3_EXPORT __declspec(dllexport)
#else
#define EX3_EXPORT
#endif
#include <stdint.h>
#include <math.h>
#include <string.h>
// Exact floor(v / 255) for all v in 0..65535 (zero lookup-table L1 cache misses).
static inline uint8_t d255(int v){
    int t=v+1;
    return (uint8_t)((t+(t>>8))>>8);
}
static inline void prepare(void){}
// EX3 pretransformed, axis aligned texture quads in the title layers.
typedef struct {float x,y,z,w; uint32_t color,spec;float u,v;} Vertex;
static int drawBand(int width,int y0,int y1,uint8_t *dst,const uint8_t *tex,int tw,int th,const Vertex *q,uint8_t *mask,float *zbuf);
EX3_EXPORT int drawQuad(uint8_t *dst,const uint8_t *tex,int tw,int th,const Vertex *q){
    prepare();
    const Vertex a=q[0],b=q[3];
    int finite=1;
    for(int i=0;i<4;i++)if(!(fabsf(q[i].x)<4096.f && fabsf(q[i].y)<4096.f))finite=0;
    // Lobby and creation panels are not always vertex 0 = top-left. Rejecting
    // that order dropped the skill page art and left its black backing.
    int ordered=finite && a.x<b.x && a.y<b.y && a.x>=-2048 && a.y>=-2048 && b.x<=4096 && b.y<=4096
        && a.x==q[2].x && a.y==q[1].y && b.x==q[1].x && b.y==q[2].y;
    if(!ordered){
        // Same contract as the ordered path: a finite quad is accepted even
        // when every texel is clear. drawBand still rejects a broken one.
        if(!(finite && tex && tw>0 && th>0))return 0;
        return drawBand(640,0,480,dst,tex,tw,th,q,NULL,NULL)>=0;
    }
    int y0=(int)fmaxf(0.f,ceilf(a.y)), y1=(int)fminf(480.f,ceilf(b.y));
    int x0=(int)fmaxf(0.f,ceilf(a.x)), x1=(int)fminf(640.f,ceilf(b.x));
    if(x0>=x1 || y0>=y1)return 1;
    float du=(b.u-a.u)/(b.x-a.x)*(float)tw;
    float dv=(b.v-a.v)/(b.y-a.y)*(float)th;
    float ustart=(a.u+(b.u-a.u)*((float)x0+0.5f-a.x)/(b.x-a.x))*(float)tw;
    float vv=(a.v+(b.v-a.v)*((float)y0+0.5f-a.y)/(b.y-a.y))*(float)th;
    int col[640];
    float uu=ustart;
    for(int x=x0;x<x1;x++,uu+=du){
        int tx=(int)uu;
        col[x]=(uu>=0.f && tx>=0 && tx<tw)?tx*4:-1;
    }
    uint32_t color=a.color;
    int ca=color>>24, c0=color&255, c1=(color>>8)&255, c2=(color>>16)&255;
    int untinted=(color==UINT32_MAX);
    for(int y=y0;y<y1;y++,vv+=dv){
        int ty=(int)vv;
        if(!(vv>=0.f && ty>=0 && ty<th))continue;
        const uint8_t *row=tex+4*ty*tw;
        uint8_t *drow=dst+4*640*y;
        if(untinted){
            for(int x=x0;x<x1;x++){
                int o=col[x];
                if(o<0)continue;
                const uint8_t *s=row+o;
                int alpha=s[3];
                if(!alpha)continue;
                uint8_t *d=drow+4*x;
                if(alpha==255){
                    d[0]=s[2]; d[1]=s[1]; d[2]=s[0]; d[3]=255;
                }else{
                    int ia=255-alpha;
                    d[0]=d255(s[2]*alpha+d[0]*ia+127);
                    d[1]=d255(s[1]*alpha+d[1]*ia+127);
                    d[2]=d255(s[0]*alpha+d[2]*ia+127);
                    d[3]=255;
                }
            }
        }else{
            for(int x=x0;x<x1;x++){
                int o=col[x];
                if(o<0)continue;
                const uint8_t *s=row+o;
                int alpha=d255(s[3]*ca);
                if(!alpha)continue;
                uint8_t *d=drow+4*x;
                int s0=d255(s[2]*c0), s1=d255(s[1]*c1), s2=d255(s[0]*c2);
                if(alpha==255){
                    d[0]=s0; d[1]=s1; d[2]=s2; d[3]=255;
                }else{
                    int ia=255-alpha;
                    d[0]=d255(s0*alpha+d[0]*ia+127);
                    d[1]=d255(s1*alpha+d[1]*ia+127);
                    d[2]=d255(s2*alpha+d[2]*ia+127);
                    d[3]=255;
                }
            }
        }
    }
    return 1;
}

// XRGB sheets store coverage in the color and leave alpha at 0. Black stays clear.
EX3_EXPORT void coverAlpha(uint8_t *pixels,int nbytes){
    for(int i=0;i+3<nbytes;i+=4){
        int m=pixels[i];
        if(pixels[i+1]>m)m=pixels[i+1];
        if(pixels[i+2]>m)m=pixels[i+2];
        if(m>pixels[i+3])pixels[i+3]=m;
    }
}
// Battle HUD sheets already carry a real alpha channel. Deriving coverage from
// color there turns the dark chrome transparent and leaves only the radar dots.
// A sheet whose alpha is entirely 0 still has its art in the color, and without
// this the skill-notice panel stays a black rectangle.
EX3_EXPORT int coverIfClear(uint8_t *pixels,int nbytes){
    int color=0;
    for(int i=0;i+3<nbytes;i+=4){
        if(pixels[i+3])return 0;
        if(pixels[i]|pixels[i+1]|pixels[i+2])color=1;
    }
    if(!color)return 0;
    coverAlpha(pixels,nbytes);
    return 1;
}
EX3_EXPORT int hasAnyAlpha(const uint8_t *pixels,int nbytes){
    // Fast probe: returns 1 if any pixel has non-zero alpha OR all pixels are 0 (empty).
    // Returns 0 only when the sheet has color pixels with alpha==0 everywhere (needs coverAlpha).
    int color=0;
    for(int i=0;i+3<nbytes;i+=4){
        if(pixels[i+3])return 1;
        if(pixels[i]|pixels[i+1]|pixels[i+2])color=1;
    }
    return color?0:1;
}
EX3_EXPORT void swapBGRA(uint8_t *pixels,int nbytes){
    for(int i=0;i+3<nbytes;i+=4){
        uint8_t r=pixels[i];
        pixels[i]=pixels[i+2];
        pixels[i+2]=r;
    }
}
// FUN_00414f60 into the BGRA store in FUN_00415060. Kind 0 and 1 are 16-bit
// sources; kind 2 is RGBA. Doing this on the guest walks every pixel.
EX3_EXPORT int blitImage(uint8_t *dst,int dstStride,const uint8_t *src,int srcStride,int w,int h,int kind){
    if(!dst || !src || dstStride<w*4 || w<1 || h<1 || kind<0 || kind>2)return 0;
    int bpp=kind==2?4:2;
    if(srcStride<w*bpp)return 0;
    for(int y=0;y<h;y++){
        const uint8_t *row=src+(size_t)y*srcStride;
        uint8_t *out=dst+(size_t)y*dstStride;
        for(int x=0;x<w;x++){
            unsigned r,g,b,a;
            if(kind==2){ r=row[0]; g=row[1]; b=row[2]; a=row[3]; row+=4; }
            else {
                unsigned p=row[0]|((unsigned)row[1]<<8); row+=2;
                if(kind==0){
                    r=(p&15)<<3; g=((p>>5)&15)<<3; b=((p>>10)&15)<<3; a=(p&0x8000)?255:0;
                } else {
                    r=(uint8_t)((p&255)<<4);
                    g=(uint8_t)(((p>>4)&255)<<4);
                    b=(uint8_t)((p>>8)<<4);
                    a=(uint8_t)((p>>8)&0xf0);
                }
            }
            out[0]=b; out[1]=g; out[2]=r; out[3]=a; out+=4;
        }
    }
    return 1;
}
static inline int inside(float x,float y,float ax,float ay,float dx,float dy,float ex,float ey,float inv,int second){
    float px=x+.5f-ax,py=y+.5f-ay;
    float s=(px*ey-py*ex)*inv,v=(dx*py-dy*px)*inv;
    return !(s<0.f||v<0.f||1.f-s-v<0.f||(second&&v==0.f));
}
static void clip(double k,double b,double *lo,double *hi){
    if(k>1e-12){double x=-b/k;if(x>*lo)*lo=x;}
    else if(k<-1e-12){double x=-b/k;if(x<*hi)*hi=x;}
    else if(b<0)*hi=*lo-1;
}
// Pretransformed triangle strip. Sample BGRA DirectDraw surfaces at pixel centers.
// Each band has a private 8-bit stencil. EX3 compares ref 255 to the
// stored value and uses saturating decrement on type 13 strips.
// FUN_00413720. 2 is additive. 3 and 5 are src + dest*(1-src). 4 is the swap.
static inline int mix(int blend,int dest,int val,int alpha){
    int out=blend==2?dest+d255(val*alpha):blend==4?dest+d255(val*(255-dest)+127):
        blend==3||blend==5?val+d255(dest*(255-val)+127):d255(val*alpha+dest*(255-alpha)+127);
    return out>255?255:out;
}
static inline int stencil(int mode,uint8_t *cell){
    switch(mode){
        case 1: case 2:return 0;
        case 3: case 4:return *cell==255;
        case 5: case 6:return *cell!=255;
        case 9:if(*cell)--*cell;return 1;
        default:return 1;
    }
}
static inline int ztest(int zfunc,float z,float *cell){
    float d=*cell;
    int ok;
    switch(zfunc){
        case 1:ok=0;break;
        case 2:ok=z<d;break;
        case 3:ok=z==d;break;
        case 4:ok=z<=d;break;
        case 5:ok=z>d;break;
        case 6:ok=z!=d;break;
        case 7:ok=z>=d;break;
        default:ok=1;break;
    }
    if(ok)*cell=z;
    return ok;
}
// FUN_00413830 writes min and mag together: 1 is point, 2 is linear.
// D3DTADDRESS_WRAP is 1. Clamp (3) and every other address stay on the edge.
static int wrapIndex(int i,int n){
    int m=i%n;
    if(m<0)m+=n;
    return m;
}
static inline int clampIndex(int i,int n){
    return i<0?0:(i>=n?n-1:i);
}
static inline void sampleTex(const uint8_t *tex,int tw,int th,float u,float v,int wrapU,int wrapV,int linear,uint8_t *out){
    if(!linear){
        int x,y;
        if(wrapU){
            float f=u-(float)floorf(u);
            x=(int)(f*(float)tw);
            if(x>=tw||x<0)x=0;
        }else{
            float t=u*(float)tw;
            x=t<0?0:(t>=(float)(tw-1)?tw-1:(int)t);
        }
        if(wrapV){
            float f=v-(float)floorf(v);
            y=(int)(f*(float)th);
            if(y>=th||y<0)y=0;
        }else{
            float t=v*(float)th;
            y=t<0?0:(t>=(float)(th-1)?th-1:(int)t);
        }
        __builtin_memcpy(out,tex+4*(y*tw+x),4);
        return;
    }
    float x=u*(float)tw-0.5f,y=v*(float)th-0.5f;
    int x0=(int)floorf(x),y0=(int)floorf(y);
    int wx=(int)((x-x0)*256.f+0.5f),wy=(int)((y-y0)*256.f+0.5f);
    if(wx<0)wx=0;else if(wx>256)wx=256;
    if(wy<0)wy=0;else if(wy>256)wy=256;
    int x1=x0+1,y1=y0+1;
    x0=wrapU?wrapIndex(x0,tw):clampIndex(x0,tw);
    x1=wrapU?wrapIndex(x1,tw):clampIndex(x1,tw);
    y0=wrapV?wrapIndex(y0,th):clampIndex(y0,th);
    y1=wrapV?wrapIndex(y1,th):clampIndex(y1,th);
    const uint8_t *r0=tex+4*y0*tw, *r1=tex+4*y1*tw;
    const uint8_t *s00=r0+4*x0,*s10=r0+4*x1,*s01=r1+4*x0,*s11=r1+4*x1;
    int a0=s00[3]+(((s10[3]-s00[3])*wx)>>8);
    int a1=s01[3]+(((s11[3]-s01[3])*wx)>>8);
    int oa=a0+(((a1-a0)*wy)>>8);
    out[3]=(uint8_t)(oa<0?0:(oa>255?255:oa));
    if(!(s00[0]|s10[0]|s01[0]|s11[0]|s00[1]|s10[1]|s01[1]|s11[1]|s00[2]|s10[2]|s01[2]|s11[2])){
        out[0]=out[1]=out[2]=0;
        return;
    }
    for(int c=0;c<3;c++){
        int a=s00[c]+(((s10[c]-s00[c])*wx)>>8);
        int b=s01[c]+(((s11[c]-s01[c])*wx)>>8);
        int o=a+(((b-a)*wy)>>8);
        out[c]=(uint8_t)(o<0?0:(o>255?255:o));
    }
}
static inline void commitPixel(uint8_t *d,const uint8_t *s,uint32_t color,int blend,int alpha){
    int noRgbTint=((color&0x00ffffffu)==0x00ffffffu);
    if(blend==2){
        if(!alpha || !(s[0]|s[1]|s[2]))return;
        if(noRgbTint){
            int o0=d[0]+d255(s[0]*alpha); d[0]=(uint8_t)(o0>255?255:o0);
            int o1=d[1]+d255(s[1]*alpha); d[1]=(uint8_t)(o1>255?255:o1);
            int o2=d[2]+d255(s[2]*alpha); d[2]=(uint8_t)(o2>255?255:o2);
        }else{
            int o0=d[0]+d255(d255(s[0]*(color&255))*alpha); d[0]=(uint8_t)(o0>255?255:o0);
            int o1=d[1]+d255(d255(s[1]*((color>>8)&255))*alpha); d[1]=(uint8_t)(o1>255?255:o1);
            int o2=d[2]+d255(d255(s[2]*((color>>16)&255))*alpha); d[2]=(uint8_t)(o2>255?255:o2);
        }
        d[3]=255;
        return;
    }
    if(blend>=3 && blend<=5){
        if(!(s[0]|s[1]|s[2]))return;
        for(int j=0;j<3;j++){
            int val=noRgbTint?s[j]:d255(s[j]*((color>>(8*j))&255));
            d[j]=mix(blend,d[j],val,alpha);
        }
        d[3]=255;
        return;
    }
    if(alpha==255 && noRgbTint){__builtin_memcpy(d,s,4);d[3]=255;return;}
    int ia=255-alpha;
    if(noRgbTint){
        d[0]=d255(s[0]*alpha+d[0]*ia+127);
        d[1]=d255(s[1]*alpha+d[1]*ia+127);
        d[2]=d255(s[2]*alpha+d[2]*ia+127);
    }else{
        d[0]=d255(d255(s[0]*(color&255))*alpha+d[0]*ia+127);
        d[1]=d255(d255(s[1]*((color>>8)&255))*alpha+d[1]*ia+127);
        d[2]=d255(d255(s[2]*((color>>16)&255))*alpha+d[2]*ia+127);
    }
    d[3]=255;
}
static int withFilter(int w,uint32_t filter){
    // The node stores the mode FUN_00413830 passes. Only 2 selects linear.
    if((filter&255)==2 && w>0)return w|(1<<18);
    return w;
}
static int drawBand(int width,int y0,int y1,uint8_t *dst,const uint8_t *tex,int tw,int th,const Vertex *q,uint8_t *mask,float *zbuf) {
    int pixels=0;
    // Height bits 16..18 are FUN_00413720's blend id. 0 and 1 stay on the
    // exact source-over path. 2 adds. 3 and 5 screen with the source. 4
    // screens the other way. 6 writes nothing.
    // Bit 19 and bits 24..31 are the alpha test (GREATEREQUAL) from a type 0xc node.
    uint32_t packed=(uint32_t)th;
    int test=(packed>>19)&1, ref=(int)(packed>>24), blend=(packed>>16)&7;
    int mode=(packed>>20)&15;
    th=(int)(packed&0xffff);
    // Width bits 16..18 carry the sampler. Bit 16 wraps U, bit 17 wraps V,
    // bit 18 is linear. Bits 19..22 carry D3DRENDERSTATE_ZFUNC when Z is enabled.
    int wrapU=(tw>>16)&1,wrapV=(tw>>17)&1,linear=(tw>>18)&1,zfunc=(tw>>19)&15;
    int samp=wrapU|wrapV|linear;
    tw&=0xffff;
    if(tw<=0 || th<=0)return 0;
    for(int i=0;i<4;i++){
        // UI cells use unnormalized coordinates well past 1. Clamping the sample
        // keeps them on the sheet; rejecting the quad left a black backing.
        if(!(fabsf(q[i].x)<1e6f && fabsf(q[i].y)<1e6f && fabsf(q[i].u)<1e6f && fabsf(q[i].v)<1e6f))return 0;
    }
    // Whole-quad early rejection for invisible fading/black particles (no stencil/Z effect).
    if(!mode && !zfunc){
        uint32_t c0=q[0].color;
        if(c0==q[1].color && c0==q[2].color && c0==q[3].color){
            if(blend<=2 && (c0>>24)==0)return 0;
            if(blend>=2 && blend<=5 && (c0&0x00ffffffu)==0)return 0;
            if(blend==6)return 0;
        }
    }
    // Axis-aligned strips can share texture coordinates across rows, including flips.
    Vertex a0=q[0],end=q[3];
    if(a0.x==q[2].x && a0.y==q[1].y && end.x==q[1].x && end.y==q[2].y &&
       a0.u==q[2].u && a0.v==q[1].v && end.u==q[1].u && end.v==q[2].v &&
       a0.color==q[1].color && a0.x!=end.x && a0.y!=end.y &&
       (!zfunc || (a0.z==q[1].z && a0.z==q[2].z && a0.z==end.z))){
        int l=fmaxf(0,ceilf(fminf(a0.x,end.x)-.5f)),r=fminf(width,ceilf(fmaxf(a0.x,end.x)-.5f));
        int top=fmaxf(y0,ceilf(fminf(a0.y,end.y)-.5f)),bot=fminf(y1,ceilf(fmaxf(a0.y,end.y)-.5f));
        if(l>=r||top>=bot)return 0;
        // Fast path for 1x1 solid color quads (area wipes, dark fades, HUD backings, flashes).
        if(tw==1 && th==1 && blend==6 && mode==9 && !zfunc && mask){
            int ca=d255(tex[3]*(a0.color>>24));
            if(test && ca<ref)return 0;
            for(int y=top;y<bot;y++){
                uint8_t *mr=mask+width*(y-y0);
                for(int x=l;x<r;x++)mr[x]-=(uint8_t)(mr[x]!=0);
            }
            return 0;
        }
        if(tw==1 && th==1 && !mode && !test && !zfunc){
            int ca=d255(tex[3]*(a0.color>>24));
            if(blend==6 || (!ca && blend<=2))return 0;
            int v0=d255(tex[0]*(a0.color&255));
            int v1=d255(tex[1]*((a0.color>>8)&255));
            int v2=d255(tex[2]*((a0.color>>16)&255));
            if(blend>=2 && blend<=5 && !(v0|v1|v2))return 0;
            if(blend<2 && ca==255){
                uint32_t px=(uint32_t)v0|((uint32_t)v1<<8)|((uint32_t)v2<<16)|0xff000000u;
                for(int y=top;y<bot;y++){
                    uint32_t *drow=(uint32_t *)(dst+4*width*y);
                    for(int x=l;x<r;x++)drow[x]=px;
                }
                return (bot-top)*(r-l);
            }
            if(blend<2){
                int ia=255-ca, p0=v0*ca+127, p1=v1*ca+127, p2=v2*ca+127;
                for(int y=top;y<bot;y++){
                    uint8_t *d=dst+4*(width*y+l);
                    for(int x=l;x<r;x++,d+=4){
                        d[0]=d255(p0+d[0]*ia);
                        d[1]=d255(p1+d[1]*ia);
                        d[2]=d255(p2+d[2]*ia);
                        d[3]=255;
                    }
                }
                return (bot-top)*(r-l);
            }
            if(blend==2){
                int a0v=d255(v0*ca), a1v=d255(v1*ca), a2v=d255(v2*ca);
                for(int y=top;y<bot;y++){
                    uint8_t *d=dst+4*(width*y+l);
                    for(int x=l;x<r;x++,d+=4){
                        int o0=d[0]+a0v, o1=d[1]+a1v, o2=d[2]+a2v;
                        d[0]=(uint8_t)(o0>255?255:o0);
                        d[1]=(uint8_t)(o1>255?255:o1);
                        d[2]=(uint8_t)(o2>255?255:o2);
                        d[3]=255;
                    }
                }
                return (bot-top)*(r-l);
            }
        }
        int simple=(!mode && !test && !zfunc);
        uint32_t color=a0.color;
        int ca=color>>24, c0=color&255, c1=(color>>8)&255, c2=(color>>16)&255;
        int untinted=(color==UINT32_MAX);
        int noRgbTint=((color&0x00ffffffu)==0x00ffffffu);
        if(samp){
            float invX=1.f/(end.x-a0.x), invY=1.f/(end.y-a0.y);
            float du=(end.u-a0.u)*invX, dv=(end.v-a0.v)*invY;
            if(!linear){
                int col[width];
                float uu=a0.u+du*(l+.5f-a0.x);
                for(int x=l;x<r;x++,uu+=du){
                    int tx;
                    if(wrapU){float f=uu-floorf(uu);tx=(int)(f*(float)tw);if(tx>=tw||tx<0)tx=0;}
                    else{float t=uu*(float)tw;tx=t<0?0:(t>=(float)(tw-1)?tw-1:(int)t);}
                    col[x]=tx*4;
                }
                int fastUntinted=(simple && blend<2 && untinted);
                float vv=a0.v+dv*(top+.5f-a0.y);
                for(int y=top;y<bot;y++,vv+=dv){
                    int ty;
                    if(wrapV){float f=vv-floorf(vv);ty=(int)(f*(float)th);if(ty>=th||ty<0)ty=0;}
                    else{float t=vv*(float)th;ty=t<0?0:(t>=(float)(th-1)?th-1:(int)t);}
                    const uint8_t *row=tex+4*ty*tw;
                    uint8_t *drow=dst+4*width*y;
                    if(fastUntinted){
                        for(int x=l;x<r;x++){
                            const uint8_t *s=row+col[x];
                            uint8_t a=s[3];
                            if(!a)continue;
                            uint8_t *d=drow+4*x;
                            if(a==255){__builtin_memcpy(d,s,4);}
                            else{
                                int ia=255-a;
                                d[0]=d255(s[0]*a+d[0]*ia+127);
                                d[1]=d255(s[1]*a+d[1]*ia+127);
                                d[2]=d255(s[2]*a+d[2]*ia+127);
                                d[3]=255;
                            }
                            pixels++;
                        }
                    }else{
                        for(int x=l;x<r;x++){
                            const uint8_t *s=row+col[x];
                            int alpha=d255(s[3]*ca);
                            if(test && alpha<ref)continue;
                            if(mode && mask && !stencil(mode,mask+width*(y-y0)+x))continue;
                            if(zfunc && zbuf && !ztest(zfunc,a0.z,zbuf+width*(y-y0)+x))continue;
                            if(blend==6 || (!alpha && blend<=2))continue;
                            commitPixel(drow+4*x,s,color,blend,alpha);
                            pixels++;
                        }
                    }
                }
                return pixels;
            }
            // Linear filtered axis-aligned fast path with precomputed X weights.
            int cx0[width],cx1[width],cwx[width];
            float uu=a0.u+du*(l+.5f-a0.x);
            for(int x=l;x<r;x++,uu+=du){
                float fx=uu*(float)tw-0.5f;
                int x0=(int)floorf(fx);
                int wx=(int)((fx-x0)*256.f+0.5f);
                if(wx<0)wx=0;else if(wx>256)wx=256;
                cx0[x]=(wrapU?wrapIndex(x0,tw):clampIndex(x0,tw))*4;
                cx1[x]=(wrapU?wrapIndex(x0+1,tw):clampIndex(x0+1,tw))*4;
                cwx[x]=wx;
            }
            int skipZeroAlpha=(simple && blend<=2);
            float vv=a0.v+dv*(top+.5f-a0.y);
            for(int y=top;y<bot;y++,vv+=dv){
                float fy=vv*(float)th-0.5f;
                int iy0=(int)floorf(fy);
                int wy=(int)((fy-iy0)*256.f+0.5f);
                if(wy<0)wy=0;else if(wy>256)wy=256;
                const uint8_t *r0=tex+4*(wrapV?wrapIndex(iy0,th):clampIndex(iy0,th))*tw;
                const uint8_t *r1=tex+4*(wrapV?wrapIndex(iy0+1,th):clampIndex(iy0+1,th))*tw;
                uint8_t *drow=dst+4*width*y;
                if(skipZeroAlpha){
                    for(int x=l;x<r;x++){
                        int o0=cx0[x],o1=cx1[x];
                        const uint8_t *s00=r0+o0,*s10=r0+o1,*s01=r1+o0,*s11=r1+o1;
                        if(!(s00[3]|s10[3]|s01[3]|s11[3]))continue;
                        int wx=cwx[x];
                        int a0v=s00[3]+(((s10[3]-s00[3])*wx+128)>>8);
                        int a1v=s01[3]+(((s11[3]-s01[3])*wx+128)>>8);
                        int sa=a0v+(((a1v-a0v)*wy+128)>>8);
                        if(sa<=0)continue;
                        if(sa>255)sa=255;
                        int alpha=untinted?sa:d255(sa*ca);
                        if(!alpha)continue;
                        if(blend==2 && !(s00[0]|s10[0]|s01[0]|s11[0]|s00[1]|s10[1]|s01[1]|s11[1]|s00[2]|s10[2]|s01[2]|s11[2]))continue;
                        uint8_t filtered[4];
                        for(int c=0;c<3;c++){
                            int topv=s00[c]+(((s10[c]-s00[c])*wx+128)>>8);
                            int botv=s01[c]+(((s11[c]-s01[c])*wx+128)>>8);
                            int ov=topv+(((botv-topv)*wy+128)>>8);
                            filtered[c]=(uint8_t)(ov<0?0:(ov>255?255:ov));
                        }
                        filtered[3]=(uint8_t)sa;
                        commitPixel(drow+4*x,filtered,color,blend,alpha);
                        pixels++;
                    }
                }else{
                    for(int x=l;x<r;x++){
                        int o0=cx0[x],o1=cx1[x],wx=cwx[x];
                        const uint8_t *s00=r0+o0,*s10=r0+o1,*s01=r1+o0,*s11=r1+o1;
                        int a0v=s00[3]+(((s10[3]-s00[3])*wx+128)>>8);
                        int a1v=s01[3]+(((s11[3]-s01[3])*wx+128)>>8);
                        int sa=a0v+(((a1v-a0v)*wy+128)>>8);
                        if(sa<0)sa=0;else if(sa>255)sa=255;
                        int alpha=untinted?sa:d255(sa*ca);
                        if(test && alpha<ref)continue;
                        if(mode && mask && !stencil(mode,mask+width*(y-y0)+x))continue;
                        if(zfunc && zbuf && !ztest(zfunc,a0.z,zbuf+width*(y-y0)+x))continue;
                        if(blend==6 || (!alpha && blend<=2))continue;
                        uint8_t filtered[4];
                        for(int c=0;c<3;c++){
                            int topv=s00[c]+(((s10[c]-s00[c])*wx+128)>>8);
                            int botv=s01[c]+(((s11[c]-s01[c])*wx+128)>>8);
                            int ov=topv+(((botv-topv)*wy+128)>>8);
                            filtered[c]=(uint8_t)(ov<0?0:(ov>255?255:ov));
                        }
                        filtered[3]=(uint8_t)sa;
                        commitPixel(drow+4*x,filtered,color,blend,alpha);
                        pixels++;
                    }
                }
            }
            return pixels;
        }
        int col[width];
        float du=(end.u-a0.u)/(end.x-a0.x), dv=(end.v-a0.v)/(end.y-a0.y);
        float uu=a0.u+du*(l+.5f-a0.x);
        for(int x=l;x<r;x++,uu+=du){
            float t=(float)tw*uu;
            col[x]=(t<0?0:(t>=(float)(tw-1)?tw-1:(int)t))*4;
        }
        float vv=a0.v+dv*(top+.5f-a0.y);
        if(simple && blend<2 && untinted){
            int prev_ty=-1, prev_state=0;
            uint32_t *prev_drow32=NULL;
            size_t rowBytes=(size_t)(r-l)*4;
            for(int y=top;y<bot;y++,vv+=dv){
                float t=(float)th*vv;
                int ty=t<0?0:(t>=(float)(th-1)?th-1:(int)t);
                uint32_t *drow32=(uint32_t *)(dst+4*width*y);
                if(ty==prev_ty){
                    if(prev_state==1)continue;
                    if(prev_state==2){
                        __builtin_memcpy(drow32+l,prev_drow32+l,rowBytes);
                        pixels=1;
                        continue;
                    }
                }
                const uint8_t *row=tex+4*ty*tw;
                int any_drawn=0, all_opaque=1;
                for(int x=l;x<r;x++){
                    const uint8_t *s=row+col[x];
                    uint32_t px; __builtin_memcpy(&px,s,4);
                    uint32_t a=px>>24;
                    if(!a){all_opaque=0;continue;}
                    any_drawn=1;
                    if(a==255){drow32[x]=px;}
                    else{
                        all_opaque=0;
                        uint8_t *d=(uint8_t *)(drow32+x);
                        int ia=255-(int)a;
                        d[0]=d255(s[0]*(int)a+d[0]*ia+127);
                        d[1]=d255(s[1]*(int)a+d[1]*ia+127);
                        d[2]=d255(s[2]*(int)a+d[2]*ia+127);
                        d[3]=255;
                    }
                }
                if(any_drawn)pixels=1;
                prev_ty=ty;
                prev_drow32=drow32;
                prev_state=!any_drawn?1:(all_opaque?2:0);
            }
            return pixels;
        }
        if(simple && blend==2){
            for(int y=top;y<bot;y++,vv+=dv){
                float t=(float)th*vv;
                int ty=t<0?0:(t>=(float)(th-1)?th-1:(int)t);
                const uint8_t *row=tex+4*ty*tw;
                uint8_t *drow=dst+4*width*y;
                if(noRgbTint){
                    for(int x=l;x<r;x++){
                        const uint8_t *s=row+col[x];
                        uint32_t px; __builtin_memcpy(&px,s,4);
                        if(!(px&0xff000000u) || !(px&0x00ffffffu))continue;
                        int a=untinted?(int)(px>>24):d255((int)(px>>24)*ca);
                        if(!a)continue;
                        uint8_t *d=drow+4*x;
                        int o0=d[0]+d255(s[0]*a); d[0]=(uint8_t)(o0>255?255:o0);
                        int o1=d[1]+d255(s[1]*a); d[1]=(uint8_t)(o1>255?255:o1);
                        int o2=d[2]+d255(s[2]*a); d[2]=(uint8_t)(o2>255?255:o2);
                        d[3]=255;
                        pixels++;
                    }
                }else{
                    for(int x=l;x<r;x++){
                        const uint8_t *s=row+col[x];
                        uint32_t px; __builtin_memcpy(&px,s,4);
                        if(!(px&0xff000000u) || !(px&0x00ffffffu))continue;
                        int a=d255((int)(px>>24)*ca);
                        if(!a)continue;
                        uint8_t *d=drow+4*x;
                        int o0=d[0]+d255(d255(s[0]*c0)*a); d[0]=(uint8_t)(o0>255?255:o0);
                        int o1=d[1]+d255(d255(s[1]*c1)*a); d[1]=(uint8_t)(o1>255?255:o1);
                        int o2=d[2]+d255(d255(s[2]*c2)*a); d[2]=(uint8_t)(o2>255?255:o2);
                        d[3]=255;
                        pixels++;
                    }
                }
            }
            return pixels;
        }
        if(simple && blend<2){
            for(int y=top;y<bot;y++,vv+=dv){
                float t=(float)th*vv;
                int ty=t<0?0:(t>=(float)(th-1)?th-1:(int)t);
                const uint8_t *row=tex+4*ty*tw;
                uint8_t *drow=dst+4*width*y;
                if(noRgbTint){
                    for(int x=l;x<r;x++){
                        const uint8_t *s=row+col[x];
                        uint8_t sa=s[3];
                        if(!sa)continue;
                        int alpha=d255(sa*ca);
                        if(!alpha)continue;
                        int ia=255-alpha;
                        uint8_t *d=drow+4*x;
                        d[0]=d255(s[0]*alpha+d[0]*ia+127);
                        d[1]=d255(s[1]*alpha+d[1]*ia+127);
                        d[2]=d255(s[2]*alpha+d[2]*ia+127);
                        d[3]=255;
                        pixels++;
                    }
                }else{
                    for(int x=l;x<r;x++){
                        const uint8_t *s=row+col[x];
                        uint8_t sa=s[3];
                        if(!sa)continue;
                        int alpha=d255(sa*ca);
                        if(!alpha)continue;
                        int ia=255-alpha;
                        uint8_t *d=drow+4*x;
                        d[0]=d255(d255(s[0]*c0)*alpha+d[0]*ia+127);
                        d[1]=d255(d255(s[1]*c1)*alpha+d[1]*ia+127);
                        d[2]=d255(d255(s[2]*c2)*alpha+d[2]*ia+127);
                        d[3]=255;
                        pixels++;
                    }
                }
            }
            return pixels;
        }
        if(!test && !zfunc && (mode==3 || mode==4) && blend<2 && mask){
            for(int y=top;y<bot;y++,vv+=dv){
                float t=(float)th*vv;
                int ty=t<0?0:(t>=(float)(th-1)?th-1:(int)t);
                const uint8_t *row=tex+4*ty*tw;
                uint8_t *drow=dst+4*width*y;
                const uint8_t *mr=mask+width*(y-y0);
                if(untinted){
                    for(int x=l;x<r;x++){
                        if(mr[x]!=255)continue;
                        const uint8_t *s=row+col[x];
                        uint32_t px; __builtin_memcpy(&px,s,4);
                        uint32_t a=px>>24;
                        if(!a)continue;
                        uint8_t *d=drow+4*x;
                        if(a==255){__builtin_memcpy(d,&px,4);}
                        else{
                            int ia=255-(int)a;
                            d[0]=d255(s[0]*(int)a+d[0]*ia+127);
                            d[1]=d255(s[1]*(int)a+d[1]*ia+127);
                            d[2]=d255(s[2]*(int)a+d[2]*ia+127);
                            d[3]=255;
                        }
                        pixels=1;
                    }
                }else if(noRgbTint){
                    for(int x=l;x<r;x++){
                        if(mr[x]!=255)continue;
                        const uint8_t *s=row+col[x];
                        uint8_t sa=s[3];
                        if(!sa)continue;
                        int alpha=d255(sa*ca);
                        if(!alpha)continue;
                        int ia=255-alpha;
                        uint8_t *d=drow+4*x;
                        d[0]=d255(s[0]*alpha+d[0]*ia+127);
                        d[1]=d255(s[1]*alpha+d[1]*ia+127);
                        d[2]=d255(s[2]*alpha+d[2]*ia+127);
                        d[3]=255;
                        pixels=1;
                    }
                }else{
                    for(int x=l;x<r;x++){
                        if(mr[x]!=255)continue;
                        const uint8_t *s=row+col[x];
                        uint8_t sa=s[3];
                        if(!sa)continue;
                        int alpha=d255(sa*ca);
                        if(!alpha)continue;
                        int ia=255-alpha;
                        uint8_t *d=drow+4*x;
                        d[0]=d255(d255(s[0]*c0)*alpha+d[0]*ia+127);
                        d[1]=d255(d255(s[1]*c1)*alpha+d[1]*ia+127);
                        d[2]=d255(d255(s[2]*c2)*alpha+d[2]*ia+127);
                        d[3]=255;
                        pixels=1;
                    }
                }
            }
            return pixels;
        }
        for(int y=top;y<bot;y++,vv+=dv){
            float t=(float)th*vv;
            int ty=t<0?0:(t>=(float)(th-1)?th-1:(int)t);
            const uint8_t *row=tex+4*ty*tw;
            uint8_t *drow=dst+4*width*y;
            for(int x=l;x<r;x++){
                const uint8_t *s=row+col[x];
                int alpha=d255(s[3]*ca);
                if(test && alpha<ref)continue;
                if(mode && mask && !stencil(mode,mask+width*(y-y0)+x))continue;
                if(zfunc && zbuf && !ztest(zfunc,a0.z,zbuf+width*(y-y0)+x))continue;
                if(blend==6 || (!alpha && blend<=2))continue;
                commitPixel(drow+4*x,s,color,blend,alpha);
                pixels++;
            }
        }
        return pixels;
    }
    int simple=(!mode && !test && !zfunc);
    int fastLinClamp=(simple && samp && linear && !wrapU && !wrapV && blend<=2);
    for(int t=0;t<2;t++){
        Vertex a=q[t],b=q[t+1],c=q[t+2];
        float dx=b.x-a.x,dy=b.y-a.y,ex=c.x-a.x,ey=c.y-a.y;
        float det=dx*ey-ex*dy;
        if(fabsf(det)<0.00001f)continue;
        int l=fmaxf(0,floorf(fminf(a.x,fminf(b.x,c.x)))),r=fminf(width,ceilf(fmaxf(a.x,fmaxf(b.x,c.x))));
        int top=fmaxf(y0,floorf(fminf(a.y,fminf(b.y,c.y)))),bottom=fminf(y1,ceilf(fmaxf(a.y,fmaxf(b.y,c.y))));
        if(l>=r||top>=bottom)continue;
        double inv=1.0/det;
        float invf=1.f/det;
        float ds=ey*invf,dv=-dy*invf;
        float bu=b.u-a.u, cu=c.u-a.u, bv=b.v-a.v, cv=c.v-a.v;
        float bz=b.z-a.z, cz=c.z-a.z;
        float du=ds*bu+dv*cu, dv_s=ds*bv+dv*cv;
        float dz=ds*bz+dv*cz;
        float ftw=(float)tw, fth=(float)th;
        float dut=du*ftw, dvt=dv_s*fth;
        uint32_t tint=a.color;
        int ca=tint>>24, c0=tint&255, c1=(tint>>8)&255, c2=(tint>>16)&255;
        int untinted=(tint==UINT32_MAX);
        int noRgbTint=((tint&0x00ffffffu)==0x00ffffffu);
        for(int y=top;y<bottom;y++){
            double py=y+.5-a.y,px0=.5-a.x;
            double sk=ey*inv,sb=(px0*ey-py*ex)*inv;
            double vk=-dy*inv,vb=(dx*py-dy*px0)*inv;
            double lo=l,hi=r;
            clip(sk,sb,&lo,&hi);
            clip(vk,vb,&lo,&hi);
            clip(-(sk+vk),1-sb-vb,&lo,&hi);
            int x0=(int)ceil(lo),x1=(int)floor(hi-1e-9)+1;
            if(x0<l)x0=l;
            if(x1>r)x1=r;
            while(x0<x1 && !inside(x0,y,a.x,a.y,dx,dy,ex,ey,invf,t))x0++;
            while(x0<x1 && !inside(x1-1,y,a.x,a.y,dx,dy,ex,ey,invf,t))x1--;
            while(x0>l && inside(x0-1,y,a.x,a.y,dx,dy,ex,ey,invf,t))x0--;
            while(x1<r && inside(x1,y,a.x,a.y,dx,dy,ex,ey,invf,t))x1++;
            if(x0>=x1)continue;
            float s=((x0+.5f-a.x)*ey-(y+.5f-a.y)*ex)*invf;
            float v=(dx*(y+.5f-a.y)-dy*(x0+.5f-a.x))*invf;
            float uu=a.u+s*bu+v*cu;
            float vv=a.v+s*bv+v*cv;
            uint8_t *drow=dst+4*y*width;
            if(simple && !samp && blend<2){
                float ut=uu*ftw, vt=vv*fth;
                float twm=(float)(tw-1), thm=(float)(th-1);
                int span=x1-x0;
                float ut1=ut+dut*(float)(span-1), vt1=vt+dvt*(float)(span-1);
                int inRange=(ut>=0.f && ut1>=0.f && ut<twm && ut1<twm && vt>=0.f && vt1>=0.f && vt<thm && vt1<thm);
                if(inRange){
                    int32_t ufx=(int32_t)(ut*65536.f), vfx=(int32_t)(vt*65536.f);
                    int32_t dufx=(int32_t)(dut*65536.f), dvfx=(int32_t)(dvt*65536.f);
                    if(untinted){
                        for(int x=x0;x<x1;x++,ufx+=dufx,vfx+=dvfx){
                            const uint8_t *src=tex+4*((vfx>>16)*tw+(ufx>>16));
                            uint32_t px; __builtin_memcpy(&px,src,4);
                            uint32_t al=px>>24;
                            if(!al)continue;
                            uint8_t *d=drow+4*x;
                            if(al==255){__builtin_memcpy(d,&px,4);}
                            else{
                                int ia=255-(int)al;
                                d[0]=d255(src[0]*(int)al+d[0]*ia+127);
                                d[1]=d255(src[1]*(int)al+d[1]*ia+127);
                                d[2]=d255(src[2]*(int)al+d[2]*ia+127);
                                d[3]=255;
                            }
                            pixels++;
                        }
                    }else if(noRgbTint){
                        for(int x=x0;x<x1;x++,ufx+=dufx,vfx+=dvfx){
                            const uint8_t *src=tex+4*((vfx>>16)*tw+(ufx>>16));
                            uint8_t sa=src[3];
                            if(!sa)continue;
                            int alpha=d255(sa*ca);
                            if(!alpha)continue;
                            int ia=255-alpha;
                            uint8_t *d=drow+4*x;
                            d[0]=d255(src[0]*alpha+d[0]*ia+127);
                            d[1]=d255(src[1]*alpha+d[1]*ia+127);
                            d[2]=d255(src[2]*alpha+d[2]*ia+127);
                            d[3]=255;
                            pixels++;
                        }
                    }else{
                        for(int x=x0;x<x1;x++,ufx+=dufx,vfx+=dvfx){
                            const uint8_t *src=tex+4*((vfx>>16)*tw+(ufx>>16));
                            uint8_t sa=src[3];
                            if(!sa)continue;
                            int alpha=d255(sa*ca);
                            if(!alpha)continue;
                            int ia=255-alpha;
                            uint8_t *d=drow+4*x;
                            d[0]=d255(d255(src[0]*c0)*alpha+d[0]*ia+127);
                            d[1]=d255(d255(src[1]*c1)*alpha+d[1]*ia+127);
                            d[2]=d255(d255(src[2]*c2)*alpha+d[2]*ia+127);
                            d[3]=255;
                            pixels++;
                        }
                    }
                }else if(untinted){
                    for(int x=x0;x<x1;x++,ut+=dut,vt+=dvt){
                        int tx=(int)(ut<0.f?0.f:(ut>twm?twm:ut));
                        int ty=(int)(vt<0.f?0.f:(vt>thm?thm:vt));
                        const uint8_t *src=tex+4*(ty*tw+tx);
                        uint32_t px; __builtin_memcpy(&px,src,4);
                        uint32_t al=px>>24;
                        if(!al)continue;
                        uint8_t *d=drow+4*x;
                        if(al==255){__builtin_memcpy(d,&px,4);}
                        else{
                            int ia=255-(int)al;
                            d[0]=d255(src[0]*(int)al+d[0]*ia+127);
                            d[1]=d255(src[1]*(int)al+d[1]*ia+127);
                            d[2]=d255(src[2]*(int)al+d[2]*ia+127);
                            d[3]=255;
                        }
                        pixels++;
                    }
                }else if(noRgbTint){
                    for(int x=x0;x<x1;x++,ut+=dut,vt+=dvt){
                        int tx=(int)(ut<0.f?0.f:(ut>twm?twm:ut));
                        int ty=(int)(vt<0.f?0.f:(vt>thm?thm:vt));
                        const uint8_t *src=tex+4*(ty*tw+tx);
                        if(!src[3])continue;
                        int alpha=d255(src[3]*ca);
                        if(!alpha)continue;
                        int ia=255-alpha;
                        uint8_t *d=drow+4*x;
                        d[0]=d255(src[0]*alpha+d[0]*ia+127);
                        d[1]=d255(src[1]*alpha+d[1]*ia+127);
                        d[2]=d255(src[2]*alpha+d[2]*ia+127);
                        d[3]=255;
                        pixels++;
                    }
                }else{
                    for(int x=x0;x<x1;x++,ut+=dut,vt+=dvt){
                        int tx=(int)(ut<0.f?0.f:(ut>twm?twm:ut));
                        int ty=(int)(vt<0.f?0.f:(vt>thm?thm:vt));
                        const uint8_t *src=tex+4*(ty*tw+tx);
                        if(!src[3])continue;
                        int alpha=d255(src[3]*ca);
                        if(!alpha)continue;
                        int ia=255-alpha;
                        uint8_t *d=drow+4*x;
                        d[0]=d255(d255(src[0]*c0)*alpha+d[0]*ia+127);
                        d[1]=d255(d255(src[1]*c1)*alpha+d[1]*ia+127);
                        d[2]=d255(d255(src[2]*c2)*alpha+d[2]*ia+127);
                        d[3]=255;
                        pixels++;
                    }
                }
            }else if(simple && !samp && blend==2){
                float ut=uu*ftw, vt=vv*fth;
                float twm=(float)(tw-1), thm=(float)(th-1);
                int span=x1-x0;
                float ut1=ut+dut*(float)(span-1), vt1=vt+dvt*(float)(span-1);
                int inRange=(ut>=0.f && ut1>=0.f && ut<twm && ut1<twm && vt>=0.f && vt1>=0.f && vt<thm && vt1<thm);
                if(inRange){
                    int32_t ufx=(int32_t)(ut*65536.f), vfx=(int32_t)(vt*65536.f);
                    int32_t dufx=(int32_t)(dut*65536.f), dvfx=(int32_t)(dvt*65536.f);
                    if(noRgbTint){
                        for(int x=x0;x<x1;x++,ufx+=dufx,vfx+=dvfx){
                            const uint8_t *src=tex+4*((vfx>>16)*tw+(ufx>>16));
                            uint32_t px; __builtin_memcpy(&px,src,4);
                            if(!(px&0xff000000u) || !(px&0x00ffffffu))continue;
                            int al=untinted?(int)(px>>24):d255((int)(px>>24)*ca);
                            if(!al)continue;
                            uint8_t *d=drow+4*x;
                            int o0=d[0]+d255(src[0]*al); d[0]=(uint8_t)(o0>255?255:o0);
                            int o1=d[1]+d255(src[1]*al); d[1]=(uint8_t)(o1>255?255:o1);
                            int o2=d[2]+d255(src[2]*al); d[2]=(uint8_t)(o2>255?255:o2);
                            d[3]=255;
                            pixels++;
                        }
                    }else{
                        for(int x=x0;x<x1;x++,ufx+=dufx,vfx+=dvfx){
                            const uint8_t *src=tex+4*((vfx>>16)*tw+(ufx>>16));
                            uint32_t px; __builtin_memcpy(&px,src,4);
                            if(!(px&0xff000000u) || !(px&0x00ffffffu))continue;
                            int al=d255((int)(px>>24)*ca);
                            if(!al)continue;
                            uint8_t *d=drow+4*x;
                            int o0=d[0]+d255(d255(src[0]*c0)*al); d[0]=(uint8_t)(o0>255?255:o0);
                            int o1=d[1]+d255(d255(src[1]*c1)*al); d[1]=(uint8_t)(o1>255?255:o1);
                            int o2=d[2]+d255(d255(src[2]*c2)*al); d[2]=(uint8_t)(o2>255?255:o2);
                            d[3]=255;
                            pixels++;
                        }
                    }
                }else if(noRgbTint){
                    for(int x=x0;x<x1;x++,ut+=dut,vt+=dvt){
                        int tx=(int)(ut<0.f?0.f:(ut>twm?twm:ut));
                        int ty=(int)(vt<0.f?0.f:(vt>thm?thm:vt));
                        const uint8_t *src=tex+4*(ty*tw+tx);
                        uint32_t px; __builtin_memcpy(&px,src,4);
                        if(!(px&0xff000000u) || !(px&0x00ffffffu))continue;
                        int al=untinted?(int)(px>>24):d255((int)(px>>24)*ca);
                        if(!al)continue;
                        uint8_t *d=drow+4*x;
                        int o0=d[0]+d255(src[0]*al); d[0]=(uint8_t)(o0>255?255:o0);
                        int o1=d[1]+d255(src[1]*al); d[1]=(uint8_t)(o1>255?255:o1);
                        int o2=d[2]+d255(src[2]*al); d[2]=(uint8_t)(o2>255?255:o2);
                        d[3]=255;
                        pixels++;
                    }
                }else{
                    for(int x=x0;x<x1;x++,ut+=dut,vt+=dvt){
                        int tx=(int)(ut<0.f?0.f:(ut>twm?twm:ut));
                        int ty=(int)(vt<0.f?0.f:(vt>thm?thm:vt));
                        const uint8_t *src=tex+4*(ty*tw+tx);
                        uint32_t px; __builtin_memcpy(&px,src,4);
                        if(!(px&0xff000000u) || !(px&0x00ffffffu))continue;
                        int al=d255((int)(px>>24)*ca);
                        if(!al)continue;
                        uint8_t *d=drow+4*x;
                        int o0=d[0]+d255(d255(src[0]*c0)*al); d[0]=(uint8_t)(o0>255?255:o0);
                        int o1=d[1]+d255(d255(src[1]*c1)*al); d[1]=(uint8_t)(o1>255?255:o1);
                        int o2=d[2]+d255(d255(src[2]*c2)*al); d[2]=(uint8_t)(o2>255?255:o2);
                        d[3]=255;
                        pixels++;
                    }
                }
            }else if(simple && !samp && (blend==3 || blend==5)){
                float ut=uu*ftw, vt=vv*fth;
                float twm=(float)(tw-1), thm=(float)(th-1);
                for(int x=x0;x<x1;x++,ut+=dut,vt+=dvt){
                    int tx=(int)(ut<0.f?0.f:(ut>twm?twm:ut));
                    int ty=(int)(vt<0.f?0.f:(vt>thm?thm:vt));
                    const uint8_t *src=tex+4*(ty*tw+tx);
                    uint32_t px; __builtin_memcpy(&px,src,4);
                    if(!(px&0x00ffffffu))continue;
                    uint8_t *d=drow+4*x;
                    int v0=noRgbTint?src[0]:d255(src[0]*c0);
                    int v1=noRgbTint?src[1]:d255(src[1]*c1);
                    int v2=noRgbTint?src[2]:d255(src[2]*c2);
                    int o0=v0+d255(d[0]*(255-v0)+127); d[0]=(uint8_t)(o0>255?255:o0);
                    int o1=v1+d255(d[1]*(255-v1)+127); d[1]=(uint8_t)(o1>255?255:o1);
                    int o2=v2+d255(d[2]*(255-v2)+127); d[2]=(uint8_t)(o2>255?255:o2);
                    d[3]=255;
                    pixels++;
                }
            }else if(fastLinClamp){
                float ut=uu*ftw-0.5f, vt=vv*fth-0.5f;
                int tw1=tw-1, th1=th-1, stride4=tw*4;
                for(int x=x0;x<x1;x++,ut+=dut,vt+=dvt){
                    int ix0=(int)floorf(ut), iy0=(int)floorf(vt);
                    const uint8_t *s00,*s10,*s01,*s11;
                    if((unsigned)ix0<(unsigned)tw1 && (unsigned)iy0<(unsigned)th1){
                        s00=tex+4*(iy0*tw+ix0);
                        s10=s00+4;
                        s01=s00+stride4;
                        s11=s01+4;
                        uint64_t p0,p1;
                        __builtin_memcpy(&p0,s00,8);
                        __builtin_memcpy(&p1,s01,8);
                        if(!((p0|p1)&0xff000000ff000000ULL))continue;
                        if(blend==2 && !((p0|p1)&0x00ffffff00ffffffULL))continue;
                    }else{
                        int cx0v=ix0<0?0:(ix0>tw1?tw1:ix0);
                        int ix1=(ix0+1)<0?0:((ix0+1)>tw1?tw1:(ix0+1));
                        int cy0v=iy0<0?0:(iy0>th1?th1:iy0);
                        int iy1=(iy0+1)<0?0:((iy0+1)>th1?th1:(iy0+1));
                        const uint8_t *r0=tex+cy0v*stride4, *r1=tex+iy1*stride4;
                        s00=r0+4*cx0v; s10=r0+4*ix1; s01=r1+4*cx0v; s11=r1+4*ix1;
                        if(!(s00[3]|s10[3]|s01[3]|s11[3]))continue;
                        if(blend==2 && !(s00[0]|s10[0]|s01[0]|s11[0]|s00[1]|s10[1]|s01[1]|s11[1]|s00[2]|s10[2]|s01[2]|s11[2]))continue;
                    }
                    int wx=(int)((ut-ix0)*256.f+0.5f), wy=(int)((vt-iy0)*256.f+0.5f);
                    if(wx<0)wx=0;else if(wx>256)wx=256;
                    if(wy<0)wy=0;else if(wy>256)wy=256;
                    int a0v=s00[3]+(((s10[3]-s00[3])*wx)>>8);
                    int a1v=s01[3]+(((s11[3]-s01[3])*wx)>>8);
                    int sa=a0v+(((a1v-a0v)*wy)>>8);
                    if(sa<=0)continue;
                    if(sa>255)sa=255;
                    int al=untinted?sa:d255(sa*ca);
                    if(!al)continue;
                    uint8_t filtered[4];
                    for(int ch=0;ch<3;ch++){
                        int tv=s00[ch]+(((s10[ch]-s00[ch])*wx)>>8);
                        int bv2=s01[ch]+(((s11[ch]-s01[ch])*wx)>>8);
                        int ov=tv+(((bv2-tv)*wy)>>8);
                        filtered[ch]=(uint8_t)(ov<0?0:(ov>255?255:ov));
                    }
                    filtered[3]=(uint8_t)sa;
                    commitPixel(drow+4*x,filtered,tint,blend,al);
                    pixels++;
                }
            }else if((mode==3 || mode==4) && !test && !zfunc && !samp && blend<2 && mask){
                const uint8_t *mr=mask+width*(y-y0);
                float ut=uu*ftw, vt=vv*fth;
                float twm=(float)(tw-1), thm=(float)(th-1);
                int span=x1-x0;
                float ut1=ut+dut*(float)(span-1), vt1=vt+dvt*(float)(span-1);
                int inRange=(ut>=0.f && ut1>=0.f && ut<twm && ut1<twm && vt>=0.f && vt1>=0.f && vt<thm && vt1<thm);
                if(inRange){
                    int32_t ufx=(int32_t)(ut*65536.f), vfx=(int32_t)(vt*65536.f);
                    int32_t dufx=(int32_t)(dut*65536.f), dvfx=(int32_t)(dvt*65536.f);
                    if(untinted){
                        for(int x=x0;x<x1;x++,ufx+=dufx,vfx+=dvfx){
                            if(mr[x]!=255)continue;
                            const uint8_t *src=tex+4*((vfx>>16)*tw+(ufx>>16));
                            uint32_t px; __builtin_memcpy(&px,src,4);
                            uint32_t al=px>>24;
                            if(!al)continue;
                            uint8_t *d=drow+4*x;
                            if(al==255){__builtin_memcpy(d,&px,4);}
                            else{
                                int ia=255-(int)al;
                                d[0]=d255(src[0]*(int)al+d[0]*ia+127);
                                d[1]=d255(src[1]*(int)al+d[1]*ia+127);
                                d[2]=d255(src[2]*(int)al+d[2]*ia+127);
                                d[3]=255;
                            }
                            pixels=1;
                        }
                    }else if(noRgbTint){
                        for(int x=x0;x<x1;x++,ufx+=dufx,vfx+=dvfx){
                            if(mr[x]!=255)continue;
                            const uint8_t *src=tex+4*((vfx>>16)*tw+(ufx>>16));
                            uint8_t sa=src[3];
                            if(!sa)continue;
                            int alpha=d255(sa*ca);
                            if(!alpha)continue;
                            int ia=255-alpha;
                            uint8_t *d=drow+4*x;
                            d[0]=d255(src[0]*alpha+d[0]*ia+127);
                            d[1]=d255(src[1]*alpha+d[1]*ia+127);
                            d[2]=d255(src[2]*alpha+d[2]*ia+127);
                            d[3]=255;
                            pixels=1;
                        }
                    }else{
                        for(int x=x0;x<x1;x++,ufx+=dufx,vfx+=dvfx){
                            if(mr[x]!=255)continue;
                            const uint8_t *src=tex+4*((vfx>>16)*tw+(ufx>>16));
                            uint8_t sa=src[3];
                            if(!sa)continue;
                            int alpha=d255(sa*ca);
                            if(!alpha)continue;
                            int ia=255-alpha;
                            uint8_t *d=drow+4*x;
                            d[0]=d255(d255(src[0]*c0)*alpha+d[0]*ia+127);
                            d[1]=d255(d255(src[1]*c1)*alpha+d[1]*ia+127);
                            d[2]=d255(d255(src[2]*c2)*alpha+d[2]*ia+127);
                            d[3]=255;
                            pixels=1;
                        }
                    }
                }else{
                    for(int x=x0;x<x1;x++,ut+=dut,vt+=dvt){
                        if(mr[x]!=255)continue;
                        int tx=(int)(ut<0.f?0.f:(ut>twm?twm:ut));
                        int ty=(int)(vt<0.f?0.f:(vt>thm?thm:vt));
                        const uint8_t *src=tex+4*(ty*tw+tx);
                        uint8_t sa=src[3];
                        if(!sa)continue;
                        int alpha=untinted?(int)sa:d255(sa*ca);
                        if(!alpha)continue;
                        commitPixel(drow+4*x,src,tint,blend,alpha);
                        pixels=1;
                    }
                }
            }else if(zfunc==2 && !mode && !samp && blend<2 && zbuf){
                float *zrow=zbuf+width*(y-y0);
                float zz=a.z+s*bz+v*cz;
                float ut=uu*ftw, vt=vv*fth;
                float twm=(float)(tw-1), thm=(float)(th-1);
                int span=x1-x0;
                float ut1=ut+dut*(float)(span-1), vt1=vt+dvt*(float)(span-1);
                int inRange=(ut>=0.f && ut1>=0.f && ut<twm && ut1<twm && vt>=0.f && vt1>=0.f && vt<thm && vt1<thm);
                int blackTint=((tint&0x00ffffffu)==0);
                if(inRange){
                    int32_t ufx=(int32_t)(ut*65536.f), vfx=(int32_t)(vt*65536.f);
                    int32_t dufx=(int32_t)(dut*65536.f), dvfx=(int32_t)(dvt*65536.f);
                    if(blackTint){
                        for(int x=x0;x<x1;x++,ufx+=dufx,vfx+=dvfx,zz+=dz){
                            const uint8_t *src=tex+4*((vfx>>16)*tw+(ufx>>16));
                            uint8_t sa=src[3];
                            if(!sa)continue;
                            int alpha=d255(sa*ca);
                            if((test && alpha<ref) || !alpha)continue;
                            if(!(zz<zrow[x]))continue;
                            zrow[x]=zz;
                            int ia=255-alpha;
                            uint8_t *d=drow+4*x;
                            d[0]=d255(d[0]*ia+127);
                            d[1]=d255(d[1]*ia+127);
                            d[2]=d255(d[2]*ia+127);
                            d[3]=255;
                            pixels=1;
                        }
                    }else{
                        for(int x=x0;x<x1;x++,ufx+=dufx,vfx+=dvfx,zz+=dz){
                            const uint8_t *src=tex+4*((vfx>>16)*tw+(ufx>>16));
                            uint8_t sa=src[3];
                            if(!sa)continue;
                            int alpha=untinted?(int)sa:d255(sa*ca);
                            if((test && alpha<ref) || !alpha)continue;
                            if(!(zz<zrow[x]))continue;
                            zrow[x]=zz;
                            commitPixel(drow+4*x,src,tint,blend,alpha);
                            pixels=1;
                        }
                    }
                }else{
                    for(int x=x0;x<x1;x++,ut+=dut,vt+=dvt,zz+=dz){
                        int tx=(int)(ut<0.f?0.f:(ut>twm?twm:ut));
                        int ty=(int)(vt<0.f?0.f:(vt>thm?thm:vt));
                        const uint8_t *src=tex+4*(ty*tw+tx);
                        uint8_t sa=src[3];
                        if(!sa)continue;
                        int alpha=untinted?(int)sa:d255(sa*ca);
                        if((test && alpha<ref) || !alpha)continue;
                        if(!(zz<zrow[x]))continue;
                        zrow[x]=zz;
                        commitPixel(drow+4*x,src,tint,blend,alpha);
                        pixels=1;
                    }
                }
            }else{
                float zz=a.z+s*bz+v*cz;
                for(int x=x0;x<x1;x++,uu+=du,vv+=dv_s,zz+=dz){
                    uint8_t filtered[4];
                    const uint8_t *src;
                    if(samp){
                        sampleTex(tex,tw,th,uu,vv,wrapU,wrapV,linear,filtered);
                        src=filtered;
                    }else{
                        float ut=uu*ftw, vt=vv*fth;
                        int tx=ut<0.f?0:(ut>=(float)(tw-1)?tw-1:(int)ut);
                        int ty=vt<0.f?0:(vt>=(float)(th-1)?th-1:(int)vt);
                        src=tex+4*(ty*tw+tx);
                    }
                    int alpha=d255(src[3]*ca);
                    if(test && alpha<ref)continue;
                    if(mode && mask && !stencil(mode,mask+width*(y-y0)+x))continue;
                    if(zfunc && zbuf && !ztest(zfunc,zz,zbuf+width*(y-y0)+x))continue;
                    if(blend==6 || (!alpha && blend<=2))continue;
                    commitPixel(drow+4*x,src,tint,blend,alpha);
                    pixels++;
                }
            }
        }
    }
    return pixels;
}

#ifdef __APPLE__
#include <dispatch/dispatch.h>
#elif !defined(_WIN32)
#include <pthread.h>
#include <stdatomic.h>
#endif
typedef struct {const uint8_t *tex; int w,h; Vertex q[4];} Strip;
typedef struct {uint8_t b0,b1;} BandRange;
typedef struct {uint8_t *dst; const Strip *items; const BandRange *ranges; int n; int counts[32]; int scale; int clear;} Frame;
// Each worker owns disjoint scanlines. Preserve the game's compositing order.
static int lineBand(int width,const Strip *s,int y0,int bandH,int sh,uint8_t *dst,uint8_t *mask){
    Vertex a=s->q[0],b=s->q[1];
    if(!(fabsf(a.x)<1e6 && fabsf(b.x)<1e6 && fabsf(a.y)<1e6 && fabsf(b.y)<1e6))return 0;
    double dx=b.x-a.x,dy=b.y-a.y;
    int steps=(int)ceil(fmax(fabs(dx),fabs(dy)));
    double lo=0,hi=1;
    clip(dx,a.x+.5,&lo,&hi);clip(-dx,width-.5-a.x,&lo,&hi);
    clip(dy,a.y-y0+.5,&lo,&hi);clip(-dy,y0+(double)bandH-.5-a.y,&lo,&hi);
    if(hi<lo)return 0;
    unsigned flags=(unsigned)sh,mode=(flags>>20)&15,blend=(flags>>16)&7;
    int wrote=0;
    for(int k=ceil(lo*steps);k<=hi*steps;k++){
        double t=steps?(double)k/steps:0;
        int x=floor(a.x+dx*t+.5),y=floor(a.y+dy*t+.5);
        if(x<0||x>=width||y<y0||y>=y0+bandH)continue;
        int alpha=(a.color>>24)*(1-t)+(b.color>>24)*t+.5;
        if((flags&(1<<19)) && alpha<(int)(flags>>24))continue;
        if(mode && !stencil(mode,mask+(y-y0)*width+x))continue;
        if(blend==6)continue;
        uint8_t *d=dst+4*(y*width+x);
        for(int j=0;j<3;j++){
            int val=((a.color>>(8*j))&255)*(1-t)+((b.color>>(8*j))&255)*t+.5;
            d[j]=mix(blend,d[j],val,alpha);
        }
        d[3]=255;wrote=1;
    }
    return wrote;
}
static float g_zbuf[32][1280*30];
static void clearZBand(float *zb,int n){
    for(int i=0;i<n;i++)zb[i]=1.0f;
}
static void paint(void *context,size_t idx){
    Frame *f=context;
    int count=0;
    int scale=f->scale;
    int width=640*scale;
    int bandH=(scale==2)?30:60;
    int band0=(int)(idx*(size_t)bandH);
    int bandPx=width*bandH;
    if(f->clear){
        memset(f->dst+(size_t)band0*(size_t)width*4,0,(size_t)bandPx*4);
    }
    uint8_t mask[1280*30];
    // 0: logically all 255 (uninitialized), 1: memset(255) & uniform, 2: modified by mode 9.
    int maskState=0;
    float *zb=g_zbuf[idx];int zState=0;
    const BandRange *ranges=f->ranges;
    float uband0=scale==2?band0*0.5f:(float)band0, uband1=scale==2?(band0+bandH)*0.5f:(float)(band0+bandH);
    for(int j=0;j<f->n;j++){
        if(ranges){
            uint8_t rb0=ranges[j].b0;
            if((uint8_t)idx<rb0 || (uint8_t)idx>ranges[j].b1)continue;
        }
        const Strip *s=f->items+j;
        if(s->w==-1){if(maskState==2)maskState=0;continue;}
        if(s->w==-2){zState=0;continue;}
        int sh=s->h;
        int smode=(sh>>20)&15;
        if(smode){
            if(maskState<2){
                if(smode==1 || smode==2 || smode==5 || smode==6)continue;
                if(smode==9){
                    if(maskState==0)memset(mask,255,(size_t)bandPx);
                    maskState=2;
                }else{
                    // All stencil cells in this band are 255: EQUAL(3/4) and default always pass.
                    sh&=~(15<<20);
                }
            }
        }
        if(!zState && s->w>0 && ((s->w>>19)&15)){clearZBand(zb,bandPx);zState=1;}
        if(s->w==0){
            if(!ranges){
                float top=fminf(s->q[0].y,s->q[1].y), bot=fmaxf(s->q[0].y,s->q[1].y);
                if(bot<uband0||top>=uband1)continue;
            }
            Strip scaled;
            if(scale==2){
                scaled=*s;
                scaled.q[0].x*=2.f; scaled.q[0].y*=2.f;
                scaled.q[1].x*=2.f; scaled.q[1].y*=2.f;
                s=&scaled;
            }
            count+=lineBand(width,s,band0,bandH,sh,f->dst,mask);
            continue;
        }
        if(!ranges){
            float q0y=s->q[0].y, q1y=s->q[1].y, q2y=s->q[2].y, q3y=s->q[3].y;
            float top=fminf(fminf(q0y,q1y),fminf(q2y,q3y));
            float bot=fmaxf(fmaxf(q0y,q1y),fmaxf(q2y,q3y));
            if(bot<uband0||top>=uband1)continue;
        }
        Strip scaled;
        if(scale==2){
            scaled=*s;
            scaled.q[0].x*=2.f; scaled.q[0].y*=2.f;
            scaled.q[1].x*=2.f; scaled.q[1].y*=2.f;
            scaled.q[2].x*=2.f; scaled.q[2].y*=2.f;
            scaled.q[3].x*=2.f; scaled.q[3].y*=2.f;
            s=&scaled;
        }
        count+=drawBand(width,band0,band0+bandH,f->dst,s->tex,s->w,sh,s->q,mask,zb)>0;
    }
    f->counts[idx]=count;
}
typedef struct { const uint8_t *tex; int w,h; uint32_t key; } Tex;
static uint32_t word(const uint8_t *p){ uint32_t v; __builtin_memcpy(&v,p,4); return v; }
static uint16_t half(const uint8_t *p){ uint16_t v; __builtin_memcpy(&v,p,2); return v; }
static float f32(const uint8_t *p){ float v; __builtin_memcpy(&v,p,4); return v; }
static const uint8_t whitePx[4]={255,255,255,255};
static const Tex *findTex(const Tex *tex,int n,uint32_t key){
    int lo=0,hi=n;
    while(lo<hi){ int mid=(lo+hi)>>1; if(tex[mid].key<key)lo=mid+1; else hi=mid; }
    return lo<n && tex[lo].key==key ? tex+lo : 0;
}
static void putVert(Vertex *v,const uint8_t *row,int x,int y,int color,int spec,int u,int vv){
    v->x=f32(row+x); v->y=f32(row+y); v->z=0; v->w=1;
    v->color=word(row+color); v->spec=word(row+spec);
    v->u=half(row+u)/256.f; v->v=half(row+vv)/256.f;
}
// Type 1 is one triangle. Type 2 is a four-vertex strip whose positions are
// not stored in the type 3 layout. A missing texture becomes vertex color.
static int packH(int h,int mode,int test,int ref){
    uint32_t packed=(uint32_t)h|((uint32_t)(mode&7)<<16);
    if(test)packed|=1u<<19|((uint32_t)(ref&255)<<24);
    return (int)packed;
}
static int emitStrip(const uint8_t *row,uint32_t type,const Tex *tex,int ntex,Strip *out,int test,int ref){
    uint32_t key=0;
    if(type==6){
        *out=(Strip){.h=packH(1,word(row+56)&7,test,ref)};
        for(int j=0;j<2;j++){
            out->q[j]=(Vertex){.x=f32(row+12+j*12),.y=f32(row+16+j*12),.color=word(row+36+j*4),.spec=word(row+44+j*4)};
        }
        return 1;
    }
    if(type==1){
        key=word(row+0x58);
        putVert(out->q+0,row,0x0c,0x10,0x3c,0x48,0x18,0x1a);
        putVert(out->q+1,row,0x1c,0x20,0x40,0x4c,0x28,0x2a);
        putVert(out->q+2,row,0x2c,0x30,0x44,0x50,0x38,0x3a);
        out->q[3]=out->q[2];
    } else if(type==2){
        key=word(row+0x78);
        putVert(out->q+0,row,0x0c,0x10,0x4c,0x5c,0x18,0x1a);
        putVert(out->q+1,row,0x1c,0x20,0x50,0x60,0x28,0x2a);
        putVert(out->q+2,row,0x2c,0x30,0x54,0x64,0x38,0x3a);
        putVert(out->q+3,row,0x3c,0x40,0x58,0x68,0x48,0x4a);
    } else return 0;
    const Tex *found=key?findTex(tex,ntex,key):0;
    int mode=(type==1?word(row+0x5c):word(row+0x70))&7;
    uint32_t filter=type==1?word(row+0x60):word(row+0x74);
    if(found){ out->tex=found->tex; out->w=withFilter(found->w,filter); out->h=packH(found->h,mode,test,ref); }
    else {
        out->tex=whitePx; out->w=withFilter(1,filter); out->h=packH(1,mode,test,ref);
        for(int i=0;i<4;i++){ out->q[i].u=0; out->q[i].v=0; }
    }
    return 1;
}
int drawBatch(uint8_t *dst,const Strip *items,int n);
static int inPool(uint32_t p,uint32_t base,int bytes,int stride){
    return bytes>=stride && p>=base && p-base<=(uint32_t)bytes-stride;
}
// Walk EX3's draw list once. Layer heads, triangle nodes, type 2 strips and
// the textured quad pool are followed in the copied pages. Stopping at the
// first other shape used to drop every layer after it. The 256 layer heads
// are hops, not pool nodes: a budget of pool sizes plus 64 died in the
// chain and never reached the battle HUD or the area fade.
EX3_EXPORT int buildBatch(const uint8_t *quads,uint32_t quadBase,int quadBytes,
               const uint8_t *heads,uint32_t headBase,int headBytes,
               const uint8_t *tris,uint32_t triBase,int triBytes,
               const uint8_t *quad2,uint32_t quad2Base,int quad2Bytes,
               const uint8_t *state,uint32_t stateBase,int stateBytes,
               const uint8_t *toggle,uint32_t toggleBase,int toggleBytes,
               uint32_t start,const Tex *tex,int ntex,Strip *out,int maxOut){
    uint32_t p=start;
    int count=0,steps=0,test=0,ref=0,enabled=0,comparison=3;
    int z_en=0,z_group=-1,z_func=4;
    // Layer-head hops are not pool nodes. A budget of the pool sizes plus a
    // short pad stopped before the battle HUD and the area wipe on a busy part.
    int limit=(quadBytes/268)+(triBytes/100)+(quad2Bytes/252)+(stateBytes/36)+(toggleBytes/24)+8192;
    while(p && steps++<limit && count<maxOut){
        if(p>=headBase && headBytes>=4 && p<=headBase+(uint32_t)headBytes-4){
            p=word(heads+(p-headBase));
            continue;
        }
        if(inPool(p,stateBase,stateBytes,36)){
            const uint8_t *row=state+(p-stateBase);
            if(word(row+8)==0xc){
                int32_t ze=(int32_t)word(row+0x0c);
                if(ze>=0 && ze!=z_en){
                    if(ze){
                        int32_t zg=(int32_t)word(row+0x10);
                        if(zg!=z_group){
                            z_group=zg;
                            out[count++]=(Strip){.w=-2};
                        }
                    }
                    z_en=ze;
                }
                if(word(row+0x14)==1){
                    int zf=(int)(word(row+0x18)&15);
                    if(zf>=1 && zf<=8)z_func=zf;
                }
                if(word(row+0x1c)==0){test=0;ref=0;}
                else {test=1;ref=word(row+0x20)&255;}
            }
            p=word(row);
            continue;
        }
        if(inPool(p,toggleBase,toggleBytes,24)){
            const uint8_t *cmd=toggle+(p-toggleBase);
            int on=word(cmd+12)!=0;
            if(word(cmd+8)==14 && on!=enabled){
                enabled=on;
                unsigned flags=word(cmd+20);
                if(on && (flags&2))comparison=word(cmd+16)&7;
                if(on && (flags&1))out[count++]=(Strip){.w=-1};
            }
            p=word(cmd);
            continue;
        }
        const uint8_t *row=0; int stride=0; uint32_t type=0;
        if(inPool(p,triBase,triBytes,100)){ row=tris+(p-triBase); stride=100; type=1; }
        else if(inPool(p,quad2Base,quad2Bytes,252)){ row=quad2+(p-quad2Base); stride=252; type=2; }
        else if(inPool(p,quadBase,quadBytes,268)){ row=quads+(p-quadBase); stride=268; }
        else break;
        uint32_t next=word(row), actual=word(row+8);
        int before=count;
        if(actual==6){count+=emitStrip(row,6,tex,ntex,out+count,test,ref);}
        else if(stride==268){
            if((actual==3 || actual==13) && count<maxOut){
                // Key 0 is an untextured vertex-color quad (the area wipe and
                // the skill-notice backing). A missing sheet used to drop it.
                uint32_t key=word(row+256);
                const Tex *found=key?findTex(tex,ntex,key):0;
                if(found || !key){
                    Strip *s=out+count++;
                    uint32_t filter=word(row+0x108);
                    if(found){ s->tex=found->tex; s->w=withFilter(found->w,filter); s->h=packH(found->h,word(row+0x104)&7,test,ref); }
                    else { s->tex=whitePx; s->w=withFilter(1,filter); s->h=packH(1,word(row+0x104)&7,test,ref); }
                    __builtin_memcpy(s->q,row+128,128);
                }
            }
        } else if(actual==type && emitStrip(row,type,tex,ntex,out+count,test,ref)) count++;
        if((enabled || actual==13) && count>before)out[before].h|=(actual==13?9:comparison)<<20;
        if(z_en && count>before && out[before].w>0)out[before].w|=(z_func&15)<<19;
        p=next;
    }
    return count;
}
EX3_EXPORT int paintNode(uint8_t *dst,const uint8_t *node,int nodeBytes,const uint8_t *tex,int tw,int th){
    if(!node || nodeBytes<64)return 0;
    uint32_t type=word(node+8);
    if((type==1 && nodeBytes<100)||(type==2 && nodeBytes<252))return 0;
    Tex one; const Tex *table=0; int n=0;
    if(type!=6 && tex && tw>0 && th>0){
        one.tex=tex; one.w=tw; one.h=th;
        one.key=type==1?word(node+0x58):word(node+0x78);
        table=&one; n=1;
    }
    Strip strip;
    if(!emitStrip(node,type,table,n,&strip,0,0))return 0;
    return drawBatch(dst,&strip,1);
}
#ifdef _WIN32
static volatile LONG g_win_next_band;
static int g_win_nbands;
static Frame *g_win_frame;
static PTP_WORK g_win_works[31];
static int g_win_workers = 0;
static int g_win_pool_ready = 0;
static void CALLBACK winPaint(PTP_CALLBACK_INSTANCE inst, PVOID ctx, PTP_WORK work) {
    (void)inst; (void)ctx; (void)work;
    Frame *f = g_win_frame;
    int nb = g_win_nbands;
    for (;;) {
        LONG idx = InterlockedIncrement(&g_win_next_band) - 1;
        if (idx >= nb) break;
        paint(f, (size_t)idx);
    }
}
#elif !defined(__APPLE__)
#define POSIX_WORKERS 4
static pthread_mutex_t g_pool_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_pool_cv = PTHREAD_COND_INITIALIZER;
static pthread_cond_t g_pool_done = PTHREAD_COND_INITIALIZER;
static int g_pool_ready = 0;
static unsigned g_pool_gen = 0;
static Frame *g_pool_frame = NULL;
static int g_pool_nbands = 0;
static atomic_int g_pool_next;
static atomic_int g_pool_rem;
static void *posixWorker(void *arg) {
    (void)arg;
    unsigned seen = 0;
    for (;;) {
        pthread_mutex_lock(&g_pool_mu);
        while (g_pool_gen == seen) pthread_cond_wait(&g_pool_cv, &g_pool_mu);
        seen = g_pool_gen;
        Frame *f = g_pool_frame;
        int nb = g_pool_nbands;
        pthread_mutex_unlock(&g_pool_mu);
        for (;;) {
            int idx = atomic_fetch_add(&g_pool_next, 1);
            if (idx >= nb) break;
            paint(f, (size_t)idx);
        }
        if (atomic_fetch_sub(&g_pool_rem, 1) == 1) {
            pthread_mutex_lock(&g_pool_mu);
            pthread_cond_signal(&g_pool_done);
            pthread_mutex_unlock(&g_pool_mu);
        }
    }
    return NULL;
}
#endif
static BandRange g_ranges[8192];
static int drawScaled(uint8_t *dst,const Strip *items,int n,int scale,int clear){
    prepare();
    int nbands=(scale==2)?32:8;
    const BandRange *ranges=NULL;
    if(n>0 && n<=8192){
        float invH=(scale==2)?(1.f/15.f):(1.f/60.f);
        int maxB=nbands-1;
        for(int j=0;j<n;j++){
            const Strip *s=items+j;
            if(s->w<0){g_ranges[j]=(BandRange){0,(uint8_t)maxB};continue;}
            float top,bot;
            if(s->w==0){
                top=fminf(s->q[0].y,s->q[1].y);
                bot=fmaxf(s->q[0].y,s->q[1].y);
            }else{
                float y0=s->q[0].y,y1=s->q[1].y,y2=s->q[2].y,y3=s->q[3].y;
                top=fminf(fminf(y0,y1),fminf(y2,y3));
                bot=fmaxf(fmaxf(y0,y1),fmaxf(y2,y3));
            }
            if(bot<0.f || top>=480.f){g_ranges[j]=(BandRange){255,0};continue;}
            int b0=(int)(top*invH); if(b0<0)b0=0; else if(b0>maxB)b0=maxB;
            int b1=(int)(bot*invH); if(b1<0)b1=0; else if(b1>maxB)b1=maxB;
            g_ranges[j]=(BandRange){(uint8_t)b0,(uint8_t)b1};
        }
        ranges=g_ranges;
    }
    Frame f={dst,items,ranges,n,{0},scale,clear};
#ifdef _WIN32
    if(!g_win_pool_ready){
        SYSTEM_INFO si; GetSystemInfo(&si);
        int ncpu=(int)si.dwNumberOfProcessors;
        g_win_workers=ncpu>1?(ncpu-1):0;
        if(g_win_workers>31)g_win_workers=31;
        for(int i=0;i<g_win_workers;i++){
            g_win_works[i]=CreateThreadpoolWork(winPaint,NULL,NULL);
        }
        g_win_pool_ready=1;
    }
    g_win_frame=&f;
    g_win_nbands=nbands;
    InterlockedExchange(&g_win_next_band,0);
    int nw=g_win_workers<(nbands-1)?g_win_workers:(nbands-1);
    for(int i=0;i<nw;i++){
        if(g_win_works[i]) SubmitThreadpoolWork(g_win_works[i]);
    }
    for(;;){
        LONG idx=InterlockedIncrement(&g_win_next_band)-1;
        if(idx>=nbands)break;
        paint(&f,(size_t)idx);
    }
    for(int i=0;i<nw;i++){
        if(g_win_works[i]) WaitForThreadpoolWorkCallbacks(g_win_works[i],FALSE);
    }
#elif defined(__APPLE__)
    dispatch_apply_f(nbands,dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE,0),&f,paint);
#else
    if(!g_pool_ready){
        for(int i=0;i<POSIX_WORKERS;i++){
            pthread_t th;
            if(pthread_create(&th,NULL,posixWorker,NULL)==0) pthread_detach(th);
        }
        g_pool_ready=1;
    }
    atomic_store(&g_pool_next,0);
    atomic_store(&g_pool_rem,POSIX_WORKERS);
    pthread_mutex_lock(&g_pool_mu);
    g_pool_frame=&f;
    g_pool_nbands=nbands;
    g_pool_gen++;
    pthread_cond_broadcast(&g_pool_cv);
    pthread_mutex_unlock(&g_pool_mu);
    for(;;){
        int idx=atomic_fetch_add(&g_pool_next,1);
        if(idx>=nbands)break;
        paint(&f,(size_t)idx);
    }
    pthread_mutex_lock(&g_pool_mu);
    while(atomic_load(&g_pool_rem)>0) pthread_cond_wait(&g_pool_done,&g_pool_mu);
    pthread_mutex_unlock(&g_pool_mu);
#endif
    int total=0;
    for(int i=0;i<nbands;i++)total+=f.counts[i];
    return total;
}
EX3_EXPORT int drawBatch(uint8_t *dst,const Strip *items,int n){return drawScaled(dst,items,n,1,0);}
EX3_EXPORT int drawBatchHD(uint8_t *dst,const Strip *items,int n){return drawScaled(dst,items,n,2,0);}
EX3_EXPORT int drawBatchClear(uint8_t *dst,const Strip *items,int n){return drawScaled(dst,items,n,1,1);}
EX3_EXPORT int drawBatchHDClear(uint8_t *dst,const Strip *items,int n){return drawScaled(dst,items,n,2,1);}
