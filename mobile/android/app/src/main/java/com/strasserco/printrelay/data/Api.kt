package com.strasserco.printrelay.data

import android.content.ContentResolver
import android.net.Uri
import android.os.Build
import android.provider.OpenableColumns
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import okhttp3.MediaType
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okio.BufferedSink
import okio.source
import java.io.InputStream
import java.util.concurrent.TimeUnit

class ApiException(message: String, val status: Int = 0) : Exception(message)

/** A file to print: a content:// Uri (share sheet, file picker) or anything we can open as a stream. */
class PrintFile(
    val name: String,
    val mime: String,
    val size: Long = -1,
    val open: () -> InputStream,
) {
    companion object {
        fun from(resolver: ContentResolver, uri: Uri, fallbackMime: String? = null): PrintFile {
            var name = uri.lastPathSegment ?: "document"
            var size = -1L
            runCatching {
                resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { c ->
                    if (c.moveToFirst()) {
                        c.getString(0)?.let { name = it }
                        if (!c.isNull(1)) size = c.getLong(1)
                    }
                }
            }
            val mime = resolver.getType(uri) ?: fallbackMime ?: "application/octet-stream"
            return PrintFile(name, mime, size) { resolver.openInputStream(uri) ?: error("Can't open $name") }
        }
    }
}

class Api(private val store: Store) {
    private val http = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(90, TimeUnit.SECONDS)
        .writeTimeout(10, TimeUnit.MINUTES)
        .build()
    private val jsonType = "application/json".toMediaType()

    companion object {
        fun normalize(raw: String): String {
            var s = raw.trim()
            if (!s.startsWith("http://", true) && !s.startsWith("https://", true)) s = "https://$s"
            return s.trimEnd('/')
        }
        val deviceName: String get() = "${Build.MANUFACTURER.replaceFirstChar { it.uppercase() }} ${Build.MODEL}"
    }

    private fun base(server: String? = null) = server ?: store.server ?: throw ApiException("Sign in first", 401)

    private fun req(path: String, server: String? = null, auth: Boolean = true): Request.Builder {
        val b = Request.Builder().url(base(server) + path)
        if (auth) b.header("Authorization", "Bearer " + (store.token ?: throw ApiException("Sign in first", 401)))
        return b
    }

    private suspend fun call(r: Request): String = withContext(Dispatchers.IO) {
        http.newCall(r).execute().use { resp -> body(resp) }
    }

    private fun body(resp: Response): String {
        val text = resp.body?.string() ?: ""
        if (!resp.isSuccessful) {
            val msg = runCatching { json.parseToJsonElement(text).jsonObject["error"]?.jsonPrimitive?.content }.getOrNull()
            throw ApiException(msg ?: "Server error (HTTP ${resp.code})", resp.code)
        }
        return text
    }

    // ---- sign in / out

    suspend fun signIn(server: String, username: String, password: String): User {
        val s = normalize(server)
        val payload = buildJsonObject {
            put("username", username); put("password", password); put("device", deviceName); put("platform", "android")
        }.toString()
        return save(s, call(req("/api/auth/token", s, auth = false).post(payload.toRequestBody(jsonType)).build()))
    }

    suspend fun pair(server: String, code: String): User {
        val s = normalize(server)
        val payload = buildJsonObject {
            put("code", code); put("device", deviceName); put("platform", "android")
        }.toString()
        return save(s, call(req("/api/auth/pair", s, auth = false).post(payload.toRequestBody(jsonType)).build()))
    }

    private fun save(server: String, text: String): User {
        val t = json.decodeFromString(TokenResponse.serializer(), text)
        store.server = server
        store.token = t.token
        store.tokenId = t.tokenId
        store.user = t.user
        return t.user
    }

    suspend fun signOut() {
        runCatching { call(req("/api/auth/token").delete().build()) }
        store.clearSession()
    }

    // ---- reads

    suspend fun me(): User = json.decodeFromString(User.serializer(), call(req("/api/me").build())).also { store.user = it }

    suspend fun printers(includeHidden: Boolean = false): List<Printer> {
        val list = json.decodeFromString(ListSerializer(Printer.serializer()),
            call(req("/api/printers" + if (includeHidden) "?include_hidden=true" else "").build())).filter { it.present }
        if (!includeHidden) store.cachedPrinters = list
        return list
    }

    suspend fun jobs(everyone: Boolean = false, limit: Int = 60): List<Job> =
        json.decodeFromString(ListSerializer(Job.serializer()),
            call(req("/api/jobs?limit=$limit&scope=${if (everyone) "all" else "mine"}").build()))

    // ---- actions

    suspend fun cancel(job: Job) { call(req("/api/jobs/${job.id}/cancel").post(ByteArray(0).toRequestBody()).build()) }

    suspend fun reprint(job: Job): Job = json.decodeFromString(Job.serializer(),
        call(req("/api/jobs/${job.id}/reprint").post(ByteArray(0).toRequestBody()).build()))

    suspend fun makeDefault(p: Printer) {
        call(req("/api/me/default-printer").post(buildJsonObject { put("printer_id", p.id) }.toString().toRequestBody(jsonType)).build())
    }

    /** Upload and queue a file; [printerId] null → the account's default printer. */
    suspend fun submit(
        file: PrintFile, printerId: String?, options: PrintOptions, title: String? = null,
        onProgress: (Float) -> Unit = {},
    ): Job {
        val fileBody = StreamBody(file.mime.toMediaType(), file.size, file.open, onProgress)
        val form = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("options", options.toJson())
            .addFormDataPart("title", title ?: file.name)
            .apply { printerId?.let { addFormDataPart("printer_id", it) } }
            .addFormDataPart("file", file.name, fileBody)
            .build()
        val job = json.decodeFromString(Job.serializer(), call(req("/api/jobs").post(form).build()))
        printerId?.let { store.lastPrinterId = it }
        return job
    }
}

/** Streams the file straight from the ContentResolver (no temp copies), reporting progress. */
private class StreamBody(
    private val type: MediaType,
    private val length: Long,
    private val open: () -> InputStream,
    private val onProgress: (Float) -> Unit,
) : RequestBody() {
    override fun contentType() = type
    override fun contentLength() = length
    override fun writeTo(sink: BufferedSink) {
        open().source().use { src ->
            var sent = 0L
            val buf = okio.Buffer()
            while (true) {
                val n = src.read(buf, 64 * 1024)
                if (n == -1L) break
                sink.write(buf, n)
                sent += n
                if (length > 0) onProgress((sent.toFloat() / length).coerceIn(0f, 1f))
            }
        }
    }
}
