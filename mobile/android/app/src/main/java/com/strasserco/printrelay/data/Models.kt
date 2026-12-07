package com.strasserco.printrelay.data

import android.net.Uri
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

val json = Json { ignoreUnknownKeys = true; explicitNulls = false; coerceInputValues = true }

@Serializable
data class User(
    val id: String,
    val username: String,
    @SerialName("display_name") val displayName: String = "",
    val role: String = "member",
    @SerialName("is_admin") val isAdmin: Boolean = false,
)

@Serializable
data class Location(val id: String, val name: String, val address: String? = null)

@Serializable
data class PrinterOption(val label: String = "", val choices: List<String> = emptyList(), val default: String? = null)

@Serializable
data class Printer(
    val id: String,
    val name: String,
    @SerialName("display_name") val displayName: String,
    val description: String? = null,
    val location: String? = null,
    val state: String = "idle",
    @SerialName("state_message") val stateMessage: String? = null,
    @SerialName("is_default") val isDefault: Boolean = false,
    val online: Boolean = true,
    val hidden: Boolean = false,
    val present: Boolean = true,
    val connector: Location,
    val options: Map<String, PrinterOption> = emptyMap(),
) {
    val statusText: String
        get() = if (!online) "Offline"
        else state.replaceFirstChar { it.uppercase() } + (stateMessage?.takeIf { it.isNotBlank() }?.let { " — $it" } ?: "")
    val supportsDuplex: Boolean get() = (options["Duplex"]?.choices?.size ?: 2) > 1
    val mediaChoices: List<String> get() = options["PageSize"]?.choices ?: emptyList()
}

@Serializable
data class Job(
    val id: String,
    val title: String? = null,
    val state: String,
    val message: String? = null,
    @SerialName("printer_label") val printerLabel: String? = null,
    @SerialName("location_label") val locationLabel: String? = null,
    val username: String? = null,
    @SerialName("created_at") val createdAt: Double = 0.0,
    val pages: Int? = null,
    @SerialName("file_available") val fileAvailable: Boolean = false,
    @SerialName("cancel_requested") val cancelRequested: Boolean = false,
) {
    val isActive: Boolean get() = state in setOf("queued", "dispatched", "printing")
    val stateText: String
        get() = when {
            isActive && cancelRequested -> "Canceling"
            state == "dispatched" -> "Sending"
            else -> state.replaceFirstChar { it.uppercase() }
        }
    val where: String get() = (printerLabel ?: "?") + (locationLabel?.let { " @ $it" } ?: "")
}

@Serializable
data class TokenResponse(
    val token: String,
    @SerialName("token_id") val tokenId: String,
    val user: User,
    @SerialName("server_version") val serverVersion: String? = null,
)

enum class Sides(val wire: String, val label: String) {
    DEFAULT("", "Printer default"), OFF("one-sided", "Off"),
    LONG("two-sided-long-edge", "Long edge"), SHORT("two-sided-short-edge", "Short edge")
}

enum class ColorMode(val wire: String, val label: String) {
    DEFAULT("", "Printer default"), COLOR("color", "Color"), MONO("monochrome", "Black & white")
}

data class PrintOptions(
    val copies: Int = 1,
    val pageRanges: String = "",
    val sides: Sides = Sides.DEFAULT,
    val color: ColorMode = ColorMode.DEFAULT,
    val media: String = "",
    val fitToPage: Boolean = false,
) {
    fun toJson(): String = buildJsonObject {
        put("copies", copies)
        pageRanges.replace(" ", "").takeIf { it.isNotEmpty() }?.let { put("page_ranges", it) }
        sides.wire.takeIf { it.isNotEmpty() }?.let { put("sides", it) }
        color.wire.takeIf { it.isNotEmpty() }?.let { put("color", it) }
        media.takeIf { it.isNotEmpty() }?.let { put("media", it) }
        if (fitToPage) put("fit_to_page", true)
    }.toString()
}

/** printrelay://pair?server=https://print.example.com&code=ABCD2345 */
data class PairLink(val server: String, val code: String) {
    companion object {
        fun parse(raw: String?): PairLink? {
            val uri = runCatching { Uri.parse(raw?.trim()) }.getOrNull() ?: return null
            if (uri.scheme != "printrelay") return null
            val server = uri.getQueryParameter("server") ?: return null
            val code = uri.getQueryParameter("code") ?: return null
            return PairLink(server, code)
        }
    }
}

fun List<Printer>.byLocation(): List<Pair<Location, List<Printer>>> =
    groupBy { it.connector.id }.values.map { list ->
        list.first().connector to list.sortedWith(
            compareBy<Printer>({ !it.isDefault }, { !it.online }, { it.displayName.lowercase() }))
    }
