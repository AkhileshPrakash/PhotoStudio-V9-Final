package com.photostudio.gallery.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.Palette
import androidx.compose.material.icons.outlined.RestartAlt
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.AccentColorOption
import com.photostudio.core.model.AppThemeMode
import com.photostudio.core.model.CardStyleOption
import com.photostudio.core.model.CornerRadiusOption
import com.photostudio.core.model.IconStyleOption
import com.photostudio.core.model.TextScaleOption
import com.photostudio.core.security.AppPreferences
import com.photostudio.gallery.R
import com.photostudio.gallery.ui.designsystem.GlassCard
import com.photostudio.gallery.ui.designsystem.GlassPanel
import com.photostudio.gallery.ui.designsystem.MetricCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.designsystem.PhotoStudioTonalButton
import com.photostudio.gallery.ui.designsystem.SelectionPill
import com.photostudio.gallery.ui.theme.BrandLimeGreen
import com.photostudio.gallery.ui.theme.ChampagneGold
import com.photostudio.gallery.ui.theme.CoralTerracotta
import com.photostudio.gallery.ui.theme.EmeraldTeal
import com.photostudio.gallery.ui.theme.GoldenTaupe
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.theme.PhotoStudioMonoStyle
import com.photostudio.gallery.ui.theme.PhotoStudioTheme
import com.photostudio.gallery.ui.theme.SlateBlue
import com.photostudio.gallery.ui.theme.WarmAmber
import com.photostudio.gallery.ui.theme.buildColorScheme

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ThemeStudioSection(
    preferences: AppPreferences,
    appCallbacks: RootAppCallbacks,
    modifier: Modifier = Modifier,
) {
    var showResetConfirm by rememberSaveable { mutableStateOf(false) }

    if (showResetConfirm) {
        AlertDialog(
            onDismissRequest = { showResetConfirm = false },
            title = { Text("Reset Theme to Default?") },
            text = {
                Text("Restore Midnight Glass, Lime Green accent, rounded surfaces, and default typography scale. Your gallery, sync, pairing, and Private Vault data will not be affected.")
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        showResetConfirm = false
                        appCallbacks.onResetThemeDefaults()
                    },
                ) {
                    Text(stringResource(R.string.dialog_confirm))
                }
            },
            dismissButton = {
                TextButton(onClick = { showResetConfirm = false }) {
                    Text(stringResource(R.string.dialog_cancel))
                }
            },
        )
    }

    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        PhotoStudioSectionHeader(
            title = "Live Theme & Bento Preview",
            subtitle = "${preferences.themeMode.displayName} • ${preferences.accentColor.displayName}",
        )

        LiveThemeMiniPreview(preferences = preferences)

        PhotoStudioTonalButton(
            text = "Reset to Midnight Glass Default",
            icon = Icons.Outlined.RestartAlt,
            onClick = { showResetConfirm = true },
            modifier = Modifier.testTag("settings_theme_reset_button"),
        )

        val presets = AppThemeMode.entries.filter { it != AppThemeMode.FOLLOW_SYSTEM }
        PhotoStudioSectionHeader(title = "Theme Presets (${presets.size})")
        LazyRow(
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            items(presets, key = { it.name }) { mode ->
                ThemePresetChipCard(
                    mode = mode,
                    accent = preferences.accentColor,
                    selected = preferences.themeMode == mode,
                    preferences = preferences,
                    onClick = { appCallbacks.onThemeSelected(mode) },
                )
            }
        }

        SelectionPill(
            label = "Follow Device Dark / Light Mode",
            icon = Icons.Outlined.AutoAwesome,
            selected = preferences.themeMode == AppThemeMode.FOLLOW_SYSTEM,
            onClick = { appCallbacks.onThemeSelected(AppThemeMode.FOLLOW_SYSTEM) },
        )

        PhotoStudioSectionHeader(title = "Accent Color (${AccentColorOption.entries.size})")
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            AccentColorOption.entries.forEach { accent ->
                val swatch = accentColorSwatch(accent)
                FilterChip(
                    selected = preferences.accentColor == accent,
                    onClick = { appCallbacks.onAccentSelected(accent) },
                    leadingIcon = {
                        Box(
                            modifier = Modifier
                                .size(14.dp)
                                .clip(CircleShape)
                                .background(swatch),
                        )
                    },
                    label = { Text(accent.displayName) },
                )
            }
        }

        if (preferences.themeMode == AppThemeMode.CUSTOM) {
            CustomThemeColorEditor(
                preferences = preferences,
                onApply = appCallbacks.onCustomColorsChanged,
            )
        }

        PhotoStudioSectionHeader(title = "Surface, Corners & Icons")
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            CardStyleOption.entries.forEach { style ->
                FilterChip(
                    selected = preferences.cardStyle == style,
                    onClick = { appCallbacks.onCardStyleSelected(style) },
                    label = { Text("${style.label} Cards") },
                )
            }
        }

        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            CornerRadiusOption.entries.forEach { radius ->
                FilterChip(
                    selected = preferences.cornerRadius == radius,
                    onClick = { appCallbacks.onCornerRadiusSelected(radius) },
                    label = { Text("${radius.label} (${radius.cardRadiusDp}dp)") },
                )
            }
            IconStyleOption.entries.forEach { iconOpt ->
                FilterChip(
                    selected = preferences.iconStyle == iconOpt,
                    onClick = { appCallbacks.onIconStyleSelected(iconOpt) },
                    label = { Text("${iconOpt.label} Icons") },
                )
            }
        }

        PhotoStudioSectionHeader(title = "Typography Scale")
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            TextScaleOption.entries.forEach { scale ->
                FilterChip(
                    selected = preferences.textScale == scale,
                    onClick = { appCallbacks.onTextScaleSelected(scale) },
                    label = { Text("${scale.label} Text") },
                )
            }
        }
    }
}

