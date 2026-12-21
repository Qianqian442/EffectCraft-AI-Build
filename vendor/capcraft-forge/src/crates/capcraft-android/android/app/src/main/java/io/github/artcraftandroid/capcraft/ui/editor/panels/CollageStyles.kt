package io.github.artcraftandroid.capcraft.ui.editor.panels

import android.graphics.Bitmap
import android.graphics.BlurMaskFilter
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.Typeface
import java.io.File
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Collage looks of Forge's own, drawn here in code: where the pictures go and what is behind them.
 * Quiet and editorial - margins, soft depth, hairlines and small type - rather than clip-art.
 */
internal class CollageStyle(val id: String, val name: String)

internal val COLLAGE_STYLES = listOf(
    CollageStyle("", "Grid"),
    CollageStyle("editorial", "Editorial"),
    CollageStyle("gallery", "Gallery"),
    CollageStyle("glass", "Glass"),
    CollageStyle("cover", "Cover"),
    CollageStyle("lookbook", "Lookbook"),
    CollageStyle("spread", "Spread"),
    CollageStyle("swiss", "Swiss"),
    CollageStyle("cinema", "Cinema"),
    CollageStyle("orbit", "Orbit"),
)

/** How far Orbit's small circles sit from the big one's middle, in the frame's shorter side. */
private const val ORBIT = 0.3f

/** A box in pixels, its turn in degrees and the shape its picture is cut to. */
private class Box(val x: Float, val y: Float, val w: Float, val h: Float, val rot: Float = 0f, val shape: String = "")

/** Rows and columns enough for [n], about as many across as down on a frame of [aspect]. */
private fun grid(n: Int, aspect: Float): Pair<Int, Int> {
    val cols = kotlin.math.round(sqrt(n * aspect)).toInt().coerceIn(1, n)
    val rows = ceil(n / cols.toFloat()).toInt()
    return cols to rows
}

/** [n] boxes in rows inside `(x0, y0, w, h)` with [gap] between them, the last row centred. */
private fun slots(n: Int, x0: Float, y0: Float, w: Float, h: Float, gap: Float, shape: String = ""): List<Box> {
    if (n <= 0) return emptyList()
    val (cols, rows) = grid(n, w / h)
    val sw = (w - gap * (cols - 1)) / cols
    val sh = (h - gap * (rows - 1)) / rows
    return (0 until n).map { i ->
        val r = i / cols
        val inRow = if (r == rows - 1) n - r * cols else cols
        val offset = (cols - inRow) * (sw + gap) / 2
        Box(x0 + offset + (i % cols) * (sw + gap), y0 + r * (sh + gap), sw, sh, 0f, shape)
    }
}

