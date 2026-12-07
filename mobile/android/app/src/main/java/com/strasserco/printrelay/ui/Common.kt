@file:OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)

package com.strasserco.printrelay.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Place
import androidx.compose.material.icons.filled.Print
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.strasserco.printrelay.data.Job
import com.strasserco.printrelay.data.Printer
import com.strasserco.printrelay.data.byLocation

private val Brand = Color(0xFF3B6CF6)
private val Indigo = Color(0xFF4F46E5)

private val Light: ColorScheme = lightColorScheme(
    primary = Brand, onPrimary = Color.White, primaryContainer = Color(0xFFDDE6FF), onPrimaryContainer = Color(0xFF0B1F66),
    secondary = Indigo, background = Color(0xFFF6F7FB), surface = Color.White, surfaceVariant = Color(0xFFEEF1F7),
)
private val Dark: ColorScheme = darkColorScheme(
    primary = Color(0xFF7DA2FF), onPrimary = Color(0xFF00205E), primaryContainer = Color(0xFF1E3A8A), onPrimaryContainer = Color(0xFFDDE6FF),
    secondary = Color(0xFF9C8CFF), background = Color(0xFF0E1117), surface = Color(0xFF171B24), surfaceVariant = Color(0xFF222837),
)

@Composable
fun PrintRelayTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (isSystemInDarkTheme()) Dark else Light, content = content)
}

fun stateColor(state: String, online: Boolean = true): Color = when {
    !online -> Color.Gray
    state in setOf("idle", "done") -> Color(0xFF22A55A)
    state in setOf("printing", "queued", "dispatched") -> Color(0xFFE08A00)
    state in setOf("stopped", "failed") -> Color(0xFFDC2626)
    else -> Color.Gray
}

@Composable
fun StatusDot(state: String, online: Boolean = true) {
    Box(Modifier.size(9.dp).clip(CircleShape).background(stateColor(state, online)))
}

@Composable
fun PrinterRow(p: Printer, selected: Boolean = false, onLongClick: (() -> Unit)? = null, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().combinedClickable(onClick = onClick, onLongClick = onLongClick).padding(horizontal = 16.dp, vertical = 10.dp)
            .alpha(if (p.online) 1f else 0.55f),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            Modifier.size(40.dp).clip(RoundedCornerShape(10.dp)).background(MaterialTheme.colorScheme.primary.copy(alpha = 0.12f)),
            contentAlignment = Alignment.Center,
        ) { Icon(Icons.Filled.Print, null, tint = MaterialTheme.colorScheme.primary) }
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(p.displayName, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                if (p.isDefault) {
                    Spacer(Modifier.width(6.dp))
                    Icon(Icons.Filled.Star, "Default", Modifier.size(14.dp), tint = Color(0xFFF5B400))
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                StatusDot(p.state, p.online)
                Spacer(Modifier.width(6.dp))
                Text(p.statusText, style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
        if (selected) Icon(Icons.Filled.CheckCircle, "Selected", tint = MaterialTheme.colorScheme.primary)
    }
}

@Composable
fun LocationHeader(name: String, address: String?, online: Boolean) {
    Row(
        Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.background).padding(start = 16.dp, end = 16.dp, top = 14.dp, bottom = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Filled.Place, null, Modifier.size(16.dp), tint = MaterialTheme.colorScheme.primary)
        Spacer(Modifier.width(6.dp))
        Text(name, style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.Bold)
        address?.takeIf { it.isNotBlank() }?.let {
            Text("  ·  $it", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Spacer(Modifier.weight(1f))
        if (!online) Text("Offline", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/** Printers grouped by location, for LazyColumn. */
fun LazyListScope.printerGroups(printers: List<Printer>, selectedId: String? = null, onClick: (Printer) -> Unit) {
    printers.byLocation().forEach { (loc, list) ->
        item(key = "h-${loc.id}") { LocationHeader(loc.name, loc.address, list.any { it.online }) }
        items(list, key = { it.id }) { p -> PrinterRow(p, selected = p.id == selectedId) { onClick(p) } }
    }
}

@Composable
fun StatePill(job: Job) {
    val c = when (job.state) {
        "done" -> Color(0xFF22A55A); "failed" -> Color(0xFFDC2626); "canceled" -> Color.Gray; else -> Color(0xFFE08A00)
    }
    Text(
        job.stateText, color = c, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold,
        modifier = Modifier.clip(RoundedCornerShape(50)).background(c.copy(alpha = 0.14f)).padding(horizontal = 9.dp, vertical = 3.dp),
    )
}

/** A labelled dropdown for small option sets. */
@Composable
fun <T> OptionPicker(label: String, value: T, options: List<T>, text: (T) -> String, onChange: (T) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label)
        Box {
            OutlinedButton(onClick = { open = true }) { Text(text(value)) }
            DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
                options.forEach { o -> DropdownMenuItem(text = { Text(text(o)) }, onClick = { onChange(o); open = false }) }
            }
        }
    }
}
