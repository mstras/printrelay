package com.strasserco.printrelay.print

import android.print.PrintAttributes
import android.print.PrinterCapabilitiesInfo
import android.print.PrinterId
import android.print.PrinterInfo
import android.printservice.PrintJob
import android.printservice.PrintService
import android.printservice.PrinterDiscoverySession
import com.strasserco.printrelay.PrintRelayApp
import com.strasserco.printrelay.data.ColorMode
import com.strasserco.printrelay.data.PrintFile
import com.strasserco.printrelay.data.PrintOptions
import com.strasserco.printrelay.data.Printer
import com.strasserco.printrelay.data.Sides
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileInputStream

/**
 * Android print service: every PrintRelay printer you can use shows up in the system Print dialog of any
 * app (Chrome, Gmail, Photos, Docs…). Android hands us a PDF; we upload it like any other job.
 */
class PrintRelayPrintService : PrintService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val app get() = PrintRelayApp.instance

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }

    override fun onCreatePrinterDiscoverySession(): PrinterDiscoverySession = Discovery()

    private suspend fun loadPrinters(): List<Printer> =
        if (!app.store.signedIn) emptyList()
        else runCatching { app.api.printers() }.getOrElse { app.store.cachedPrinters }

    private fun info(p: Printer, withCaps: Boolean): PrinterInfo {
        val id = generatePrinterId(p.id)
        val b = PrinterInfo.Builder(id, p.displayName, if (p.online) PrinterInfo.STATUS_IDLE else PrinterInfo.STATUS_UNAVAILABLE)
            .setDescription("${p.connector.name} · PrintRelay")
        if (withCaps) {
            val letterFirst = java.util.Locale.getDefault().country in setOf("US", "CA", "MX", "PH", "CL", "CO")
            val caps = PrinterCapabilitiesInfo.Builder(id)
                .addMediaSize(PrintAttributes.MediaSize.NA_LETTER, letterFirst)
                .addMediaSize(PrintAttributes.MediaSize.ISO_A4, !letterFirst)
                .addMediaSize(PrintAttributes.MediaSize.NA_LEGAL, false)
                .addMediaSize(PrintAttributes.MediaSize.ISO_A5, false)
                .addResolution(PrintAttributes.Resolution("300", "300 dpi", 300, 300), true)
                .setColorModes(PrintAttributes.COLOR_MODE_COLOR or PrintAttributes.COLOR_MODE_MONOCHROME,
                    PrintAttributes.COLOR_MODE_COLOR)
                .setMinMargins(PrintAttributes.Margins.NO_MARGINS)
            if (p.supportsDuplex) {
                caps.setDuplexModes(PrintAttributes.DUPLEX_MODE_NONE or PrintAttributes.DUPLEX_MODE_LONG_EDGE or
                    PrintAttributes.DUPLEX_MODE_SHORT_EDGE, PrintAttributes.DUPLEX_MODE_NONE)
            }
            b.setCapabilities(caps.build())
        }
        return b.build()
    }

    private inner class Discovery : PrinterDiscoverySession() {
        private var printers: List<Printer> = emptyList()

        override fun onStartPrinterDiscovery(priorityList: MutableList<PrinterId>) {
            scope.launch {
                printers = loadPrinters()
                if (!isDestroyed) addPrinters(printers.map { info(it, withCaps = false) })
            }
        }

        override fun onStartPrinterStateTracking(printerId: PrinterId) {
            scope.launch {
                if (printers.isEmpty()) printers = loadPrinters()
                printers.firstOrNull { it.id == printerId.localId }?.let {
                    if (!isDestroyed) addPrinters(listOf(info(it, withCaps = true)))
                }
            }
        }

        override fun onStopPrinterDiscovery() {}
        override fun onValidatePrinters(printerIds: MutableList<PrinterId>) {}
        override fun onStopPrinterStateTracking(printerId: PrinterId) {}
        override fun onDestroy() {}
    }

    override fun onPrintJobQueued(job: PrintJob) {
        if (!job.isQueued) return
        job.start()
        val info = job.info
        val attrs = info.attributes
        val printerId = info.printerId?.localId
        val name = (job.document.info.name.ifBlank { "Document" }).let { if (it.endsWith(".pdf", true)) it else "$it.pdf" }
        val pfd = job.document.data ?: run { job.fail("Nothing to print"); return }

        scope.launch {
            val tmp = File(cacheDir, "print-${System.currentTimeMillis()}.pdf")
            try {
                withContext(Dispatchers.IO) {
                    FileInputStream(pfd.fileDescriptor).use { input -> tmp.outputStream().use { input.copyTo(it) } }
                    pfd.close()
                }
                val options = PrintOptions(
                    copies = info.copies.coerceIn(1, 99),
                    sides = when (attrs.duplexMode) {
                        PrintAttributes.DUPLEX_MODE_LONG_EDGE -> Sides.LONG
                        PrintAttributes.DUPLEX_MODE_SHORT_EDGE -> Sides.SHORT
                        PrintAttributes.DUPLEX_MODE_NONE -> Sides.OFF
                        else -> Sides.DEFAULT
                    },
                    color = if (attrs.colorMode == PrintAttributes.COLOR_MODE_MONOCHROME) ColorMode.MONO else ColorMode.COLOR,
                    media = when (attrs.mediaSize?.id) {
                        PrintAttributes.MediaSize.NA_LETTER.id -> "Letter"
                        PrintAttributes.MediaSize.ISO_A4.id -> "A4"
                        PrintAttributes.MediaSize.NA_LEGAL.id -> "Legal"
                        PrintAttributes.MediaSize.ISO_A5.id -> "A5"
                        else -> ""
                    },
                    fitToPage = true,
                )
                // Android already rendered only the pages the user picked, so no page range here.
                app.api.submit(PrintFile(name, "application/pdf", tmp.length()) { tmp.inputStream() }, printerId, options)
                if (!job.isCancelled) job.complete()
            } catch (e: Exception) {
                if (!job.isCancelled) job.fail(e.message ?: "Couldn't send to PrintRelay")
            } finally {
                tmp.delete()
            }
        }
    }

    override fun onRequestCancelPrintJob(job: PrintJob) {
        job.cancel()
    }
}
