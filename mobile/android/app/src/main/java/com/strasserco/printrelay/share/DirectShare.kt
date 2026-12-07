package com.strasserco.printrelay.share

import android.content.Context
import android.content.Intent
import androidx.core.content.pm.ShortcutInfoCompat
import androidx.core.content.pm.ShortcutManagerCompat
import androidx.core.graphics.drawable.IconCompat
import com.strasserco.printrelay.R
import com.strasserco.printrelay.data.Printer
import com.strasserco.printrelay.ui.MainActivity

/**
 * Publishes a few printers as sharing shortcuts: they show up as one-tap targets at the top of the
 * Android share sheet ("Print to Front desk laser"), and on a long-press of the launcher icon.
 */
object DirectShare {
    const val CATEGORY = "com.strasserco.printrelay.category.PRINTER"
    private const val PREFIX = "printer:"

    fun printerId(shortcutId: String?): String? = shortcutId?.takeIf { it.startsWith(PREFIX) }?.removePrefix(PREFIX)

    fun publish(context: Context, printers: List<Printer>, lastId: String?) {
        val max = ShortcutManagerCompat.getMaxShortcutCountPerActivity(context).coerceAtMost(4)
        val picks = (printers.filter { it.id == lastId } + printers.filter { it.isDefault } + printers.filter { it.online })
            .distinctBy { it.id }.take(max)
        val shortcuts = picks.mapIndexed { rank, p ->
            ShortcutInfoCompat.Builder(context, PREFIX + p.id)
                .setShortLabel(p.displayName.take(24))
                .setLongLabel("Print to ${p.displayName} · ${p.connector.name}")
                .setIcon(IconCompat.createWithResource(context, R.mipmap.ic_launcher))
                .setIntent(Intent(context, MainActivity::class.java).setAction(Intent.ACTION_VIEW)
                    .putExtra(MainActivity.EXTRA_PRINTER_ID, p.id))
                .setCategories(setOf(CATEGORY))
                .setLongLived(true)
                .setRank(rank)
                .build()
        }
        runCatching {
            ShortcutManagerCompat.removeAllDynamicShortcuts(context)
            ShortcutManagerCompat.addDynamicShortcuts(context, shortcuts)
        }
    }

    fun clear(context: Context) {
        runCatching { ShortcutManagerCompat.removeAllDynamicShortcuts(context) }
    }
}
