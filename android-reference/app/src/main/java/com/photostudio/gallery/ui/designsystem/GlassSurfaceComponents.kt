package com.photostudio.gallery.ui.designsystem

import android.os.Build
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SheetState
import androidx.compose.material3.Surface
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.photostudio.core.model.CardStyleOption
import com.photostudio.gallery.ui.theme.MidnightBorderTint
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.theme.ResolvedVisualEffectsMode
import com.photostudio.gallery.ui.theme.accessibleForeground
import com.photostudio.gallery.ui.theme.compositeOver
import com.photostudio.gallery.ui.theme.wcagContrastRatio

@Composable
fun resolvedGlassContentColor(
    containerColor: Color,
    preferredColor: Color? = null,
): Color {
    val colors = MaterialTheme.colorScheme
    val effectiveBg = compositeOver(containerColor, colors.background)
    val preferred = preferredColor ?: colors.onSurface
    return if (wcagContrastRatio(preferred, effectiveBg) >= 4.5f) {
        preferred
    } else {
        accessibleForeground(effectiveBg)
    }
}

@Composable
fun GlassBackdropCanvas(
    modifier: Modifier = Modifier,
    content: @Composable BoxScope.() -> Unit,
) {
    val tokens = PhotoStudioDesign.tokens
    val colors = MaterialTheme.colorScheme
    val canvasFg = resolvedGlassContentColor(colors.background, preferredColor = colors.onBackground)
    val topOrbColor = if (tokens.isDark) {
        colors.secondary.copy(alpha = if (tokens.isMidnightGlass) 0.14f else 0.08f)
    } else {
        colors.primary.copy(alpha = 0.07f)
    }
    val bottomOrbColor = colors.primary.copy(
        alpha = when (tokens.resolvedEffects) {
            ResolvedVisualEffectsMode.PREMIUM_GLASS -> if (tokens.isDark) 0.12f else 0.06f
            ResolvedVisualEffectsMode.BALANCED_GLASS -> if (tokens.isDark) 0.07f else 0.04f
            ResolvedVisualEffectsMode.PERFORMANCE -> 0f
        },
    )

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    colors = listOf(
                        colors.background,
                        colors.surfaceContainerLow,
                        colors.background,
                    ),
                ),
            ),
    ) {
        if (tokens.resolvedEffects != ResolvedVisualEffectsMode.PERFORMANCE) {
            val orbBlurModifier = if (
                tokens.resolvedEffects == ResolvedVisualEffectsMode.PREMIUM_GLASS &&
                Build.VERSION.SDK_INT >= Build.VERSION_CODES.S
            ) {
                Modifier.blur(56.dp)
            } else {
                Modifier
            }
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .then(orbBlurModifier),
            ) {
                Box(
                    modifier = Modifier
                        .size(280.dp)
                        .align(Alignment.TopEnd)
                        .offset(x = 76.dp, y = (-52).dp)
                        .clip(CircleShape)
                        .background(
                            Brush.radialGradient(
                                colors = listOf(topOrbColor, Color.Transparent),
                            ),
                        ),
                )
                Box(
                    modifier = Modifier
                        .size(260.dp)
                        .align(Alignment.BottomStart)
                        .offset(x = (-84).dp, y = 44.dp)
                        .clip(CircleShape)
                        .background(
                            Brush.radialGradient(
                                colors = listOf(bottomOrbColor, Color.Transparent),
                            ),
                        ),
                )
            }
        }
        CompositionLocalProvider(LocalContentColor provides canvasFg) {
            Box(modifier = Modifier.fillMaxSize(), content = content)
        }
    }
}

@Composable
fun glassContainerColor(
    isSecondary: Boolean = false,
    isNav: Boolean = false,
    selected: Boolean = false,
    overrideColor: Color? = null,
): Color {
    if (overrideColor != null) return overrideColor
    val tokens = PhotoStudioDesign.tokens
    val colors = MaterialTheme.colorScheme
    val base = when {
        selected -> colors.primaryContainer
        isNav -> colors.surfaceContainerLow
        isSecondary -> colors.surfaceContainerHigh
        else -> colors.surface
    }
    val alpha = when {
        tokens.cardStyle == CardStyleOption.FLAT && !isNav -> 0.96f
        isNav -> tokens.glassNavAlpha
        isSecondary -> tokens.glassSecondarySurfaceAlpha
        else -> tokens.glassPrimarySurfaceAlpha
    }
    return base.copy(alpha = alpha)
}

@Composable
fun glassBorderStroke(
    selected: Boolean = false,
    width: Dp = 1.dp,
): BorderStroke {
    val tokens = PhotoStudioDesign.tokens
    val colors = MaterialTheme.colorScheme
    val borderColor = when {
        selected -> colors.primary.copy(alpha = if (tokens.isDark) 0.72f else 0.80f)
        tokens.isMidnightGlass -> MidnightBorderTint.copy(alpha = tokens.glassBorderAlpha)
        else -> colors.outlineVariant.copy(alpha = (tokens.glassBorderAlpha * 2.4f).coerceIn(0.18f, 0.55f))
    }
    return BorderStroke(width = width, color = borderColor)
}