/** Where [style]'s [n] pictures go on a [w] x [h] frame. */
private fun boxes(style: String, n: Int, w: Float, h: Float): List<Box> {
    val m = minOf(w, h)
    val g = m * 0.02f
    return when (style) {
        // a magazine page: room for the headline, a hero picture, the rest in a row under it
        "editorial" -> {
            val mx = m * 0.07f
            val top = h * 0.2f
            val avail = h - top - h * 0.08f
            if (n == 1) listOf(Box(mx, top, w - 2 * mx, avail))
            else {
                val heroH = avail * 0.62f
                listOf(Box(mx, top, w - 2 * mx, heroH)) + slots(n - 1, mx, top + heroH + g, w - 2 * mx, avail - heroH - g, g)
            }
        }
        // prints hung on a wall, with room round each for its mat
        "gallery" -> slots(n, m * 0.13f, m * 0.12f, w - m * 0.26f, h - m * 0.3f, m * 0.11f)
        // tiles on a frosted card, under a line of type
        "glass" -> slots(n, m * 0.1f, m * 0.2f, w - m * 0.2f, h - m * 0.3f, m * 0.025f, "soft")
        // a magazine cover: the first picture full bleed, the rest as small rounded insets at the foot
        "cover" -> {
            val pad = m * 0.06f
            val k = n - 1
            val cw = if (k == 0) 0f else minOf(m * 0.24f, (w - 2 * pad - g * (k - 1)) / k)
            val ch = cw * 1.25f
            listOf(Box(0f, 0f, w, h)) + (0 until k).map { i -> Box(pad + i * (cw + g), h - pad - ch, cw, ch, 0f, "soft") }
        }
        // tall portraits in a row (two rows past four), each with room under it for its "Look" line
        "lookbook" -> {
            val rows = if (n <= 4) 1 else 2
            val cols = ceil(n / rows.toFloat()).toInt()
            val pad = m * 0.07f
            val top = h * 0.15f
            val cap = h * 0.05f
            val rowH = (h - top - pad - rows * cap - (rows - 1) * g) / rows
            val cw = (w - 2 * pad - g * (cols - 1)) / cols
            (0 until n).map { i ->
                val r = i / cols
                val inRow = if (r == rows - 1) n - r * cols else cols
                val off = (cols - inRow) * (cw + g) / 2
                Box(pad + off + (i % cols) * (cw + g), top + r * (rowH + cap + g), cw, rowH)
            }
        }
        // an open book: the first picture fills the left page, the rest share the right page's upper part
        "spread" -> {
            val pad = m * 0.08f
            val page = w / 2
            val left = Box(pad, pad, page - pad * 1.5f, h - 2 * pad)
            if (n == 1) listOf(left)
            else listOf(left) + slots(n - 1, page + pad * 0.5f, pad, page - pad * 1.5f, (h - 2 * pad) * 0.66f, g)
        }
        // a strict grid with an index line over each picture
        "swiss" -> slots(n, m * 0.07f, m * 0.1f, w - m * 0.14f, h - m * 0.22f, m * 0.03f).map { Box(it.x, it.y + m * 0.06f, it.w, it.h - m * 0.06f) }
        // widescreen stills, one under another (two columns past four), each with a line under it
        "cinema" -> {
            val cols = if (n <= 4) 1 else 2
            val rows = ceil(n / cols.toFloat()).toInt()
            val pad = m * 0.06f
            val cap = m * 0.05f
            val cw = (w - 2 * pad - g * (cols - 1)) / cols
            val sh = minOf(cw / 2.39f, (h - 2 * pad - rows * cap - (rows - 1) * g) / rows)
            val stillW = sh * 2.39f
            val block = rows * (sh + cap) + (rows - 1) * g
            val y0 = (h - block) / 2
            (0 until n).map { i ->
                val c = i % cols
                val r = i / cols
                Box(pad + c * (cw + g) + (cw - stillW) / 2, y0 + r * (sh + cap + g), stillW, sh)
            }
        }
        // circles: one large, the rest on an orbit round it
        "orbit" -> {
            val cx = w * 0.5f
            val cy = h * 0.48f
            val big = m * (if (n == 1) 0.7f else 0.4f)
            val hero = Box(cx - big / 2, cy - big / 2, big, big, 0f, "circle")
            val k = n - 1
            val d = m * (if (k <= 4) 0.2f else 0.16f)
            val ring = m * ORBIT
            listOf(hero) + (0 until k).map { i ->
                val a = Math.toRadians(-90.0 + 360.0 * i / k + if (k % 2 == 0) 45.0 else 0.0)
                val x = (cx + cos(a) * ring).toFloat()
                val y = (cy + sin(a) * ring).toFloat()
                Box(x - d / 2, y - d / 2, d, d, 0f, "circle")
            }
        }
        else -> emptyList()
    }
}

/** [style]'s cells for [n] pictures on a [w] x [h] frame, in fractions of the frame. */
internal fun styleCells(style: String, n: Int, w: Int, h: Int): List<Cell> =
    boxes(style, n, w.toFloat(), h.toFloat()).map { Cell(it.x / w, it.y / h, it.w / w, it.h / h, it.rot, it.shape) }

private fun paint(color: Int, style: Paint.Style = Paint.Style.FILL, width: Float = 0f) =
    Paint(Paint.ANTI_ALIAS_FLAG).apply { this.color = color; this.style = style; strokeWidth = width }

/** Small mono type for a look's details: a date line, frame numbers. */
private fun mono(color: Int, size: Float) = Paint(Paint.ANTI_ALIAS_FLAG).apply {
    this.color = color; textSize = size; typeface = Typeface.create(Typeface.MONOSPACE, Typeface.NORMAL); letterSpacing = 0.18f
}

/** A soft shadow under [r], [lift] below it: depth instead of an outline. */
private fun Canvas.shadow(r: RectF, radius: Float, blur: Float, lift: Float, alpha: Int) {
    val p = paint(alpha shl 24).apply { maskFilter = BlurMaskFilter(maxOf(blur, 0.5f), BlurMaskFilter.Blur.NORMAL) }
    drawRoundRect(RectF(r.left, r.top + lift, r.right, r.bottom + lift), radius, radius, p)
}

