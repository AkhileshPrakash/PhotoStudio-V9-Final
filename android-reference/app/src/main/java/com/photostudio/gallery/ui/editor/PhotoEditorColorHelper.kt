package com.photostudio.gallery.ui.editor

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Paint
import androidx.core.graphics.createBitmap
import androidx.core.graphics.scale
import kotlin.math.roundToInt

object PhotoEditorColorHelper {

    fun computeScaledDimensions(width: Int, height: Int, maxEdge: Int): Pair<Int, Int> {
        if (maxEdge <= 0 || width <= 0 || height <= 0) return width to height
        val currentMax = maxOf(width, height)
        if (currentMax <= maxEdge) return width to height
        val scale = maxEdge.toDouble() / currentMax.toDouble()
        val newW = (width * scale).roundToInt().coerceAtLeast(1)
        val newH = (height * scale).roundToInt().coerceAtLeast(1)
        return newW to newH
    }

    /**
     * Computes a 4x5 RGBA color matrix combining saturation, contrast, and brightness.
     * - [brightness]: -0.5f .. +0.5f (0f = neutral)
     * - [contrast]: 0.5f .. 1.8f (1f = neutral)
     * - [saturation]: 0f .. 2f (1f = neutral)
     */
    fun buildColorMatrixValues(
        brightness: Float,
        contrast: Float,
        saturation: Float,
    ): FloatArray {
        val c = contrast.coerceIn(0.2f, 2.5f)
        val bOffset = brightness.coerceIn(-1f, 1f) * 255f
        val translate = (1f - c) * 127.5f + bOffset

        val s = saturation.coerceIn(0f, 3f)
        val invSat = 1f - s
        val rWeight = 0.213f * invSat
        val gWeight = 0.715f * invSat
        val bWeight = 0.072f * invSat

        val r0 = rWeight + s
        val g0 = gWeight
        val b0 = bWeight

        val r1 = rWeight
        val g1 = gWeight + s
        val b1 = bWeight

        val r2 = rWeight
        val g2 = gWeight
        val b2 = bWeight + s

        return floatArrayOf(
            c * r0, c * g0, c * b0, 0f, translate,
            c * r1, c * g1, c * b1, 0f, translate,
            c * r2, c * g2, c * b2, 0f, translate,
            0f, 0f, 0f, 1f, 0f,
        )
    }

    fun applyAdjustmentsAndResize(
        src: Bitmap,
        maxEdge: Int,
        brightness: Float,
        contrast: Float,
        saturation: Float,
    ): Bitmap {
        val (targetW, targetH) = computeScaledDimensions(src.width, src.height, maxEdge)
        val resized = if (targetW != src.width || targetH != src.height) {
            src.scale(targetW, targetH, filter = true)
        } else {
            src
        }

        val isNeutral = kotlin.math.abs(brightness) < 0.01f &&
            kotlin.math.abs(contrast - 1f) < 0.01f &&
            kotlin.math.abs(saturation - 1f) < 0.01f
        if (isNeutral) return resized

        val out = createBitmap(resized.width, resized.height, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(out)
        val cm = ColorMatrix(buildColorMatrixValues(brightness, contrast, saturation))
        val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            colorFilter = ColorMatrixColorFilter(cm)
        }
        canvas.drawBitmap(resized, 0f, 0f, paint)
        return out
    }
}
