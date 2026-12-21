package com.rbocoop.ex3

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.DashPathEffect
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.util.AttributeSet
import android.view.MotionEvent
import android.view.View
import kotlin.math.atan2
import kotlin.math.hypot

/**
 * Customizable multi-touch landscape virtual gamepad overlay for RBO EX3.
 *
 * Bit layout matches EX3WindowWin.c / EX3Window.m / EX3WindowAndroid.c:
 *   1=Right, 2=Left, 4=Up, 8=Down,
 *   16=Z (Attack/Confirm), 32=X (Skill/Back), 64=C (Guard/UI), 128=V (Evade/Guide),
 *   256=A (Pause), 512=S (Skill 1), 1024=D (Skill 2), 2048=F (Skill 3), 0x10000=Esc.
 */
class VirtualPadView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null
) : View(context, attrs) {

    enum class MovePadType(val prefId: Int, val label: String) {
        CROSS_DPAD(0, "Cross D-Pad"),
        FIXED_STICK(1, "Fixed Stick"),
        FLOATING_STICK(2, "Floating Stick");

        companion object {
            fun fromPref(id: Int): MovePadType = entries.firstOrNull { it.prefId == id } ?: FLOATING_STICK
        }
    }

    interface Listener {
        fun onToggleFill()
        fun onOpenPadSettings()
    }

    var listener: Listener? = null

    var padVisible: Boolean = true
        set(value) {
            if (field != value) {
                field = value
                if (!value) {
                    editMode = false
                    clearInputs()
                }
                invalidate()
            }
        }

    var editMode: Boolean = false
        set(value) {
            if (field != value) {
                field = value
                clearInputs()
                dragTarget = DragTarget.NONE
                if (!value) saveConfig()
                invalidate()
            }
        }

    var fpsText: String = ""
        set(value) {
            if (field != value) {
                field = value
                invalidate()
            }
        }

    var toastText: String = ""
        set(value) {
            if (field != value) {
                field = value
                invalidate()
            }
        }

    var fillLabel: String = "4:3"

    // Persistent customizable settings
    var moveType: MovePadType = MovePadType.FLOATING_STICK
    var dpadScale: Float = 1.05f
    var btnScale: Float = 1.0f
    var btnSpacing: Float = 1.18f
    var opacity: Float = 0.78f
    var deadzone: Float = 0.14f
    var showSkillRow: Boolean = true
    var showDashBtn: Boolean = false
    var edgeAutoRun: Boolean = true

    private val prefs = context.getSharedPreferences("rbo_pad_prefs", Context.MODE_PRIVATE)

    companion object {
        private const val DASH_BIT = 0x200000
    }

    private data class CircleBtn(
        val id: String,
        val label: String,
        val sub: String,
        val bit: Int,
        val baseRgb: Int,
        val isSkill: Boolean = false,
        val isDash: Boolean = false
    ) {
        var cx = 0f
        var cy = 0f
        var r = 0f
        var normX = -1f // 0..1 when customized, <0 = use computed default
        var normY = -1f
    }

    private data class PillBtn(val id: String, var label: String, val bit: Int = 0) {
        val rect = RectF()
    }

    private enum class DragTarget { NONE, DPAD, BUTTON }

    private val actionBtns = listOf(
        CircleBtn("Z", "Z", "ATK", 16, Color.rgb(224, 168, 56)),
        CircleBtn("X", "X", "SKL", 32, Color.rgb(212, 82, 64)),
        CircleBtn("C", "C", "GRD", 64, Color.rgb(76, 152, 224)),
        CircleBtn("V", "V", "EVD", 128, Color.rgb(118, 196, 116)),
        CircleBtn("S", "S", "S1", 512, Color.rgb(160, 120, 220), isSkill = true),
        CircleBtn("D", "D", "S2", 1024, Color.rgb(160, 120, 220), isSkill = true),
        CircleBtn("F", "F", "S3", 2048, Color.rgb(160, 120, 220), isSkill = true),
        CircleBtn("DASH", "2×", "DASH", DASH_BIT, Color.rgb(42, 174, 196), isDash = true)
    )

    private val topPills = listOf(
        PillBtn("pause", "PAUSE", 256),
        PillBtn("esc", "ESC", 0x10000),
        PillBtn("fill", "4:3"),
        PillBtn("edit", "EDIT"),
        PillBtn("pad", "PAD")
    )

    private val editBarPills = listOf(
        PillBtn("e_type", "Floating Stick"),
        PillBtn("e_cfg", "Size & Style"),
        PillBtn("e_reset", "Reset"),
        PillBtn("e_done", "Done")
    )

    // Movement pad geometry
    private var dpadNormX = -1f
    private var dpadNormY = -1f
    private var dpadBaseCx = 0f
    private var dpadBaseCy = 0f
    private var dpadCx = 0f
    private var dpadCy = 0f
    private var dpadR = 0f
    private var dpadPointerId = -1
    private var dpadMask = 0
    private var thumbX = 0f
    private var thumbY = 0f

    // Double-movement assist state
    private var lastHorizDir = 1
    private var currentCardinal = 0
    private var lastReleasedDir = 0
    private var lastReleasedMs = 0L
    private var edgeSprintDir = 0

    // Edit drag state
    private var dragTarget = DragTarget.NONE
    private var dragBtnIndex = -1
    private var dragOffsetX = 0f
    private var dragOffsetY = 0f

    private val btnPointers = HashMap<Int, Int>() // pointerId -> bit
    private var activeMask = 0

    private val paintFill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val paintStroke = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 3f
    }
    private val paintDash = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 3f
        pathEffect = DashPathEffect(floatArrayOf(12f, 8f), 0f)
    }
    private val paintText = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textAlign = Paint.Align.CENTER
        isFakeBoldText = true
    }
    private val paintSub = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textAlign = Paint.Align.CENTER
    }
    private val arrowPath = Path()

    init {
        loadConfig()
    }

    private fun loadConfig() {
        moveType = MovePadType.fromPref(prefs.getInt("move_type", MovePadType.FLOATING_STICK.prefId))
        dpadScale = prefs.getFloat("dpad_scale", 1.05f).coerceIn(0.6f, 1.6f)
        btnScale = prefs.getFloat("btn_scale", 1.0f).coerceIn(0.6f, 1.6f)
        btnSpacing = prefs.getFloat("btn_spacing", 1.18f).coerceIn(0.8f, 1.6f)
        opacity = prefs.getFloat("opacity", 0.78f).coerceIn(0.0f, 1.0f)
        deadzone = prefs.getFloat("deadzone", 0.14f).coerceIn(0.05f, 0.35f)
        showSkillRow = prefs.getBoolean("show_skill_row", true)
        if (prefs.getInt("dash_defaults_ver", 0) < 2) {
            // v1.12.10 default: full-drag outer-edge auto-run ON, 2x button optional OFF
            showDashBtn = false
            edgeAutoRun = true
            prefs.edit()
                .putBoolean("show_dash_btn", false)
                .putBoolean("edge_auto_run", true)
                .putInt("dash_defaults_ver", 2)
                .apply()
        } else {
            showDashBtn = prefs.getBoolean("show_dash_btn", false)
            edgeAutoRun = prefs.getBoolean("edge_auto_run", true)
        }
        dpadNormX = prefs.getFloat("dpad_nx", -1f)
        dpadNormY = prefs.getFloat("dpad_ny", -1f)
        for (b in actionBtns) {
            b.normX = prefs.getFloat("btn_${b.id}_nx", -1f)
            b.normY = prefs.getFloat("btn_${b.id}_ny", -1f)
        }
    }

    fun saveConfig() {
        prefs.edit().apply {
            putInt("move_type", moveType.prefId)
            putFloat("dpad_scale", dpadScale)
            putFloat("btn_scale", btnScale)
            putFloat("btn_spacing", btnSpacing)
            putFloat("opacity", opacity)
            putFloat("deadzone", deadzone)
            putBoolean("show_skill_row", showSkillRow)
            putBoolean("show_dash_btn", showDashBtn)
            putBoolean("edge_auto_run", edgeAutoRun)
            putFloat("dpad_nx", dpadNormX)
            putFloat("dpad_ny", dpadNormY)
            for (b in actionBtns) {
                putFloat("btn_${b.id}_nx", b.normX)
                putFloat("btn_${b.id}_ny", b.normY)
            }
            apply()
        }
    }

    fun resetDefaults() {
        moveType = MovePadType.FLOATING_STICK
        dpadScale = 1.05f
        btnScale = 1.0f
        btnSpacing = 1.18f
        opacity = 0.78f
        deadzone = 0.14f
        showSkillRow = true
        showDashBtn = false
        edgeAutoRun = true
        dpadNormX = -1f
        dpadNormY = -1f
        for (b in actionBtns) {
            b.normX = -1f
            b.normY = -1f
        }
        saveConfig()
        applyLayout(width, height)
        invalidate()
    }

    fun applySpacingToCluster() {
        // Reset custom button offsets so the new spacing spreads the cluster cleanly
        for (b in actionBtns) {
            b.normX = -1f
            b.normY = -1f
        }
        applyLayout(width, height)
        saveConfig()
        invalidate()
    }

    fun refreshLayoutAndSave() {
        applyLayout(width, height)
        saveConfig()
        invalidate()
    }

    fun clearInputs() {
        dpadPointerId = -1
        dpadMask = 0
        currentCardinal = 0
        edgeSprintDir = 0
        dpadCx = dpadBaseCx
        dpadCy = dpadBaseCy
        thumbX = dpadCx
        thumbY = dpadCy
        btnPointers.clear()
        NativeBridge.nativeReleaseDoubleHold()
        pushMask()
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        applyLayout(w, h)
    }

    private fun applyLayout(w: Int, h: Int) {
        if (w <= 0 || h <= 0) return
        val unit = minOf(w, h).toFloat()

        val baseDpadR = (unit * 0.21f).coerceIn(78f, 155f)
        dpadR = (baseDpadR * dpadScale).coerceIn(58f, unit * 0.34f)
        val marginX = (w * 0.04f).coerceIn(24f, 84f)
        val marginY = (h * 0.065f).coerceIn(22f, 64f)

        dpadBaseCx = if (dpadNormX >= 0f) (dpadNormX * w).coerceIn(dpadR + 8f, w - dpadR - 8f)
        else marginX + dpadR
        dpadBaseCy = if (dpadNormY >= 0f) (dpadNormY * h).coerceIn(dpadR + 58f, h - dpadR - 8f)
        else h - marginY - dpadR
        if (dpadPointerId == -1) {
            dpadCx = dpadBaseCx
            dpadCy = dpadBaseCy
            thumbX = dpadCx
            thumbY = dpadCy
        }

        val baseBr = (unit * 0.078f).coerceIn(32f, 62f)
        val br = (baseBr * btnScale).coerceIn(24f, unit * 0.14f)
        val sr = (br * 0.76f).coerceIn(20f, unit * 0.11f)

        // Spacious diamond separation: guarantees comfortable gap between all 4 face buttons
        val dx = br * 1.92f * btnSpacing
        val dy = br * 1.62f * btnSpacing
        val diamondCx = (w - marginX - dx - br).coerceAtLeast(w * 0.62f)
        val diamondCy = (h - marginY - dy - br).coerceAtLeast(h * 0.42f)

        val defaultPos = arrayOf(
            diamondCx to (diamondCy + dy),                      // Z (bottom)
            (diamondCx + dx) to diamondCy,                      // X (right)
            (diamondCx - dx) to diamondCy,                      // C (left)
            diamondCx to (diamondCy - dy),                      // V (top)
            (diamondCx - sr * 2.55f * btnSpacing) to (diamondCy - dy - br - sr * 1.45f), // S
            diamondCx to (diamondCy - dy - br - sr * 1.45f),                              // D
            (diamondCx + sr * 2.55f * btnSpacing) to (diamondCy - dy - br - sr * 1.45f),  // F
            (diamondCx - dx * 0.96f) to (diamondCy + dy * 0.96f)                          // 2x DASH
        )

        for (i in actionBtns.indices) {
            val b = actionBtns[i]
            val rad = if (b.isSkill || b.isDash) sr else br
            b.r = rad
            val (defX, defY) = defaultPos[i]
            b.cx = (if (b.normX >= 0f) b.normX * w else defX).coerceIn(rad + 8f, w - rad - 8f)
            b.cy = (if (b.normY >= 0f) b.normY * h else defY).coerceIn(rad + 58f, h - rad - 8f)
        }

        // Top-right compact utility pills
        val ph = (unit * 0.068f).coerceIn(28f, 44f)
        val pw = ph * 1.82f
        val gap = 8f
        var rx = w - 14f
        val topY = 10f
        for (i in topPills.indices.reversed()) {
            topPills[i].rect.set(rx - pw, topY, rx, topY + ph)
            rx -= (pw + gap)
        }

        // Top-center edit toolbar (shown only in editMode)
        val ePh = (unit * 0.074f).coerceIn(32f, 46f)
        val widths = floatArrayOf(ePh * 3.4f, ePh * 2.9f, ePh * 1.9f, ePh * 1.9f)
        val eGap = 10f
        val totalW = widths.sum() + eGap * (widths.size - 1)
        var ex = (w - totalW) * 0.5f
        val ey = topY + ph + 14f
        for (i in editBarPills.indices) {
            editBarPills[i].rect.set(ex, ey, ex + widths[i], ey + ePh)
            ex += widths[i] + eGap
        }
    }

    private fun scaledAlpha(baseAlpha: Int): Int = (baseAlpha * opacity).toInt().coerceIn(0, 255)

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        for (p in topPills) {
            when (p.id) {
                "fill" -> p.label = fillLabel
                "edit" -> p.label = if (editMode) "DONE" else "EDIT"
                "pad" -> p.label = if (padVisible) "PAD" else "PAD+"
            }
        }

        if (editMode) {
            canvas.drawColor(Color.argb(115, 10, 8, 12))
        }

        // FPS pill top-left
        if (fpsText.isNotEmpty() && !editMode) {
            val h = 32f
            val w = 92f
            paintFill.color = Color.argb(145, 14, 16, 24)
            paintStroke.color = Color.argb(175, 198, 168, 108)
            paintStroke.strokeWidth = 2f
            val r = RectF(12f, 10f, 12f + w, 10f + h)
            canvas.drawRoundRect(r, 10f, 10f, paintFill)
            canvas.drawRoundRect(r, 10f, 10f, paintStroke)
            paintText.color = Color.rgb(245, 224, 168)
            paintText.textSize = 19f
            canvas.drawText(fpsText, r.centerX(), r.centerY() + 6.5f, paintText)
        }

        // Toast banner top-center
        if (toastText.isNotEmpty() && !editMode) {
            paintText.textSize = 21f
            val tw = paintText.measureText(toastText) + 32f
            val r = RectF((width - tw) * 0.5f, 60f, (width + tw) * 0.5f, 98f)
            paintFill.color = Color.argb(210, 20, 14, 18)
            paintStroke.color = Color.argb(220, 232, 188, 104)
            canvas.drawRoundRect(r, 12f, 12f, paintFill)
            canvas.drawRoundRect(r, 12f, 12f, paintStroke)
            paintText.color = Color.rgb(255, 240, 204)
            canvas.drawText(toastText, r.centerX(), r.centerY() + 7f, paintText)
        }

        // Top utility pills
        for (p in topPills) {
            if (!padVisible && p.id != "pad") continue
            val active = (p.bit != 0 && (activeMask and p.bit) != 0) || (p.id == "edit" && editMode)
            paintFill.color = if (active) Color.argb(225, 224, 174, 72) else Color.argb(135, 20, 18, 24)
            paintStroke.color = Color.argb(180, 212, 176, 112)
            paintStroke.strokeWidth = 2f
            canvas.drawRoundRect(p.rect, 11f, 11f, paintFill)
            canvas.drawRoundRect(p.rect, 11f, 11f, paintStroke)
            paintText.color = if (active) Color.rgb(22, 16, 12) else Color.rgb(248, 234, 204)
            paintText.textSize = p.rect.height() * 0.43f
            canvas.drawText(p.label, p.rect.centerX(), p.rect.centerY() + paintText.textSize * 0.35f, paintText)
        }

        if (!padVisible) return

        val drawControls = editMode || opacity > 0.001f

        // Draw Movement Pad
        if (drawControls) {
            drawMovementPad(canvas)
        }

        // Draw Action & Skill buttons
        if (drawControls) {
            for (i in actionBtns.indices) {
                val b = actionBtns[i]
                if (b.isSkill && !showSkillRow) continue
                if (b.isDash && !showDashBtn) continue
                val pressed = !editMode && (activeMask and b.bit) != 0
                val fillA = if (pressed) scaledAlpha(240) else scaledAlpha(210)
                val strokeA = if (pressed) scaledAlpha(255) else scaledAlpha(235)
                if (fillA > 0) {
                    paintFill.color = if (pressed) {
                        Color.argb(fillA, 255, 224, 128)
                    } else {
                        Color.argb(fillA, Color.red(b.baseRgb), Color.green(b.baseRgb), Color.blue(b.baseRgb))
                    }
                    canvas.drawCircle(b.cx, b.cy, b.r, paintFill)
                }
                if (strokeA > 0) {
                    paintStroke.color = if (pressed) Color.argb(strokeA, 255, 255, 255) else Color.argb(strokeA, 250, 236, 208)
                    paintStroke.strokeWidth = 3f
                    canvas.drawCircle(b.cx, b.cy, b.r, paintStroke)
                }

                val textA = if (editMode) maxOf(scaledAlpha(255), 115) else scaledAlpha(255)
                if (textA > 0) {
                    paintText.color = if (pressed) Color.argb(textA, 24, 16, 10) else Color.argb(textA, 255, 255, 255)
                    paintText.textSize = b.r * 0.72f
                    canvas.drawText(b.label, b.cx, b.cy + b.r * 0.13f, paintText)

                    val subA = if (editMode) maxOf(scaledAlpha(235), 95) else if (pressed) textA else scaledAlpha(235)
                    paintSub.color = if (pressed) Color.argb(subA, 42, 28, 16) else Color.argb(subA, 250, 240, 215)
                    paintSub.textSize = b.r * 0.34f
                    canvas.drawText(b.sub, b.cx, b.cy + b.r * 0.56f, paintSub)
                }

                if (editMode) {
                    paintDash.color = if (dragTarget == DragTarget.BUTTON && dragBtnIndex == i) {
                        Color.rgb(255, 222, 110)
                    } else {
                        Color.argb(190, 255, 240, 195)
                    }
                    canvas.drawCircle(b.cx, b.cy, b.r + 7f, paintDash)
                }
            }
        }

        // Draw Edit Mode toolbar & hint
        if (editMode) {
            editBarPills[0].label = moveType.label
            for (ep in editBarPills) {
                val isDone = ep.id == "e_done"
                paintFill.color = if (isDone) Color.argb(235, 212, 162, 68) else Color.argb(220, 32, 22, 26)
                paintStroke.color = Color.argb(220, 242, 208, 134)
                paintStroke.strokeWidth = 2.5f
                canvas.drawRoundRect(ep.rect, 12f, 12f, paintFill)
                canvas.drawRoundRect(ep.rect, 12f, 12f, paintStroke)
                paintText.color = if (isDone) Color.rgb(24, 16, 10) else Color.rgb(252, 238, 210)
                paintText.textSize = ep.rect.height() * 0.40f
                canvas.drawText(ep.label, ep.rect.centerX(), ep.rect.centerY() + paintText.textSize * 0.35f, paintText)
            }
            val hintY = editBarPills[0].rect.bottom + 26f
            paintSub.color = Color.rgb(252, 236, 194)
            paintSub.textSize = 20f
            canvas.drawText("Drag any button or movement pad to reposition", width * 0.5f, hintY, paintSub)
        }
    }

    private fun drawMovementPad(canvas: Canvas) {
        val cx = if (editMode) dpadBaseCx else dpadCx
        val cy = if (editMode) dpadBaseCy else dpadCy
        val ghostFade = if (moveType == MovePadType.FLOATING_STICK && dpadPointerId == -1 && !editMode) 0.55f else 1.0f
        fun a(base: Int): Int = (base * opacity * ghostFade).toInt().coerceIn(0, 255)

        if (moveType == MovePadType.CROSS_DPAD) {
            // Crisp tactile 4-arm Cross D-Pad with directional arrows
            paintFill.color = Color.argb(a(80), 14, 16, 22)
            paintStroke.color = Color.argb(a(130), 210, 180, 120)
            paintStroke.strokeWidth = 2.5f
            canvas.drawCircle(cx, cy, dpadR, paintFill)
            canvas.drawCircle(cx, cy, dpadR, paintStroke)

            val armLen = dpadR * 0.92f
            val armHalf = dpadR * 0.31f
            val rad = dpadR * 0.14f

            // Horizontal & vertical cross arms
            paintFill.color = Color.argb(a(180), 34, 30, 38)
            paintStroke.color = Color.argb(a(210), 232, 206, 148)
            paintStroke.strokeWidth = 2.5f
            val hRect = RectF(cx - armLen, cy - armHalf, cx + armLen, cy + armHalf)
            val vRect = RectF(cx - armHalf, cy - armLen, cx + armHalf, cy + armLen)
            canvas.drawRoundRect(hRect, rad, rad, paintFill)
            canvas.drawRoundRect(vRect, rad, rad, paintFill)
            canvas.drawRoundRect(hRect, rad, rad, paintStroke)
            canvas.drawRoundRect(vRect, rad, rad, paintStroke)

            // Active arm highlight & directional triangles
            fun drawArm(bit: Int, dirX: Float, dirY: Float) {
                val active = !editMode && (dpadMask and bit) != 0
                val tx = cx + dirX * dpadR * 0.62f
                val ty = cy + dirY * dpadR * 0.62f
                if (active) {
                    paintFill.color = Color.argb(a(235), 255, 208, 96)
                    val glow = RectF(
                        cx + minOf(0f, dirX * armLen) - if (dirX == 0f) armHalf * 0.85f else 0f,
                        cy + minOf(0f, dirY * armLen) - if (dirY == 0f) armHalf * 0.85f else 0f,
                        cx + maxOf(0f, dirX * armLen) + if (dirX == 0f) armHalf * 0.85f else 0f,
                        cy + maxOf(0f, dirY * armLen) + if (dirY == 0f) armHalf * 0.85f else 0f
                    )
                    canvas.drawRoundRect(glow, rad, rad, paintFill)
                }
                val s = dpadR * 0.16f
                arrowPath.reset()
                if (dirX > 0f) {
                    arrowPath.moveTo(tx + s, ty); arrowPath.lineTo(tx - s * 0.7f, ty - s * 0.8f); arrowPath.lineTo(tx - s * 0.7f, ty + s * 0.8f)
                } else if (dirX < 0f) {
                    arrowPath.moveTo(tx - s, ty); arrowPath.lineTo(tx + s * 0.7f, ty - s * 0.8f); arrowPath.lineTo(tx + s * 0.7f, ty + s * 0.8f)
                } else if (dirY < 0f) {
                    arrowPath.moveTo(tx, ty - s); arrowPath.lineTo(tx - s * 0.8f, ty + s * 0.7f); arrowPath.lineTo(tx + s * 0.8f, ty + s * 0.7f)
                } else {
                    arrowPath.moveTo(tx, ty + s); arrowPath.lineTo(tx - s * 0.8f, ty - s * 0.7f); arrowPath.lineTo(tx + s * 0.8f, ty - s * 0.7f)
                }
                arrowPath.close()
                paintFill.color = if (active) Color.argb(a(255), 28, 18, 10) else Color.argb(a(220), 245, 232, 200)
                canvas.drawPath(arrowPath, paintFill)
            }
            drawArm(1, 1f, 0f)
            drawArm(2, -1f, 0f)
            drawArm(4, 0f, -1f)
            drawArm(8, 0f, 1f)

            // Center pivot dimple
            paintFill.color = Color.argb(a(130), 20, 18, 24)
            canvas.drawCircle(cx, cy, dpadR * 0.14f, paintFill)
        } else {
            // Fixed Stick or Floating Stick
            paintFill.color = Color.argb(a(105), 18, 20, 28)
            paintStroke.color = Color.argb(a(195), 224, 192, 130)
            paintStroke.strokeWidth = 3f
            canvas.drawCircle(cx, cy, dpadR, paintFill)
            canvas.drawCircle(cx, cy, dpadR, paintStroke)

            // Subtle cardinal ticks inside ring
            fun drawTick(bit: Int, dx: Float, dy: Float) {
                val active = !editMode && (dpadMask and bit) != 0
                paintFill.color = if (active) Color.argb(a(235), 255, 210, 96) else Color.argb(a(110), 235, 224, 196)
                canvas.drawCircle(cx + dx * dpadR * 0.76f, cy + dy * dpadR * 0.76f, if (active) dpadR * 0.11f else dpadR * 0.06f, paintFill)
            }
            drawTick(1, 1f, 0f)
            drawTick(2, -1f, 0f)
            drawTick(4, 0f, -1f)
            drawTick(8, 0f, 1f)

            // Analog thumbstick knob
            val kx = if (editMode) cx else thumbX
            val ky = if (editMode) cy else thumbY
            val sprinting = !editMode && edgeSprintDir != 0
            paintFill.color = if (sprinting) Color.argb(a(235), 96, 232, 245) else Color.argb(a(215), 248, 224, 170)
            paintStroke.color = if (sprinting) Color.argb(a(250), 255, 255, 255) else Color.argb(a(235), 52, 36, 18)
            paintStroke.strokeWidth = 3.5f
            canvas.drawCircle(kx, ky, dpadR * 0.34f, paintFill)
            canvas.drawCircle(kx, ky, dpadR * 0.34f, paintStroke)
        }

        if (editMode) {
            if (opacity < 0.12f) {
                paintSub.color = Color.argb(115, 252, 236, 194)
                paintSub.textSize = dpadR * 0.28f
                canvas.drawText("MOVE", cx, cy + paintSub.textSize * 0.35f, paintSub)
            }
            paintDash.color = if (dragTarget == DragTarget.DPAD) Color.rgb(255, 222, 110) else Color.argb(200, 255, 240, 195)
            canvas.drawCircle(cx, cy, dpadR + 9f, paintDash)
        }
    }

    private fun updateMoveInput(x: Float, y: Float) {
        val dx = x - dpadCx
        val dy = y - dpadCy
        val dist = hypot(dx, dy)
        val clamped = minOf(dist, dpadR * 0.68f)
        if (dist > 1f) {
            thumbX = dpadCx + dx / dist * clamped
            thumbY = dpadCy + dy / dist * clamped
        } else {
            thumbX = dpadCx
            thumbY = dpadCy
        }

        val prevCardinal = currentCardinal
        val dead = dpadR * deadzone
        if (dist < dead) {
            if (prevCardinal != 0) {
                lastReleasedDir = prevCardinal
                lastReleasedMs = System.currentTimeMillis()
            }
            dpadMask = 0
            currentCardinal = 0
            edgeSprintDir = 0
            return
        }

        // Wider cardinal sectors (±28 deg) so walking left/right doesn't accidentally jump/crouch,
        // while diagonals remain natural and responsive for air/diagonal moves.
        val deg = Math.toDegrees(atan2(dy.toDouble(), dx.toDouble()))
        dpadMask = when {
            deg in -28.0..28.0 -> 1            // Right
            deg in 28.0..62.0 -> 1 or 8        // Down-Right
            deg in 62.0..118.0 -> 8            // Down
            deg in 118.0..152.0 -> 2 or 8      // Down-Left
            deg >= 152.0 || deg <= -152.0 -> 2 // Left
            deg in -152.0..-118.0 -> 2 or 4    // Up-Left
            deg in -118.0..-62.0 -> 4          // Up
            else -> 1 or 4                     // Up-Right
        }
        val newCardinal = if (kotlin.math.abs(dx) >= kotlin.math.abs(dy)) {
            if (dx >= 0f) 1 else 2
        } else {
            if (dy >= 0f) 8 else 4
        }
        if ((dpadMask and 1) != 0) lastHorizDir = 1
        else if ((dpadMask and 2) != 0) lastHorizDir = 2
        currentCardinal = newCardinal

        val inCombat = NativeBridge.nativeIsInBattle()
        if (!inCombat) {
            lastReleasedDir = 0
            edgeSprintDir = 0
            return
        }

        // Forgiving touchscreen double-tap assist (live combat only, never in menus/dialogs).
        if (prevCardinal == 0 && newCardinal != 0 && newCardinal == lastReleasedDir) {
            val dt = System.currentTimeMillis() - lastReleasedMs
            if (dt in 15L..320L) {
                lastReleasedDir = 0
                NativeBridge.nativeTriggerDoubleDir(newCardinal, 0)
            }
        }

        // Stick outer-edge auto-run (default ON; live combat only so menus never double-skip)
        if (edgeAutoRun && moveType != MovePadType.CROSS_DPAD && (dpadMask == 1 || dpadMask == 2)) {
            val ratio = dist / dpadR
            if (ratio >= 0.84f && edgeSprintDir != dpadMask) {
                edgeSprintDir = dpadMask
                NativeBridge.nativeTriggerDoubleDir(dpadMask, -1)
            } else if (ratio < 0.60f) {
                edgeSprintDir = 0
            }
        } else if (dpadMask != edgeSprintDir) {
            edgeSprintDir = 0
        }
    }

    private fun findNearestButtonBit(x: Float, y: Float): Int {
        var bestBit = 0
        var bestDist = Float.MAX_VALUE
        for (b in actionBtns) {
            if (b.isSkill && !showSkillRow) continue
            if (b.isDash && !showDashBtn) continue
            val d = hypot(x - b.cx, y - b.cy)
            // Tight hit zone (1.16 * r) + nearest-center tie-breaker prevents accidental mis-taps
            if (d <= b.r * 1.16f && d < bestDist) {
                bestDist = d
                bestBit = b.bit
            }
        }
        return bestBit
    }

    private fun pushMask() {
        var mask = dpadMask
        for (bit in btnPointers.values) mask = mask or bit
        if (mask != activeMask) {
            activeMask = mask
            NativeBridge.nativeSetTouchMask(mask and DASH_BIT.inv())
        }
        invalidate()
    }

    private fun handleEditTouch(event: MotionEvent): Boolean {
        val action = event.actionMasked
        val x = event.x
        val y = event.y
        when (action) {
            MotionEvent.ACTION_DOWN -> {
                for (p in topPills) {
                    if (p.rect.contains(x, y)) {
                        if (p.id == "edit") editMode = false
                        else if (p.id == "pad") { editMode = false; padVisible = false }
                        return true
                    }
                }
                for (ep in editBarPills) {
                    if (ep.rect.contains(x, y)) {
                        when (ep.id) {
                            "e_type" -> {
                                val next = (moveType.prefId + 1) % MovePadType.entries.size
                                moveType = MovePadType.fromPref(next)
                                saveConfig()
                                invalidate()
                            }
                            "e_cfg" -> listener?.onOpenPadSettings()
                            "e_reset" -> resetDefaults()
                            "e_done" -> editMode = false
                        }
                        return true
                    }
                }
                // Check action buttons first (nearest center)
                var bestIdx = -1
                var bestDist = Float.MAX_VALUE
                for (i in actionBtns.indices) {
                    val b = actionBtns[i]
                    if (b.isSkill && !showSkillRow) continue
                    if (b.isDash && !showDashBtn) continue
                    val d = hypot(x - b.cx, y - b.cy)
                    if (d <= b.r * 1.25f && d < bestDist) {
                        bestDist = d
                        bestIdx = i
                    }
                }
                if (bestIdx >= 0) {
                    dragTarget = DragTarget.BUTTON
                    dragBtnIndex = bestIdx
                    dragOffsetX = actionBtns[bestIdx].cx - x
                    dragOffsetY = actionBtns[bestIdx].cy - y
                    invalidate()
                    return true
                }
                if (hypot(x - dpadBaseCx, y - dpadBaseCy) <= dpadR * 1.25f) {
                    dragTarget = DragTarget.DPAD
                    dragOffsetX = dpadBaseCx - x
                    dragOffsetY = dpadBaseCy - y
                    invalidate()
                    return true
                }
                return true
            }
            MotionEvent.ACTION_MOVE -> {
                if (dragTarget == DragTarget.DPAD && width > 0 && height > 0) {
                    dpadBaseCx = (x + dragOffsetX).coerceIn(dpadR + 8f, width - dpadR - 8f)
                    dpadBaseCy = (y + dragOffsetY).coerceIn(dpadR + 58f, height - dpadR - 8f)
                    dpadCx = dpadBaseCx
                    dpadCy = dpadBaseCy
                    thumbX = dpadCx
                    thumbY = dpadCy
                    dpadNormX = dpadBaseCx / width.toFloat()
                    dpadNormY = dpadBaseCy / height.toFloat()
                    invalidate()
                } else if (dragTarget == DragTarget.BUTTON && dragBtnIndex in actionBtns.indices && width > 0 && height > 0) {
                    val b = actionBtns[dragBtnIndex]
                    b.cx = (x + dragOffsetX).coerceIn(b.r + 8f, width - b.r - 8f)
                    b.cy = (y + dragOffsetY).coerceIn(b.r + 58f, height - b.r - 8f)
                    b.normX = b.cx / width.toFloat()
                    b.normY = b.cy / height.toFloat()
                    invalidate()
                }
                return true
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                if (dragTarget != DragTarget.NONE) {
                    dragTarget = DragTarget.NONE
                    dragBtnIndex = -1
                    saveConfig()
                    invalidate()
                }
                return true
            }
        }
        return true
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        if (editMode) return handleEditTouch(event)

        val action = event.actionMasked
        val idx = event.actionIndex
        val pid = event.getPointerId(idx)

        when (action) {
            MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN -> {
                val x = event.getX(idx)
                val y = event.getY(idx)
                for (p in topPills) {
                    if (!padVisible && p.id != "pad") continue
                    if (p.rect.contains(x, y)) {
                        when (p.id) {
                            "pad" -> { padVisible = !padVisible; return true }
                            "edit" -> { editMode = true; return true }
                            "fill" -> { listener?.onToggleFill(); invalidate(); return true }
                            else -> {
                                if (p.bit != 0) {
                                    btnPointers[pid] = p.bit
                                    pushMask()
                                }
                                return true
                            }
                        }
                    }
                }
                if (!padVisible) return false

                // Check action buttons first so right-side taps always hit buttons cleanly
                val bit = findNearestButtonBit(x, y)
                if (bit != 0) {
                    btnPointers[pid] = bit
                    if (bit == DASH_BIT) {
                        val dir = if (currentCardinal != 0) currentCardinal else lastHorizDir
                        NativeBridge.nativeTriggerDoubleDir(dir, 1)
                    }
                    pushMask()
                    return true
                }

                // Movement pad capture
                if (dpadPointerId == -1) {
                    val inFloatingZone = moveType == MovePadType.FLOATING_STICK && x < width * 0.48f && y > 58f
                    val inFixedZone = hypot(x - dpadBaseCx, y - dpadBaseCy) <= dpadR * 1.55f
                    if (inFloatingZone) {
                        dpadPointerId = pid
                        dpadCx = x.coerceIn(dpadR * 0.65f, width * 0.45f)
                        dpadCy = y.coerceIn(dpadR * 0.65f + 54f, height - dpadR * 0.65f)
                        thumbX = dpadCx
                        thumbY = dpadCy
                        dpadMask = 0
                        pushMask()
                        return true
                    } else if (inFixedZone) {
                        dpadPointerId = pid
                        dpadCx = dpadBaseCx
                        dpadCy = dpadBaseCy
                        updateMoveInput(x, y)
                        pushMask()
                        return true
                    }
                }
                return true
            }
            MotionEvent.ACTION_MOVE -> {
                if (!padVisible) return false
                for (i in 0 until event.pointerCount) {
                    val id = event.getPointerId(i)
                    val x = event.getX(i)
                    val y = event.getY(i)
                    if (id == dpadPointerId) {
                        updateMoveInput(x, y)
                    } else if (btnPointers.containsKey(id)) {
                        val prevBit = btnPointers[id] ?: 0
                        if (prevBit != DASH_BIT) {
                            val newBit = findNearestButtonBit(x, y)
                            if (newBit != 0 && newBit != DASH_BIT) btnPointers[id] = newBit
                        }
                    }
                }
                pushMask()
                return true
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_POINTER_UP, MotionEvent.ACTION_CANCEL -> {
                if (action == MotionEvent.ACTION_CANCEL) {
                    if (currentCardinal != 0) {
                        lastReleasedDir = currentCardinal
                        lastReleasedMs = System.currentTimeMillis()
                    }
                    dpadPointerId = -1
                    dpadMask = 0
                    currentCardinal = 0
                    edgeSprintDir = 0
                    dpadCx = dpadBaseCx
                    dpadCy = dpadBaseCy
                    thumbX = dpadCx
                    thumbY = dpadCy
                    btnPointers.clear()
                    NativeBridge.nativeReleaseDoubleHold()
                } else {
                    if (pid == dpadPointerId) {
                        if (currentCardinal != 0) {
                            lastReleasedDir = currentCardinal
                            lastReleasedMs = System.currentTimeMillis()
                        }
                        dpadPointerId = -1
                        dpadMask = 0
                        currentCardinal = 0
                        edgeSprintDir = 0
                        dpadCx = dpadBaseCx
                        dpadCy = dpadBaseCy
                        thumbX = dpadCx
                        thumbY = dpadCy
                    }
                    val removed = btnPointers.remove(pid)
                    if (removed == DASH_BIT) {
                        NativeBridge.nativeReleaseDoubleHold()
                    }
                }
                pushMask()
                return true
            }
        }
        return super.onTouchEvent(event)
    }
}