private fun Box.rect(grow: Float = 0f) = RectF(x - grow, y - grow, x + w + grow, y + h + grow)

/** How many backgrounds a project keeps: each is a whole frame, so they are not kept for good. */
private const val KEPT_BACKGROUNDS = 24

/**
 * Draws [style]'s background for [n] pictures on a [w] x [h] frame into a PNG in [media], and gives its
 * path. The same drawing for the same style, count and size is kept and reused.
 */
internal fun styleBackground(style: String, n: Int, w: Int, h: Int, media: File): String {
    // a folder of their own: the media folder holds the user's imports, under their own names
    val dir = File(media, "collage-frames").apply { mkdirs() }
    val file = File(dir, "$style-v6-$n-${w}x$h.png")
    // in use again: newest, so the clean-up below keeps it
    if (file.exists()) return file.absolutePath.also { file.setLastModified(System.currentTimeMillis()) }
    val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
    drawStyleBackground(Canvas(bmp), style, n, w, h)
    file.outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
    bmp.recycle()
    // the newest few kept, enough for undo to find the ones it goes back to; the rest go
    dir.listFiles { f -> f.name.endsWith(".png") }
        ?.sortedByDescending { it.lastModified() }
        ?.drop(KEPT_BACKGROUNDS)
        ?.forEach { it.delete() }
    return file.absolutePath
}

