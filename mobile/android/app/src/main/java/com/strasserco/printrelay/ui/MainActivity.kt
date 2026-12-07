package com.strasserco.printrelay.ui

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.Print
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.Send
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import com.strasserco.printrelay.AppState
import com.strasserco.printrelay.PrintRelayApp
import com.strasserco.printrelay.R
import com.strasserco.printrelay.Tab
import com.strasserco.printrelay.data.PairLink
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val pendingPair = mutableStateOf<PairLink?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        handle(intent)
        val state = PrintRelayApp.instance.state
        setContent {
            PrintRelayTheme {
                Surface(color = MaterialTheme.colorScheme.background) {
                    AppRoot(state, pendingPair.value) { pendingPair.value = null }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handle(intent)
    }

    private fun handle(intent: Intent?) {
        PairLink.parse(intent?.dataString)?.let { pendingPair.value = it }
        // Launcher shortcut for a printer → open Print with it selected
        intent?.getStringExtra(EXTRA_PRINTER_ID)?.let {
            val s = PrintRelayApp.instance.state
            s.selectedPrinterId = it
            s.tab = Tab.PRINT
        }
    }

    companion object { const val EXTRA_PRINTER_ID = "printer_id" }
}

@Composable
fun AppRoot(state: AppState, pendingPair: PairLink?, clearPair: () -> Unit) {
    if (state.signedIn) MainTabs(state) else LoginScreen(state)
    pendingPair?.let { PairDialog(state, it, clearPair) }
}

@Composable
private fun MainTabs(state: AppState) {
    LaunchedEffect(Unit) { state.refreshPrinters() }
    Scaffold(
        bottomBar = {
            NavigationBar {
                NavigationBarItem(state.tab == Tab.PRINTERS, { state.tab = Tab.PRINTERS },
                    icon = { Icon(Icons.Filled.Print, null) }, label = { Text("Printers") })
                NavigationBarItem(state.tab == Tab.PRINT, { state.tab = Tab.PRINT },
                    icon = { Icon(Icons.Filled.Send, null) }, label = { Text("Print") })
                NavigationBarItem(state.tab == Tab.JOBS, { state.tab = Tab.JOBS },
                    icon = {
                        BadgedBox(badge = { if (state.activeJobs > 0) Badge { Text("${state.activeJobs}") } }) {
                            Icon(Icons.Filled.List, null)
                        }
                    }, label = { Text("Jobs") })
                NavigationBarItem(state.tab == Tab.SETTINGS, { state.tab = Tab.SETTINGS },
                    icon = { Icon(Icons.Filled.Settings, null) }, label = { Text("Settings") })
            }
        },
    ) { pad ->
        Column(Modifier.padding(pad)) {
            when (state.tab) {
                Tab.PRINTERS -> PrintersScreen(state)
                Tab.PRINT -> PrintScreen(state)
                Tab.JOBS -> JobsScreen(state)
                Tab.SETTINGS -> SettingsScreen(state)
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun LoginScreen(state: AppState) {
    val app = PrintRelayApp.instance
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var server by rememberSaveable { mutableStateOf(app.store.server ?: "") }
    var username by rememberSaveable { mutableStateOf("") }
    var password by rememberSaveable { mutableStateOf("") }
    var code by rememberSaveable { mutableStateOf("") }
    var usePairCode by rememberSaveable { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf(state.error) }
    var scanned by remember { mutableStateOf<PairLink?>(null) }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).imePadding().padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Spacer(Modifier.height(36.dp))
        Image(painterResource(R.drawable.logo), null, Modifier.size(84.dp).clip(RoundedCornerShape(20.dp)))
        Text("PrintRelay", style = MaterialTheme.typography.headlineLarge, fontWeight = FontWeight.Bold)
        Text("Print to your printers at home, the office and anywhere else — from your phone.",
            textAlign = TextAlign.Center, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(Modifier.height(4.dp))
        Button(onClick = {
            val options = GmsBarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build()
            GmsBarcodeScanning.getClient(context, options).startScan()
                .addOnSuccessListener { b ->
                    PairLink.parse(b.rawValue)?.let { scanned = it } ?: run { error = "That QR code isn't a PrintRelay code." }
                }
                .addOnFailureListener { error = "Couldn't start the scanner: ${it.message}" }
        }, Modifier.fillMaxWidth().height(52.dp)) {
            Icon(Icons.Filled.QrCodeScanner, null); Spacer(Modifier.size(8.dp)); Text("Scan QR code")
        }
        Text("In PrintRelay on the web: Settings → Phones & tablets → Connect a phone.",
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center)
        Text("or", color = MaterialTheme.colorScheme.onSurfaceVariant)

        OutlinedTextField(server, { server = it }, Modifier.fillMaxWidth(), label = { Text("Server") },
            placeholder = { Text("print.example.com") }, singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri))
        SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
            SegmentedButton(!usePairCode, { usePairCode = false }, SegmentedButtonDefaults.itemShape(0, 2)) { Text("Password") }
            SegmentedButton(usePairCode, { usePairCode = true }, SegmentedButtonDefaults.itemShape(1, 2)) { Text("Pairing code") }
        }
        if (usePairCode) {
            OutlinedTextField(code, { code = it.uppercase() }, Modifier.fillMaxWidth(), label = { Text("Code") },
                placeholder = { Text("ABCD-2345") }, singleLine = true)
        } else {
            OutlinedTextField(username, { username = it }, Modifier.fillMaxWidth(), label = { Text("Username") },
                singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email))
            OutlinedTextField(password, { password = it }, Modifier.fillMaxWidth(), label = { Text("Password") },
                singleLine = true, visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
        }
        error?.let { Text(it, color = MaterialTheme.colorScheme.error, textAlign = TextAlign.Center) }
        OutlinedButton(
            enabled = !busy && server.isNotBlank() && (if (usePairCode) code.isNotBlank() else username.isNotBlank() && password.isNotBlank()),
            onClick = {
                busy = true; error = null
                scope.launch {
                    try {
                        val u = if (usePairCode) app.api.pair(server, code) else app.api.signIn(server, username, password)
                        state.didSignIn(u)
                    } catch (e: Exception) { error = e.message ?: "Couldn't sign in" }
                    busy = false
                }
            },
            modifier = Modifier.fillMaxWidth().height(50.dp),
        ) { Text(if (busy) "Signing in…" else "Sign in") }
    }
    scanned?.let { PairDialog(state, it) { scanned = null } }
}

@Composable
private fun PairDialog(state: AppState, link: PairLink, onDone: () -> Unit) {
    val app = PrintRelayApp.instance
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    AlertDialog(
        onDismissRequest = { if (!busy) onDone() },
        title = { Text("Connect to PrintRelay?") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(link.server, fontWeight = FontWeight.SemiBold)
                if (state.signedIn) Text("You're signed in as ${state.user?.displayName ?: "someone"}. Connecting switches accounts.")
                error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        },
        confirmButton = {
            TextButton(enabled = !busy, onClick = {
                busy = true
                scope.launch {
                    try {
                        if (state.signedIn) state.signOut()
                        state.didSignIn(app.api.pair(link.server, link.code))
                        onDone()
                    } catch (e: Exception) { error = e.message }
                    busy = false
                }
            }) { Text(if (busy) "Connecting…" else "Connect") }
        },
        dismissButton = { TextButton(onClick = onDone, enabled = !busy) { Text("Cancel") } },
    )
}

@Composable
fun SectionTitle(text: String) {
    Row(Modifier.fillMaxWidth().padding(start = 16.dp, top = 18.dp, bottom = 6.dp)) {
        Text(text.uppercase(), style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
