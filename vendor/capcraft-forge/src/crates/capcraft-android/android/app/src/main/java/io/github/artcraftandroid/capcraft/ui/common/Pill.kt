package io.github.artcraftandroid.capcraft.ui.common

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.artcraftandroid.capcraft.ui.Palette
import io.github.artcraftandroid.capcraft.ui.Type

/**
 * The panels' one rounded chip: lit when [on], dimmed when [dim]. A [choice] is a selectable option to a
 * screen reader; otherwise it is a plain button. With [icon] it shows the icon, named by [description].
 */
@Composable
fun Pill(
    label: String,
    on: Boolean,
    modifier: Modifier = Modifier,
    icon: ImageVector? = null,
    description: String? = null,
    choice: Boolean = true,
    dim: Boolean = false,
    onClick: () -> Unit,
) {
    Box(
        modifier.minimumInteractiveComponentSize().heightIn(min = 32.dp).clip(RoundedCornerShape(16.dp))
            .background(if (on) Palette.Accent else if (dim) Palette.Disabled else Palette.DockBack)
            .then(if (choice) Modifier.selectable(selected = on, role = Role.Button, onClick = onClick) else Modifier.clickable(role = Role.Button, onClick = onClick))
            .padding(horizontal = 14.dp),
        contentAlignment = Alignment.Center,
    ) {
        if (icon != null) Icon(icon, contentDescription = description, tint = Palette.Text, modifier = Modifier.size(18.dp))
        else Text(label, style = Type.Small.copy(color = if (on) Palette.OnAccent else Palette.Text, fontSize = 13.sp), maxLines = 1)
    }
}

/** Colours to pick from. */
internal val PICK_COLOURS = listOf(
    "#ffffff", "#f4e9d8", "#ffd60a", "#ff9230", "#ee2222", "#ff4fa3", "#7c5cff", "#0a84ff", "#34c759", "#9ad7c4", "#2e2e30", "#000000",
)

/** What a screen reader calls a colour dot. */
internal fun colourName(hex: String): String = when (hex.lowercase()) {
    "#ffffff" -> "White"
    "#000000" -> "Black"
    "#f4e9d8" -> "Cream"
    "#ffd60a" -> "Yellow"
    "#ff9230" -> "Orange"
    "#ee2222" -> "Red"
    "#ff4fa3" -> "Pink"
    "#7c5cff" -> "Purple"
    "#0a84ff" -> "Blue"
    "#34c759", "#22c55e" -> "Green"
    "#141416", "#2e2e30" -> "Charcoal"
    "#9ad7c4" -> "Mint"
    else -> "Colour $hex"
}

/** Colours as dots to tap; the one in use ringed. */
@Composable
fun Swatches(title: String, now: String, onPick: (String) -> Unit) {
    // a colour of its own first, so it shows as chosen; none (a blur or picture behind) adds nothing
    val all = (listOfNotNull(now.lowercase().takeIf { it.isNotEmpty() }) + PICK_COLOURS).distinct()
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title, style = Type.Small.copy(color = Palette.TextSecondary), modifier = Modifier.width(70.dp))
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            all.forEach { hex ->
                val color = runCatching { Color(android.graphics.Color.parseColor(hex)) }.getOrDefault(Color.White)
                val on = hex.equals(now, ignoreCase = true)
                Box(
                    Modifier.minimumInteractiveComponentSize()
                        .semantics { contentDescription = colourName(hex) }
                        .selectable(selected = on, role = Role.RadioButton) { onPick(hex) },
                    contentAlignment = Alignment.Center,
                ) {
                    Box(
                        Modifier.size(30.dp).clip(androidx.compose.foundation.shape.CircleShape)
                            .background(if (on) Palette.Accent else Color.Transparent).padding(3.dp)
                            .clip(androidx.compose.foundation.shape.CircleShape).background(color),
                    )
                }
            }
        }
    }
}
