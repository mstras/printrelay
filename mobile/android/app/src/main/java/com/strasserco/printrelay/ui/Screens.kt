@file:OptIn(ExperimentalMaterial3Api::class, ExperimentalFoundationApi::class)

package com.strasserco.printrelay.ui

import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Logout
import androidx.compose.material.icons.filled.OpenInBrowser
import androidx.compose.material.icons.filled.Place
import androidx.compose.material.icons.filled.Print
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.strasserco.printrelay.AppState
import com.strasserco.printrelay.PrintRelayApp
import com.strasserco.printrelay.Tab
import com.strasserco.printrelay.data.ColorMode
import com.strasserco.printrelay.data.Job
import com.strasserco.printrelay.data.PrintFile
import com.strasserco.printrelay.data.PrintOptions
import com.strasserco.printrelay.data.Printer
import com.strasserco.printrelay.data.Sides
import com.strasserco.printrelay.data.byLocation
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import android.text.format.DateUtils

// ------------------------------------------------------------------ Printers

@Composable
fun PrintersScreen(state: AppState) {
    val scope = rememberCoroutineScope()
    var search by remember { mutableStateOf("") }
    var menuFor by remember { mutableStateOf<Printer?>(null) }
    val list = state.printers.filter {
        search.isBlank() || "${it.displayName} ${it.connector.name} ${it.location ?: ""}".contains(search, ignoreCase = true)
    }
    Column(Modifier.fillMaxSize()) {
        TopAppBar(title = { Text("Printers") })
        OutlinedTextField(search, { search = it }, Modifier.fillMaxWidth().padding(horizontal = 16.dp),
            placeholder = { Text("Search printers") }, singleLine = true)
        state.error?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(16.dp)) }
        PullToRefreshBox(isRefreshing = state.loading, onRefresh = { scope.launch { state.refreshPrinters() } }, Modifier.fillMaxSize()) {
            if (list.isEmpty() && !state.loading) {
                Text("No printers yet. They appear once a location's connector is running and shared with you.",
                    Modifier.padding(24.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            LazyColumn(Modifier.fillMaxSize()) {
                list.byLocation().forEach { (loc, printers) ->
                    item(key = "h-${loc.id}") { LocationHeader(loc.name, loc.address, printers.any { it.online }) }
                    items(printers, key = { it.id }) { p ->
                        Box {
                            PrinterRow(p, onLongClick = { menuFor = p }) { state.selectedPrinterId = p.id; state.tab = Tab.PRINT }
                            DropdownMenu(expanded = menuFor?.id == p.id, onDismissRequest = { menuFor = null }) {
                                DropdownMenuItem(text = { Text("Print to this printer") }, onClick = {
                                    menuFor = null; state.selectedPrinterId = p.id; state.tab = Tab.PRINT
                                })
                                if (!p.isDefault) DropdownMenuItem(text = { Text("Make my default") }, onClick = {
                                    menuFor = null; scope.launch { state.makeDefault(p) }
                                })
                            }
                        }
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ Print

@Composable
fun PrinterPickerSheet(printers: List<Printer>, selectedId: String?, onPick: (Printer) -> Unit, onDismiss: () -> Unit) {
    ModalBottomSheet(onDismissRequest = onDismiss) {
        Text("Choose printer", style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(start = 16.dp, bottom = 4.dp))
        LazyColumn(Modifier.fillMaxWidth().padding(bottom = 24.dp)) { printerGroups(printers, selectedId) { onPick(it) } }
    }
}

@Composable
fun OptionsEditor(options: PrintOptions, printer: Printer?, onChange: (PrintOptions) -> Unit, showPages: Boolean = true) {
    Column(Modifier.padding(horizontal = 16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Copies", Modifier.weight(1f))
            OutlinedButton(onClick = { onChange(options.copy(copies = (options.copies - 1).coerceAtLeast(1))) }) { Text("−") }
            Text("${options.copies}", Modifier.width(40.dp), fontWeight = FontWeight.Bold,
                textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            OutlinedButton(onClick = { onChange(options.copy(copies = (options.copies + 1).coerceAtMost(99))) }) { Text("+") }
        }
        if (showPages) OutlinedTextField(options.pageRanges, { onChange(options.copy(pageRanges = it)) }, Modifier.fillMaxWidth(),
            label = { Text("Pages") }, placeholder = { Text("All — e.g. 1-3,5") }, singleLine = true)
        if (printer?.supportsDuplex != false)
            OptionPicker("Two-sided", options.sides, Sides.entries, { it.label }) { onChange(options.copy(sides = it)) }
        OptionPicker("Color", options.color, ColorMode.entries, { it.label }) { onChange(options.copy(color = it)) }
        val media = printer?.mediaChoices.orEmpty()
        if (media.isNotEmpty())
            OptionPicker("Paper size", options.media, listOf("") + media, { it.ifEmpty { "Printer default" } }) { onChange(options.copy(media = it)) }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Fit to page", Modifier.weight(1f))
            Switch(options.fitToPage, { onChange(options.copy(fitToPage = it)) })
        }
    }
}

@Composable
fun PrintScreen(state: AppState) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var uri by remember { mutableStateOf<Uri?>(null) }
    var file by remember { mutableStateOf<PrintFile?>(null) }
    var options by remember { mutableStateOf(PrintOptions()) }
    var picking by remember { mutableStateOf(false) }
    var progress by remember { mutableStateOf<Float?>(null) }
    var error by remember { mutableStateOf<String?>(null) }

    fun choose(u: Uri?) {
        u ?: return
        uri = u
        file = PrintFile.from(context.contentResolver, u)
    }
    val docPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { choose(it) }
    val photoPicker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { choose(it) }
    val printer = state.selectedPrinter

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        TopAppBar(title = { Text("Print") })
        SectionTitle("Document")
        Card(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            file?.let { f ->
                Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.Description, null, tint = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(10.dp))
                    Text(f.name, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                    TextButton(onClick = { file = null; uri = null }) { Text("Remove") }
                }
                HorizontalDivider()
            }
            Row(Modifier.padding(8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TextButton(onClick = { docPicker.launch(arrayOf("application/pdf", "image/*", "text/plain", "application/*")) }) {
                    Icon(Icons.Filled.Folder, null); Spacer(Modifier.width(6.dp)); Text("Choose a file")
                }
                TextButton(onClick = { photoPicker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }) {
                    Icon(Icons.Filled.Image, null); Spacer(Modifier.width(6.dp)); Text("Photo")
                }
            }
        }
        SectionTitle("Printer")
        Card(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            if (printer != null) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.weight(1f)) { PrinterRow(printer) { picking = true } }
                    Icon(Icons.Filled.KeyboardArrowRight, null, Modifier.padding(end = 12.dp))
                }
                Row(Modifier.padding(start = 16.dp, bottom = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.Place, null, Modifier.size(14.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
                    Spacer(Modifier.width(4.dp))
                    Text(printer.connector.name, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            } else TextButton(onClick = { picking = true }, Modifier.padding(8.dp)) { Text("Choose a printer") }
        }
        SectionTitle("Options")
        OptionsEditor(options, printer, { options = it })
        error?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(16.dp)) }
        progress?.let { LinearProgressIndicator({ it }, Modifier.fillMaxWidth().padding(16.dp)) }
        Button(
            enabled = file != null && printer != null && progress == null,
            onClick = {
                val f = file ?: return@Button
                val p = printer ?: return@Button
                progress = 0f; error = null
                scope.launch {
                    try {
                        PrintRelayApp.instance.api.submit(f, p.id, options) { progress = it }
                        file = null; uri = null; options = PrintOptions()
                        state.refreshJobs()
                        state.tab = Tab.JOBS
                    } catch (e: Exception) { error = e.message ?: "Couldn't send the file" }
                    progress = null
                }
            },
            modifier = Modifier.fillMaxWidth().padding(16.dp).height(52.dp),
        ) { Icon(Icons.Filled.Print, null); Spacer(Modifier.width(8.dp)); Text(if (progress != null) "Sending…" else "Print") }
    }
    if (picking) PrinterPickerSheet(state.printers, printer?.id, { state.selectedPrinterId = it.id; picking = false }) { picking = false }
}

// ------------------------------------------------------------------ Jobs

@Composable
fun JobsScreen(state: AppState) {
    val scope = rememberCoroutineScope()
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(state.jobsEveryone) {
        while (true) { state.refreshJobs(); delay(3000) }
    }
    fun act(op: suspend () -> Unit) = scope.launch {
        try { op(); error = null } catch (e: Exception) { error = e.message }
        state.refreshJobs()
    }
    Column(Modifier.fillMaxSize()) {
        TopAppBar(title = { Text("Jobs") })
        if (state.user?.isAdmin == true) {
            SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
                SegmentedButton(!state.jobsEveryone, { state.jobsEveryone = false }, SegmentedButtonDefaults.itemShape(0, 2)) { Text("Mine") }
                SegmentedButton(state.jobsEveryone, { state.jobsEveryone = true }, SegmentedButtonDefaults.itemShape(1, 2)) { Text("Everyone") }
            }
        }
        error?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(16.dp)) }
        if (state.jobs.isEmpty()) Text("No print jobs yet. Share a document to PrintRelay, or use the Print tab.",
            Modifier.padding(24.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
        LazyColumn(Modifier.fillMaxSize()) {
            items(state.jobs, key = { it.id }) { j ->
                JobRow(j, showUser = state.jobsEveryone,
                    onCancel = { act { PrintRelayApp.instance.api.cancel(j) } },
                    onReprint = { act { PrintRelayApp.instance.api.reprint(j) } })
                HorizontalDivider()
            }
        }
    }
}

@Composable
private fun JobRow(j: Job, showUser: Boolean, onCancel: () -> Unit, onReprint: () -> Unit) {
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
        StatusDot(j.state)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(j.title ?: "Document", fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
            val parts = listOfNotNull(
                if (showUser) j.username else null, j.where,
                DateUtils.getRelativeTimeSpanString((j.createdAt * 1000).toLong()).toString(),
                j.pages?.let { if (it == 1) "1 page" else "$it pages" },
            )
            Text(parts.joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            j.message?.takeIf { it.isNotBlank() }?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        Column(horizontalAlignment = Alignment.End) {
            StatePill(j)
            if (j.isActive && !j.cancelRequested) TextButton(onClick = onCancel) { Text("Cancel", color = MaterialTheme.colorScheme.error) }
            else if (!j.isActive && j.fileAvailable) TextButton(onClick = onReprint) { Text("Reprint") }
        }
    }
}

// ------------------------------------------------------------------ Settings

@Composable
fun SettingsScreen(state: AppState) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var confirm by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        TopAppBar(title = { Text("Settings") })
        SectionTitle("Account")
        Card(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(state.user?.displayName ?: "—", fontWeight = FontWeight.Bold)
                Text(if (state.user?.isAdmin == true) "Admin" else "Member", color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(state.server, style = MaterialTheme.typography.bodySmall)
                TextButton(onClick = { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(state.server))) }) {
                    Icon(Icons.Filled.OpenInBrowser, null); Spacer(Modifier.width(6.dp)); Text("Open PrintRelay on the web")
                }
            }
        }
        SectionTitle("Print from other apps")
        Card(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row { Icon(Icons.Filled.Share, null); Spacer(Modifier.width(10.dp))
                    Text("Share → PrintRelay from any app. Your default and recent printers also appear at the top of the share sheet.") }
                Row { Icon(Icons.Filled.Print, null); Spacer(Modifier.width(10.dp))
                    Text("Turn on the PrintRelay print service and your printers show up in every app's Print menu (Chrome, Gmail, Photos…).") }
                OutlinedButton(onClick = { context.startActivity(Intent(Settings.ACTION_PRINT_SETTINGS)) }) { Text("Open print settings") }
            }
        }
        SectionTitle("")
        OutlinedButton(onClick = { confirm = true }, Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            Icon(Icons.Filled.Logout, null); Spacer(Modifier.width(8.dp)); Text("Sign out")
        }
        Text("Signing out removes this phone's access token from PrintRelay.",
            Modifier.padding(16.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(Modifier.height(24.dp))
    }
    if (confirm) AlertDialog(
        onDismissRequest = { confirm = false },
        title = { Text("Sign out of PrintRelay?") },
        confirmButton = { TextButton(onClick = { confirm = false; scope.launch { state.signOut() } }) { Text("Sign out") } },
        dismissButton = { TextButton(onClick = { confirm = false }) { Text("Cancel") } },
    )
}