@Composable
private fun LiveThemeMiniPreview(preferences: AppPreferences) {
    PhotoStudioTheme(
        themeMode = preferences.themeMode,
        accentColor = preferences.accentColor,
        visualEffectsMode = preferences.visualEffectsMode,
        cardStyle = preferences.cardStyle,
        cornerRadius = preferences.cornerRadius,
        iconStyle = preferences.iconStyle,
        gridSpacing = preferences.gridSpacing,
        navigationStyle = preferences.navigationStyle,
        animationIntensity = preferences.animationIntensity,
        textScale = preferences.textScale,
        hapticsEnabled = preferences.hapticsEnabled,
        compactLayout = preferences.compactLayout,
        customPrimaryArgb = preferences.customPrimaryArgb,
        customAccentArgb = preferences.customAccentArgb,
        customBackgroundArgb = preferences.customBackgroundArgb,
        customSurfaceArgb = preferences.customSurfaceArgb,
    ) {
        Surface(
            color = MaterialTheme.colorScheme.background,
            shape = RoundedCornerShape(PhotoStudioDesign.tokens.outerFrameRadius),
            border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(
                modifier = Modifier.padding(14.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column {
                        Text(
                            text = "PhotoStudio Bento",
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.Bold,
                        )
                        Text(
                            text = "${PhotoStudioDesign.tokens.resolvedEffects.name.replace('_', ' ')} • ${preferences.navigationStyle.label}",
                            style = PhotoStudioMonoStyle,
                            color = MaterialTheme.colorScheme.primary,
                        )
                    }
                    PhotoStudioStatusBadge(
                        label = "Glass Ready",
                        color = PhotoStudioDesign.tokens.status.success,
                    )
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    MetricCard(
                        label = "Selection",
                        value = "Active",
                        selected = true,
                        modifier = Modifier.weight(1f),
                    )
                    MetricCard(
                        label = "Surface",
                        value = preferences.cardStyle.label,
                        modifier = Modifier.weight(1f),
                    )
                }

                GlassPanel(
                    isNav = true,
                    cornerRadius = 999.dp,
                    contentPadding = PaddingValues(horizontal = 8.dp, vertical = 6.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceEvenly,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        SelectionPill(label = "Gallery", selected = true, onClick = {})
                        Text("Albums", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Text("PC", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Text("More", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
        }
    }
}

@Composable
private fun ThemePresetChipCard(
    mode: AppThemeMode,
    accent: AccentColorOption,
    selected: Boolean,
    preferences: AppPreferences,
    onClick: () -> Unit,
) {
    val scheme = remember(mode, accent, preferences.customPrimaryArgb, preferences.customBackgroundArgb) {
        buildColorScheme(
            mode = mode,
            accentOption = accent,
            customPrimary = Color(preferences.customPrimaryArgb.toInt()),
            customAccent = Color(preferences.customAccentArgb.toInt()),
            customBackground = Color(preferences.customBackgroundArgb.toInt()),
            customSurface = Color(preferences.customSurfaceArgb.toInt()),
        )
    }

    Column(
        modifier = Modifier
            .width(116.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(scheme.background)
            .border(
                width = if (selected) 2.dp else 1.dp,
                color = if (selected) scheme.primary else scheme.outlineVariant,
                shape = RoundedCornerShape(16.dp),
            )
            .clickable(onClick = onClick)
            .padding(10.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                Box(modifier = Modifier.size(12.dp).clip(CircleShape).background(scheme.primary))
                Box(modifier = Modifier.size(12.dp).clip(CircleShape).background(scheme.secondary))
                Box(modifier = Modifier.size(12.dp).clip(CircleShape).background(scheme.surfaceVariant))
            }
            if (selected) {
                Icon(
                    imageVector = Icons.Outlined.Check,
                    contentDescription = "Selected",
                    tint = scheme.primary,
                    modifier = Modifier.size(14.dp),
                )
            }
        }
        Text(
            text = mode.displayName,
            style = MaterialTheme.typography.labelMedium,
            color = scheme.onBackground,
            fontWeight = FontWeight.SemiBold,
            maxLines = 1,
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun CustomThemeColorEditor(
    preferences: AppPreferences,
    onApply: (Long, Long, Long, Long) -> Unit,
) {
    var primaryHue by remember(preferences.customPrimaryArgb) { mutableFloatStateOf(88f) }
    var darkSurface by remember(preferences.customBackgroundArgb) {
        mutableFloatStateOf(if (preferences.customBackgroundArgb == 0xFFFAFAFAL) 1f else 0f)
    }

    val presetBases = listOf(
        "Midnight Blue-Grey" to Pair(0xFF0A101AL, 0xFF152030L),
        "Warm Obsidian" to Pair(0xFF13110CL, 0xFF1E1A12L),
        "Soft Ivory" to Pair(0xFFFDFCEFL, 0xFFFFFFFFL),
        "Clean Paper" to Pair(0xFFF7F8FAL, 0xFFFFFFFFL),
    )

    GlassCard(modifier = Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(Icons.Outlined.Palette, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
            Text("Custom Palette Studio", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
        }
        Text("Base Canvas", style = MaterialTheme.typography.labelMedium)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            presetBases.forEach { (label, pair) ->
                FilterChip(
                    selected = preferences.customBackgroundArgb == pair.first,
                    onClick = {
                        darkSurface = if (label.contains("Ivory") || label.contains("Paper")) 1f else 0f
                        onApply(preferences.customPrimaryArgb, preferences.customAccentArgb, pair.first, pair.second)
                    },
                    label = { Text(label) },
                )
            }
        }

        val previewPrimary = Color.hsv(primaryHue, 0.76f, if (darkSurface > 0.5f) 0.52f else 0.90f)
        val previewAccent = Color.hsv((primaryHue + 110f) % 360f, 0.60f, 0.85f)

        Text(
            text = "Primary Hue: ${primaryHue.toInt()}° • #${Integer.toHexString(previewPrimary.toArgb()).uppercase().takeLast(6)}",
            style = PhotoStudioMonoStyle,
        )
        Slider(
            value = primaryHue,
            onValueChange = { primaryHue = it },
            valueRange = 0f..360f,
        )
        PhotoStudioPrimaryButton(
            text = "Apply Custom Palette",
            onClick = {
                onApply(
                    previewPrimary.toArgb().toLong() and 0xFFFFFFFFL,
                    previewAccent.toArgb().toLong() and 0xFFFFFFFFL,
                    preferences.customBackgroundArgb,
                    preferences.customSurfaceArgb,
                )
            },
        )
    }
}

private fun accentColorSwatch(option: AccentColorOption): Color = when (option) {
    AccentColorOption.LIME_GREEN -> BrandLimeGreen
    AccentColorOption.GOLDEN_TAUPE -> GoldenTaupe
    AccentColorOption.WARM_AMBER -> WarmAmber
    AccentColorOption.CHAMPAGNE_GOLD -> ChampagneGold
    AccentColorOption.SLATE_BLUE -> SlateBlue
    AccentColorOption.EMERALD_TEAL -> EmeraldTeal
    AccentColorOption.CORAL_TERRACOTTA -> CoralTerracotta
}
