package com.goldenmind.ai

import android.content.Context
import android.util.Base64
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class BinanceCredentials(val apiKey: String, val secretKey: String)

class BinanceCredentialStore(context: Context) {
    private val prefs = context.getSharedPreferences("gmai_binance_credentials", Context.MODE_PRIVATE)
    private val alias = "GoldenMindAI.BinanceCredentials.v1"

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(alias, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(
                alias,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build()
        )
        return generator.generateKey()
    }

    private fun encrypt(value: String): Pair<String, String> {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val ciphertext = cipher.doFinal(value.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(cipher.iv, Base64.NO_WRAP) to
            Base64.encodeToString(ciphertext, Base64.NO_WRAP)
    }

    private fun decrypt(ivValue: String, encryptedValue: String): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(
            Cipher.DECRYPT_MODE,
            key(),
            GCMParameterSpec(128, Base64.decode(ivValue, Base64.NO_WRAP))
        )
        return String(cipher.doFinal(Base64.decode(encryptedValue, Base64.NO_WRAP)), Charsets.UTF_8)
    }

    @Synchronized
    fun save(apiKey: String, secretKey: String) {
        require(apiKey.isNotBlank() && secretKey.isNotBlank()) { "API Key va Secret Key bo‘sh bo‘lmasligi kerak." }
        val api = encrypt(apiKey.trim())
        val secret = encrypt(secretKey.trim())
        check(
            prefs.edit()
                .putString("api_iv", api.first)
                .putString("api_cipher", api.second)
                .putString("secret_iv", secret.first)
                .putString("secret_cipher", secret.second)
                .commit()
        ) { "API kalitlarini telefon xotirasiga saqlab bo‘lmadi." }
    }

    @Synchronized
    fun read(): BinanceCredentials? = runCatching {
        val apiIv = prefs.getString("api_iv", null) ?: return null
        val apiCipher = prefs.getString("api_cipher", null) ?: return null
        val secretIv = prefs.getString("secret_iv", null) ?: return null
        val secretCipher = prefs.getString("secret_cipher", null) ?: return null
        BinanceCredentials(decrypt(apiIv, apiCipher), decrypt(secretIv, secretCipher))
    }.getOrNull()

    fun hasCredentials(): Boolean = read() != null

    @Synchronized
    fun clear() {
        prefs.edit().clear().commit()
        runCatching {
            KeyStore.getInstance("AndroidKeyStore").apply { load(null) }.deleteEntry(alias)
        }
    }
}
