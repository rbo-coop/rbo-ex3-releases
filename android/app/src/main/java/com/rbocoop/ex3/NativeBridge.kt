package com.rbocoop.ex3

import android.view.Surface

object NativeBridge {
    init {
        System.loadLibrary("ex3window")
    }

    external fun nativeSetSurface(surface: Surface?)
    external fun nativeClearSurface()
    external fun nativeSetTouchMask(mask: Int)
    external fun nativeSetGamepadMask(mask: Int)
    external fun nativePulseKey(bit: Int)
    external fun nativeTriggerDoubleDir(dirBit: Int, holdWhilePressed: Int)
    external fun nativeReleaseDoubleHold()
    external fun nativeIsInBattle(): Boolean
    external fun nativePushNameChar(ch: Int)
    external fun nativeIsTypingName(): Boolean
    external fun nativeSetFillMode(fill: Int)
    external fun nativeGetFillMode(): Int
    external fun nativeSetQuality(quality: Int)
    external fun nativeGetQuality(): Int
    external fun nativeGetFps(): Int
    external fun nativeGetToast(): String
    external fun nativeSetAudioMuted(muted: Int)
    external fun nativeRequestClose()
    external fun nativeResetClose()
}
