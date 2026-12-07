package com.strasserco.printrelay.data

import android.content.Context
import android.content.SharedPreferences
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import kotlinx.serialization.builtins.ListSerializer
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * App settings. The API token is encrypted with an AES key that never leaves the Android Keystore.
 */
class Store(context: Context) {
    private val prefs: SharedPreferences = context.getSharedPreferences("printrelay", Context.MODE_PRIVATE)

    var server: String?
        get() = prefs.getString("server", null)
        set(v) = prefs.edit().putString("server", v).apply()

    var token: String?
        get() = prefs.getString("token", null)?.let { Crypto.decrypt(it) }
        set(v) = prefs.edit().putString("token", v?.let { Crypto.encrypt(it) }).apply()

    var tokenId: String?
        get() = prefs.getString("tokenId", null)
        set(v) = prefs.edit().putString("tokenId", v).apply()

    var user: User?
        get() = prefs.getString("user", null)?.let { runCatching { json.decodeFromString(User.serializer(), it) }.getOrNull() }
        set(v) = prefs.edit().putString("user", v?.let { json.encodeToString(User.serializer(), it) }).apply()

    var cachedPrinters: List<Printer>
        get() = prefs.getString("printers", null)?.let {
            runCatching { json.decodeFromString(ListSerializer(Printer.serializer()), it) }.getOrNull()
        } ?: emptyList()
        set(v) = prefs.edit().putString("printers", json.encodeToString(ListSerializer(Printer.serializer()), v)).apply()

    var lastPrinterId: String?
        get() = prefs.getString("lastPrinter", null)
        set(v) = prefs.edit().putString("lastPrinter", v).apply()

    val signedIn: Boolean get() = server != null && token != null

    fun clearSession() {
        prefs.edit().remove("token").remove("tokenId").remove("user").remove("printers").apply()
    }
}

private object Crypto {
    private const val ALIAS = "printrelay-token-key"

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getEntry(ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        gen.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build()
        )
        return gen.generateKey()
    }

    fun encrypt(plain: String): String {
        val c = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
        val out = c.iv + c.doFinal(plain.toByteArray())
        return Base64.encodeToString(out, Base64.NO_WRAP)
    }

    fun decrypt(enc: String): String? = runCatching {
        val raw = Base64.decode(enc, Base64.NO_WRAP)
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, raw, 0, 12))
        String(c.doFinal(raw, 12, raw.size - 12))
    }.getOrNull()
}