@Composable
fun GlassCard(
    modifier: Modifier = Modifier,
    onClick: (() -> Unit)? = null,
    selected: Boolean = false,
    isSecondary: Boolean = false,
    containerColor: Color? = null,
    cornerRadius: Dp = PhotoStudioDesign.tokens.cardCornerRadius,
    contentPadding: PaddingValues = PaddingValues(16.dp),
    verticalArrangement: Arrangement.Vertical = Arrangement.spacedBy(8.dp),
    content: @Composable ColumnScope.() -> Unit,
) {
    val tokens = PhotoStudioDesign.tokens
    val colors = MaterialTheme.colorScheme
    val shape = RoundedCornerShape(cornerRadius)
    val bgColor = glassContainerColor(
        isSecondary = isSecondary,
        selected = selected,
        overrideColor = containerColor,
    )
    val preferredContentColor = when {
        selected -> colors.onPrimaryContainer
        else -> colors.onSurface
    }
    val fgColor = resolvedGlassContentColor(bgColor, preferredColor = preferredContentColor)
    val border = if (tokens.cardStyle == CardStyleOption.FLAT && !selected) {
        BorderStroke(0.5.dp, colors.outlineVariant.copy(alpha = 0.25f))
    } else {
        glassBorderStroke(selected = selected, width = if (selected) 1.25.dp else 1.dp)
    }
    val elevation = when {
        tokens.resolvedEffects == ResolvedVisualEffectsMode.PERFORMANCE -> 0.dp
        tokens.cardStyle == CardStyleOption.ELEVATED -> 6.dp
        tokens.cardStyle == CardStyleOption.TONAL -> 2.dp
        else -> 0.dp
    }
    val cardColors = CardDefaults.cardColors(
        containerColor = bgColor,
        contentColor = fgColor,
    )

    if (onClick != null) {
        Card(
            onClick = onClick,
            shape = shape,
            colors = cardColors,
            border = border,
            elevation = CardDefaults.cardElevation(defaultElevation = elevation),
            modifier = modifier,
        ) {
            CompositionLocalProvider(LocalContentColor provides fgColor) {
                GlassCardHighlightOverlay(
                    shape = shape,
                    contentPadding = contentPadding,
                    verticalArrangement = verticalArrangement,
                    content = content,
                )
            }
        }
    } else {
        Card(
            shape = shape,
            colors = cardColors,
            border = border,
            elevation = CardDefaults.cardElevation(defaultElevation = elevation),
            modifier = modifier,
        ) {
            CompositionLocalProvider(LocalContentColor provides fgColor) {
                GlassCardHighlightOverlay(
                    shape = shape,
                    contentPadding = contentPadding,
                    verticalArrangement = verticalArrangement,
                    content = content,
                )
            }
        }
    }
}

@Composable
private fun GlassCardHighlightOverlay(
    shape: Shape,
    contentPadding: PaddingValues,
    verticalArrangement: Arrangement.Vertical,
    content: @Composable ColumnScope.() -> Unit,
) {
    val tokens = PhotoStudioDesign.tokens
    val sheenBrush = if (tokens.resolvedEffects == ResolvedVisualEffectsMode.PREMIUM_GLASS) {
        Brush.verticalGradient(
            colors = listOf(
                Color.White.copy(alpha = if (tokens.isDark) 0.06f else 0.25f),
                Color.Transparent,
            ),
        )
    } else {
        null
    }

    Column(
        modifier = Modifier
            .clip(shape)
            .then(if (sheenBrush != null) Modifier.background(sheenBrush) else Modifier)
            .padding(contentPadding),
        verticalArrangement = verticalArrangement,
        content = content,
    )
}

@Composable
fun GlassPanel(
    modifier: Modifier = Modifier,
    cornerRadius: Dp = PhotoStudioDesign.tokens.outerFrameRadius,
    isNav: Boolean = false,
    selected: Boolean = false,
    containerColor: Color? = null,
    contentPadding: PaddingValues = PaddingValues(14.dp),
    content: @Composable BoxScope.() -> Unit,
) {
    val colors = MaterialTheme.colorScheme
    val shape = RoundedCornerShape(cornerRadius)
    val bgColor = glassContainerColor(
        isNav = isNav,
        selected = selected,
        overrideColor = containerColor,
    )
    val fgColor = resolvedGlassContentColor(
        bgColor,
        preferredColor = if (selected) colors.onPrimaryContainer else colors.onSurface,
    )
    Surface(
        color = bgColor,
        contentColor = fgColor,
        shape = shape,
        border = glassBorderStroke(selected = selected, width = if (selected) 1.25.dp else 1.dp),
        tonalElevation = 0.dp,
        shadowElevation = if (PhotoStudioDesign.tokens.resolvedEffects == ResolvedVisualEffectsMode.PERFORMANCE) 0.dp else 8.dp,
        modifier = modifier,
    ) {
        CompositionLocalProvider(LocalContentColor provides fgColor) {
            Box(
                modifier = Modifier.padding(contentPadding),
                content = content,
            )
        }
    }
}

