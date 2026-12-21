package io.github.artcraftandroid.capcraft.ui.editor.panels

import org.junit.Assert.assertEquals
import org.junit.Test

class CollageDividersTest {
    private fun near(a: Float, b: Float) = assertEquals(a, b, 0.001f)

    @Test fun twoByTwoHasOneLineEachWay() {
        val d = collageDividers(collageLayouts(4)[0]) // rows(2, 2)
        assertEquals(2, d.size)
        assertEquals(1, d.count { it.across && kotlin.math.abs(it.at - 0.5f) < 0.001f })
        assertEquals(1, d.count { !it.across && kotlin.math.abs(it.at - 0.5f) < 0.001f })
    }

    @Test fun movingALineResizesBothSidesAndKeepsTheFrameFull() {
        val cells = collageLayouts(2)[1] // rows(2): side by side
        val line = collageDividers(cells).single()
        val moved = moveDivider(cells, line, 0.7f)
        near(0.7f, moved[0].w)
        near(0.7f, moved[1].x)
        near(0.3f, moved[1].w)
        near(1f, moved.sumOf { (it.w * it.h).toDouble() }.toFloat())
    }

    @Test fun aLineStopsBeforeACellVanishes() {
        val cells = collageLayouts(2)[1]
        val moved = moveDivider(cells, collageDividers(cells).single(), 1.5f)
        near(0.92f, moved[0].w)
        near(0.08f, moved[1].w)
    }

    @Test fun aRowsLineOnlyMovesItsOwnRow() {
        val cells = collageLayouts(5)[0] // rows(2, 3)
        val top = collageDividers(cells).single { it.across && kotlin.math.abs(it.at - 0.5f) < 0.001f }
        val moved = moveDivider(cells, top, 0.6f)
        near(0.6f, moved[0].w)
        (2..4).forEach { i -> near(cells[i].w, moved[i].w); near(cells[i].x, moved[i].x) }
    }
}
