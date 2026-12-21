#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p work/lan60
bash online/build-motion.sh
bash online/build-mapped.sh
python3 - <<'PY'
from pathlib import Path
s=Path('outputs/Native Source/EX3Window.m').read_text()
display=Path('outputs/Native Source/EX3DisplayHD.h').read_text()
assert display.count('[cb presentDrawable:target];')==1
display=display.replace('[cb presentDrawable:target];', """
    if(scheduleOnline){
        // Serial presenter queue. Target the next 120 Hz slot even when
        // consecutive CPU frames finish at slightly different offsets.
        static double due;
        double now=CACurrentMediaTime();
        due+=1.0/120;
        if(due<now-.003 || due>now+.009)due=now+.0035;
        [cb presentDrawable:target atTime:due];
    }else [cb presentDrawable:target];""")
s=s.replace('#include "EX3DisplayHD.h"', 'static bool scheduleOnline; void scheduleOnlineFrames(void){scheduleOnline=true;}\n'+display)
for key,sub in [('if(muted)memset(out,0,(size_t)frames*2);','pushPCM(out,frames);'),('void presentSized(const void *pixels,int scale) {','pushImage(pixels,scale);')]:
 assert s.count(key)==1
 s=s.replace(key,key+sub if key.endswith('{') else sub+key)
s=s.replace('static atomic_bool muted;', 'static atomic_bool muted,localSilence;')
s=s.replace('if(!muted)ensureMixer();','localSilence=getenv("EX3_TEST_MUTE")!=NULL; ensureMixer();')
s=s.replace('if(muted)memset(out,0,(size_t)frames*2);','if(muted||localSilence)memset(out,0,(size_t)frames*2);')
s=s.replace('if(silenceRequested())muted=YES;','if(getenv("EX3_MUTE"))muted=YES;')
s=s.replace('if(muted)return 0;', 'if(muted||silenceRequested())return 0;')
s=s.replace('guestKey(e.keyCode,e.type==NSEventTypeKeyDown);', """
            if(e.keyCode==34 && (e.modifierFlags&NSEventModifierFlagCommand)){
                if(e.type==NSEventTypeKeyDown && !e.isARepeat)inviteLAN(NULL);
                continue;
            }
            if(handleChatKey(e,&keys,&done,naming))continue;
            guestKey(e.keyCode,e.type==NSEventTypeKeyDown);""")
assert s.count('[NSApp updateWindows];')==1
s=s.replace('[NSApp updateWindows];', '[NSApp updateWindows];\n    updateChatOverlay(screenLayer,window.backingScaleFactor);')
Path('work/lan60/window.m').write_text('#include <capture.h>\n#include "invite.h"\n#include "chat.h"\n'+s)
PY
clang -Ionline -I"outputs/Native Source" -arch arm64 -O3 -fobjc-arc -framework Cocoa -framework AudioToolbox -framework GameController -framework Metal -framework QuartzCore -dynamiclib work/lan60/window.m -o work/lan60/ex3window.next.dylib
mv -f work/lan60/ex3window.next.dylib work/lan60/ex3window.dylib
