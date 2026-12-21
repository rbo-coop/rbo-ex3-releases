"""Play the supplied EX3 opening through the same video and audio paths as battle."""
import ctypes
import io
from pathlib import Path
import time
import wave
import av

MOVIE = (Path(__file__).resolve().parents[1] /
         'outputs/Ragnarok Battle Offline.app/Contents/Resources/Game/DATA/Movie/opening.mpg')

def soundtrack(path):
    # Decode only the audio up front. Video stays streamed, one frame at a time.
    buf = io.BytesIO()
    resample = av.AudioResampler(format='s16', layout='mono', rate=22050)
    with av.open(str(path)) as source, wave.open(buf, 'wb') as wav:
        wav.setparams((1,2,22050,0,'NONE','not compressed'))
        for frame in source.decode(audio=0):
            for block in resample.resample(frame):
                wav.writeframesraw(bytes(block.planes[0])[:block.samples*2])
        for block in resample.resample(None):
            wav.writeframesraw(bytes(block.planes[0])[:block.samples*2])
    return buf.getvalue()

def play(window, path=MOVIE, clock=time.monotonic, sleep=time.sleep):
    window.caption(b'EX3 opening   |   Z, X, Return or Esc to skip')
    def poll():
        bits=window.pollKeys()
        if bits<0:raise SystemExit
        if bits&0x40000:return 0
        return bits&0x10030
    armed=not poll()
    started=False
    count=0
    try:
        sound=soundtrack(path)
        with av.open(str(path)) as source:
            video=source.streams.video[0]
            for frame in source.decode(video=0):
                if not count:
                    origin=frame.pts
                    started=window.playCue(-1,sound,len(sound),0)==1
                    if not started:print('Opening audio unavailable')
                    start=clock()
                due=start+float((frame.pts-origin)*video.time_base)
                while True:
                    key=poll()
                    if not key:armed=True
                    elif armed:
                        if started:window.stopCue(-1);started=False
                        while poll():sleep(.008)
                        print('Opening skipped',count)
                        return count
                    remaining=due-clock()
                    if remaining<=0:break
                    sleep(min(.008,remaining))
                if count and clock()-due>.05:continue
                picture=frame.reformat(width=640,height=480,format='bgra')
                plane=picture.planes[0]
                if plane.line_size!=2560:raise ValueError('unexpected opening frame stride')
                window.present(ctypes.c_void_p(plane.buffer_ptr))
                count+=1
        print('Opening complete',count)
    except (OSError,ValueError,av.error.FFmpegError) as error:
        print('Opening unavailable, continuing to title',error)
    finally:
        if started:window.stopCue(-1)
    return count