@Composable
fun GlassToolbar(
    modifier: Modifier = Modifier,
    contentPadding: PaddingValues = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
    content: @Composable BoxScope.() -> Unit,
) {
    val tokens = PhotoStudioDesign.tokens
    GlassPanel(
        modifier = modifier.fillMaxWidth(),
        cornerRadius = tokens.cardCornerRadius,
        isNav = true,
        contentPadding = contentPadding,
        content = content,
    )
}

@Composable
fun GlassDialog(
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier,
    properties: DialogProperties = DialogProperties(usePlatformDefaultWidth = false),
    content: @Composable ColumnScope.() -> Unit,
) {
    Dialog(onDismissRequest = onDismissRequest, properties = properties) {
        GlassPanel(
            modifier = modifier
                .fillMaxWidth()
                .padding(horizontal = 20.dp),
            cornerRadius = PhotoStudioDesign.tokens.outerFrameRadius,
            isNav = true,
            contentPadding = PaddingValues(20.dp),
        ) {
            Column(
                verticalArrangement = Arrangement.spacedBy(12.dp),
                content = content,
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun GlassBottomSheet(
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier,
    sheetState: SheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    content: @Composable ColumnScope.() -> Unit,
) {
    val tokens = PhotoStudioDesign.tokens
    val container = glassContainerColor(isNav = true)
    val fgColor = resolvedGlassContentColor(container)
    ModalBottomSheet(
        onDismissRequest = onDismissRequest,
        sheetState = sheetState,
        modifier = modifier,
        shape = RoundedCornerShape(topStart = tokens.outerFrameRadius, topEnd = tokens.outerFrameRadius),
        containerColor = container,
        contentColor = fgColor,
        content = {
            CompositionLocalProvider(LocalContentColor provides fgColor) {
                content()
            }
        },
    )
}

@Composable
fun GlassContextMenu(
    expanded: Boolean,
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier,
    content: @Composable ColumnScope.() -> Unit,
) {
    val tokens = PhotoStudioDesign.tokens
    val container = glassContainerColor(isNav = true)
    val fgColor = resolvedGlassContentColor(container)
    DropdownMenu(
        expanded = expanded,
        onDismissRequest = onDismissRequest,
        containerColor = container,
        shape = RoundedCornerShape(tokens.cardCornerRadius),
        border = glassBorderStroke(),
        modifier = modifier,
    ) {
        CompositionLocalProvider(LocalContentColor provides fgColor) {
            content()
        }
    }
}

@Composable
fun BentoGrid(
    items: List<@Composable () -> Unit>,
    modifier: Modifier = Modifier,
    compactColumns: Int = 2,
    mediumColumns: Int = 3,
    expandedColumns: Int = 4,
    spacing: Dp = PhotoStudioDesign.tokens.spacingSm,
) {
    if (items.isEmpty()) return
    BoxWithConstraints(modifier = modifier.fillMaxWidth()) {
        val cols = when {
            maxWidth >= 900.dp -> expandedColumns
            maxWidth >= 600.dp -> mediumColumns
            maxWidth < 340.dp -> 1
            else -> compactColumns
        }.coerceAtLeast(1)

        val rows = items.chunked(cols)
        Column(
            modifier = Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(spacing),
        ) {
            rows.forEach { rowItems ->
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(spacing),
                ) {
                    rowItems.forEach { cell ->
                        Box(modifier = Modifier.weight(1f)) {
                            cell()
                        }
                    }
                    repeat(cols - rowItems.size) {
                        Spacer(modifier = Modifier.weight(1f))
                    }
                }
            }
        }
    }
}

@Composable
fun FloatingActionPanel(
    modifier: Modifier = Modifier,
    selected: Boolean = true,
    content: @Composable () -> Unit,
) {
    val tokens = PhotoStudioDesign.tokens
    GlassPanel(
        modifier = modifier,
        cornerRadius = tokens.outerFrameRadius,
        isNav = true,
        selected = selected,
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
    ) {
        content()
    }
}

@Composable
fun GlassDivider(modifier: Modifier = Modifier) {
    Box(
        modifier = modifier
            .fillMaxWidth()
            .height(1.dp)
            .border(
                width = 0.5.dp,
                color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f),
            ),
    )
}
