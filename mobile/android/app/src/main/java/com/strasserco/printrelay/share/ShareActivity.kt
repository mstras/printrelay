@file:OptIn(ExperimentalMaterial3Api::class)

package com.strasserco.printrelay.share

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Print
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.IntentCompat
import androidx.core.content.pm.ShortcutManagerCompat
import com.strasserco.printrelay.PrintRelayApp
import com.strasserco.printrelay.data.PrintFile
import com.strasserco.printrelay.data.PrintOptions
import com.strasserco.printrelay.ui.MainActivity
import com.strasserco.printrelay.ui.OptionsEditor
import com.strasserco.printrelay.ui.PrintRelayTheme
import com.strasserco.printrelay.ui.PrinterPickerSheet
import com.strasserco.printrelay.ui.PrinterRow
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.io.File

/** Share sheet → PrintRelay: choose a printer and print without opening the app. */
class ShareActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val files = readFiles(intent)
        val presetPrinter = DirectShare.printerId(intent.getStringExtra(ShortcutManagerCompat.EXTRA_SHORTCUT_ID))
        setContent { PrintRelayTheme { ShareSheet(files, presetPrinter) { finish() } } }
    }

    private fun readFiles(i: Intent): List<PrintFile> {
        val r = contentResolver
        val uris: List<Uri> = when (i.action) {
            Intent.ACTION_SEND_MULTIPLE -> IntentCompat.getParcelableArrayListExtra(i, Intent.EXTRA_STREAM, Uri::class.java).orEmpty()
            Intent.ACTION_VIEW -> listOfNotNull(i.data)
            else -> listOfNotNull(IntentCompat.getParcelableExtra(i, Intent.EXTRA_STREAM, Uri::class.java))
        }
        if (uris.isNotEmpty()) return uris.map { PrintFile.from(r, it, i.type) }
        // Plain text shared as a string → a .txt file
        val text = i.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString() ?: return emptyList()
        val f = File(cacheDir, "Shared text.txt").apply { writeText(text) }
        return listOf(PrintFile(f.name, "text/plain", f.length()) { f.inputStream() })
    }
}

@Composable
private fun ShareSheet(files: List<PrintFile>, presetPrinter: String?, close: () -> Unit) {
    val app = PrintRelayApp.instance
    val state = app.state
    val scope = rememberCoroutineScope()
    val sheet = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var selected by remember { mutableStateOf(presetPrinter ?: app.store.lastPrinterId) }
    var options by remember { mutableStateOf(PrintOptions()) }
    var picking by remember { mutableStateOf(false) }
    var progress by remember { mutableStateOf<Float?>(null) }
    var done by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) { if (state.signedIn) state.refreshPrinters() }
    val printers = state.printers
    val printer = printers.firstOrNull { it.id == selected } ?: printers.firstOrNull { it.isDefault } ?: printers.firstOrNull()

    ModalBottomSheet(onDismissRequest = close, sheetState = sheet) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
            Row(Modifier.padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.Print, null, tint = MaterialTheme.colorScheme.primary)
                Spacer(Modifier.width(8.dp))
                Text("PrintRelay", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
            }
            when {
                !state.signedIn -> Column(Modifier.padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("Open PrintRelay once and sign in, then share to it from any app.", textAlign = TextAlign.Center)
                    Spacer(Modifier.height(12.dp))
                    Button(onClick = {
                        app.startActivity(android.content.Intent(app, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                        close()
                    }) { Text("Open PrintRelay") }
                }
                files.isEmpty() -> Text("There's nothing here PrintRelay can print.", Modifier.padding(24.dp))
                done != null -> Column(Modifier.fillMaxWidth().padding(28.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Icon(Icons.Filled.CheckCircle, null, Modifier.size(56.dp), tint = Color(0xFF22A55A))
                    Spacer(Modifier.height(10.dp))
                    Text(done!!, textAlign = TextAlign.Center, fontWeight = FontWeight.SemiBold)
                }
                else -> {
                    Card(Modifier.fillMaxWidth().padding(16.dp)) {
                        files.forEach { f ->
                            Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                                Icon(Icons.Filled.Description, null, tint = MaterialTheme.colorScheme.primary)
                                Spacer(Modifier.width(10.dp))
                                Text(f.name, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                    Card(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
                        if (printer != null) Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.weight(1f)) { PrinterRow(printer) { picking = true } }
                            Icon(Icons.Filled.KeyboardArrowRight, null, Modifier.padding(end = 12.dp))
                        } else Text("No printers available", Modifier.padding(16.dp))
                        printer?.let {
                            Text("  ${it.connector.name}", Modifier.padding(start = 12.dp, bottom = 10.dp),
                                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                    Spacer(Modifier.height(8.dp))
                    OptionsEditor(options, printer, { options = it }, showPages = false)
                    error?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(16.dp)) }
                    progress?.let { LinearProgressIndicator({ it }, Modifier.fillMaxWidth().padding(16.dp)) }
                    Row(Modifier.fillMaxWidth().padding(16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        TextButton(onClick = close, Modifier.weight(1f)) { Text("Cancel") }
                        Button(
                            enabled = printer != null && progress == null,
                            modifier = Modifier.weight(2f).height(48.dp),
                            onClick = {
                                val p = printer ?: return@Button
                                progress = 0f; error = null
                                scope.launch {
                                    try {
                                        var title = ""
                                        files.forEachIndexed { i, f ->
                                            val job = app.api.submit(f, p.id, options) { x -> progress = (i + x) / files.size }
                                            title = job.title ?: f.name
                                        }
                                        app.store.lastPrinterId = p.id
                                        DirectShare.publish(app, state.printers, p.id)
                                        done = "Sent ${if (files.size == 1) title else "${files.size} documents"} to ${p.displayName} · ${p.connector.name}"
                                        delay(1300)
                                        close()
                                    } catch (e: Exception) {
                                        error = e.message ?: "Couldn't send"
                                        progress = null
                                    }
                                }
                            },
                        ) { Text(if (progress != null) "Sending…" else "Print", fontWeight = FontWeight.Bold) }
                    }
                }
            }
        }
    }
    if (picking) PrinterPickerSheet(printers, printer?.id, { selected = it.id; picking = false }) { picking = false }
}
