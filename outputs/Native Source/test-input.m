#import "EX3Window.m"
#include <assert.h>
static void tapKey(unsigned short code){
    for(int i=0;i<2;i++){
        NSEvent *event=[NSEvent keyEventWithType:i?NSEventTypeKeyUp:NSEventTypeKeyDown
            location:NSZeroPoint modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime
            windowNumber:window.windowNumber context:nil characters:@"c"
            charactersIgnoringModifiers:@"c" isARepeat:NO keyCode:code];
        [NSApp postEvent:event atStart:NO];
    }
}
int main(void){
 @autoreleasepool {
    setenv("EX3_TEST_MUTE","1",1);
    openWindow();
    for(int i=0;i<200&&!window.keyWindow;i++){
        pollKeys();[NSThread sleepForTimeInterval:.01];
    }
    assert(window.keyWindow);
    assert(displayHD && battleScale()==2);
    tapKey(18);pollKeys();assert(quality==0 && battleScale()==1);
    tapKey(21);pollKeys();assert(quality==1 && battleScale()==1);
    tapKey(23);pollKeys();assert(quality==2 && battleScale()==2);
    nameEntry(1);tapKey(18);pollKeys();assert(quality==2);nameEntry(0);
    puts("PASS: Metal, three display modes, no switching during name entry");
    tapKey(8);tapKey(16);tapKey(75);
    assert(pollKeys()&64);
    assert(guestPulse[0]==64&&guestPulse[1]==64);
    assert(!(pollKeys()&64)&&!guestPulse[0]&&!guestPulse[1]);
    puts("PASS: short guard taps survive one event drain for all three keyboards and release");
 }
}
