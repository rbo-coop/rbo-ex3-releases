// clang -O2 -Ionline online/tests/capture.c -o work/rider60/capture-test
#include "capture.h"
#include <assert.h>
#include <stdio.h>
static uint32_t input[640*480],output[640*480];
int main(void){
    struct timespec start,end;
    clock_gettime(CLOCK_MONOTONIC,&start);
    assert(freshImage(output,0)==0);
    clock_gettime(CLOCK_MONOTONIC,&end);
    assert(end.tv_sec-start.tv_sec+(end.tv_nsec-start.tv_nsec)*1e-9 > .05);
    for(unsigned i=1;i<=6;i++){
        input[0]=input[640*480-1]=i;
        pushImage(input,1);
        if(i==1)assert(freshImage(output,0)==1 && output[0]==1);
        if(i==3){
            assert(freshImage(output,1)==2 && output[0]==2);
            assert(freshImage(output,2)==3 && output[0]==3);
        }
    }
    assert(freshImage(output,3)==6 && output[640*480-1]==6);
    assert(nextImage(output)==6 && output[0]==6);
    static uint32_t hd[1280*960],decoded[1280*960];
    unsigned scale;
    hd[0]=0xffffffff;hd[1280*960-1]=0x11223344;
    pushImage(hd,2);
    pushImage(input,1);
    assert(freshFrame(output,decoded,6,&scale)==7 && scale==2);
    assert(!memcmp(hd,decoded,sizeof hd));
    assert(freshFrame(output,decoded,7,&scale)==8 && scale==1 && output[0]==6);
    pushImage(hd,2);
    assert(nextImage(output)==9 && output[0]==0x40404040);
    puts("PASS one delayed frame and resync after longer stalls");
}
