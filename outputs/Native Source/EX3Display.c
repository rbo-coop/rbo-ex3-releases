// EX3 startup display request policy. Host callback owns surface setup and
// cleanup after a rejected mode. Width and height are logical game pixels.
#include <stdint.h>
#include <stdbool.h>
typedef struct {
    uint32_t width, height, depth, cooperativeFlags, surfaceFlags;
    bool doubled;
} DisplayRequest;
typedef bool (*TryDisplay)(void *, DisplayRequest);
bool ex3RequestDisplay(uint32_t flags, uint32_t options, uint32_t width,
                       uint32_t height, uint32_t depth, TryDisplay attempt, void *host) {
    bool full = (flags & 1) != 0;
    bool zeroDepth = (flags & 0x10000000) != 0;
    DisplayRequest d = {width,height,zeroDepth ? 0 : depth,full ? 17u : 8u,
                        (full ? 2u : 1u) | (options & 4),false};
    if (attempt(host,d)) return true;
    if (zeroDepth || width!=320 || height!=240) return false;
    d.width=640; d.height=480; d.doubled=true;
    d.surfaceFlags=(d.surfaceFlags^2u)|1u;
    return attempt(host,d);
}
#ifdef TEST_DISPLAY
#include <assert.h>
typedef struct {DisplayRequest requests[2];unsigned calls,accept;} Probe;
static bool test(void *ctx,DisplayRequest d){
    Probe *p=ctx;assert(p->calls<2);p->requests[p->calls++]=d;return p->calls==p->accept;
}
int main(void){
    Probe a={.accept=2}, b={.accept=1}, c={0}, d={0};
    assert(ex3RequestDisplay(1,4,320,240,16,test,&a));
    assert(a.requests[0].cooperativeFlags==17 && a.requests[1].doubled && a.requests[1].width==640 && a.requests[1].height==480 && a.requests[1].surfaceFlags==5);
    assert(ex3RequestDisplay(0,0,640,480,32,test,&b) && b.requests[0].cooperativeFlags==8);
    assert(!ex3RequestDisplay(0x10000000,0,320,240,16,test,&c) && c.calls==1 && c.requests[0].depth==0);
    assert(!ex3RequestDisplay(1,0,640,480,16,test,&d) && d.calls==1);
}
#endif