/** Draws [style]'s background for [n] pictures on a [w] x [h] canvas [c]: for the frame, and small for its preview. */
internal fun drawStyleBackground(c: Canvas, style: String, n: Int, w: Int, h: Int) {
    val fw = w.toFloat()
    val fh = h.toFloat()
    val m = minOf(fw, fh)
    val bs = boxes(style, n, fw, fh)
    when (style) {
        "editorial" -> {
            c.drawColor(0xFFF3EFE8.toInt())
            val mx = m * 0.07f
            val rule = paint(0x40000000, Paint.Style.STROKE, maxOf(1f, m * 0.0015f))
            c.drawLine(mx, fh * 0.2f - m * 0.03f, fw - mx, fh * 0.2f - m * 0.03f, rule)
            c.drawLine(mx, fh * 0.92f + m * 0.025f, fw - mx, fh * 0.92f + m * 0.025f, rule)
            val type = mono(0x99000000.toInt(), m * 0.018f)
            c.drawText("VOL. 01", mx, m * 0.06f, type)
            val issue = "ISSUE 12"
            c.drawText(issue, fw - mx - type.measureText(issue), m * 0.06f, type)
            c.drawText("PHOTOGRAPHS", mx, fh - m * 0.022f, type)
        }
        "gallery" -> {
            // a warm wall, lit from above
            c.drawColor(0xFFE9E5DF.toInt())
            c.drawRect(0f, 0f, fw, fh, paint(0).apply { shader = RadialGradient(fw / 2, -fh * 0.1f, fh * 0.9f, 0x66FFFFFF, 0x00FFFFFF, Shader.TileMode.CLAMP) })
            val mat = m * 0.04f
            val frame = m * 0.008f
            bs.forEach { b ->
                val outer = b.rect(mat + frame)
                c.shadow(outer, 0f, m * 0.025f, m * 0.018f, 0x40)
                c.drawRect(outer, paint(0xFF2B2A28.toInt()))
                c.drawRect(b.rect(mat), paint(0xFFFBFAF7.toInt()))
            }
        }
        "glass" -> {
            // a soft mesh of colour, and a frosted card over it
            c.drawColor(0xFFE9E6F5.toInt())
            listOf(
                Triple(0.1f, 0.12f, 0xFFFFC9DE), Triple(0.92f, 0.28f, 0xFFC7E3FF),
                Triple(0.25f, 0.92f, 0xFFD6F5E6), Triple(0.88f, 0.9f, 0xFFFFE3C4),
            ).forEach { (x, y, col) ->
                c.drawRect(0f, 0f, fw, fh, paint(0).apply { shader = RadialGradient(fw * x, fh * y, m * 0.75f, col.toInt(), 0x00FFFFFF, Shader.TileMode.CLAMP) })
            }
            val card = RectF(m * 0.06f, m * 0.16f, fw - m * 0.06f, fh - m * 0.06f)
            val r = m * 0.05f
            c.shadow(card, r, m * 0.04f, m * 0.015f, 0x1F)
            c.drawRoundRect(card, r, r, paint(0x66FFFFFF))
            c.drawRoundRect(card, r, r, paint(0xB3FFFFFF.toInt(), Paint.Style.STROKE, maxOf(1f, m * 0.002f)))
        }
        // the cover's ground only shows if the hero is moved: keep it dark
        "cover" -> c.drawColor(0xFF111111.toInt())
        "lookbook" -> {
            c.drawColor(0xFFEFEBE4.toInt())
            val pad = m * 0.07f
            val type = mono(0xB3000000.toInt(), m * 0.02f)
            c.drawText("LOOKBOOK", pad, h * 0.07f, type)
            val season = "SS—26"
            c.drawText(season, fw - pad - type.measureText(season), h * 0.07f, type)
            c.drawLine(pad, h * 0.1f, fw - pad, h * 0.1f, paint(0x40000000, Paint.Style.STROKE, maxOf(1f, m * 0.0015f)))
            val look = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xCC1D1B18.toInt(); textSize = m * 0.024f; typeface = Typeface.create(Typeface.SERIF, Typeface.ITALIC) }
            bs.forEachIndexed { i, b -> c.drawText("Look %02d".format(i + 1), b.x, b.y + b.h + m * 0.035f, look) }
        }
        "spread" -> {
            c.drawColor(0xFFF6F3EE.toInt())
            // the fold: shade either side of the middle
            val fold = paint(0).apply {
                shader = android.graphics.LinearGradient(fw / 2 - m * 0.08f, 0f, fw / 2 + m * 0.08f, 0f,
                    intArrayOf(0x00000000, 0x4D000000, 0x00000000), floatArrayOf(0f, 0.5f, 1f), Shader.TileMode.CLAMP)
            }
            c.drawRect(fw / 2 - m * 0.08f, 0f, fw / 2 + m * 0.08f, fh, fold)
            c.drawLine(fw / 2, 0f, fw / 2, fh, paint(0x33000000, Paint.Style.STROKE, maxOf(1f, m * 0.0015f)))
            val folio = mono(0x80000000.toInt(), m * 0.018f)
            c.drawText("12", m * 0.08f, fh - m * 0.035f, folio)
            c.drawText("13", fw - m * 0.08f - folio.measureText("13"), fh - m * 0.035f, folio)
        }
        "swiss" -> {
            c.drawColor(0xFFF2F1EC.toInt())
            c.drawRect(0f, 0f, fw, m * 0.014f, paint(0xFFE4322B.toInt()))
            val num = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF111111.toInt(); textSize = m * 0.04f; typeface = Typeface.create(Typeface.SANS_SERIF, Typeface.BOLD) }
            val rule = paint(0xFF111111.toInt(), Paint.Style.STROKE, maxOf(1f, m * 0.002f))
            bs.forEachIndexed { i, b ->
                c.drawLine(b.x, b.y - m * 0.055f, b.x + b.w, b.y - m * 0.055f, rule)
                c.drawText("%02d".format(i + 1), b.x, b.y - m * 0.012f, num)
            }
            c.drawCircle(fw - m * 0.07f, fh - m * 0.06f, m * 0.018f, paint(0xFFE4322B.toInt()))
        }
        "cinema" -> {
            c.drawColor(0xFF0B0B0B.toInt())
            val stamp = mono(0x99FFFFFF.toInt(), m * 0.016f)
            bs.forEachIndexed { i, b -> c.drawText("SCENE %02d   00:%02d:%02d".format(i + 1, 4 + i * 3, (17 * i + 8) % 60), b.x, b.y + b.h + m * 0.032f, stamp) }
        }
        "orbit" -> {
            // warm sand, and the thin lines the circles travel on
            c.drawColor(0xFFEDE6DC.toInt())
            val line = paint(0x33000000, Paint.Style.STROKE, maxOf(1f, m * 0.0018f))
            bs.firstOrNull()?.let { hero ->
                val cx = hero.x + hero.w / 2
                val cy = hero.y + hero.h / 2
                c.drawCircle(cx, cy, hero.w / 2 + m * 0.03f, line)
                if (bs.size > 1) c.drawCircle(cx, cy, m * ORBIT, line)
                c.drawCircle(cx + (hero.w / 2 + m * 0.03f) * 0.7071f, cy - (hero.w / 2 + m * 0.03f) * 0.7071f, m * 0.008f, paint(0xFF1D1B18.toInt()))
            }
            bs.drop(1).forEach { b -> c.shadow(b.rect(), b.w / 2, m * 0.02f, m * 0.008f, 0x26) }
        }
        else -> c.drawColor(0xFFFFFFFF.toInt())
    }
}
