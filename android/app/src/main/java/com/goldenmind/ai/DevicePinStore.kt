package com.goldenmind.ai

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import java.security.MessageDigest
import javax.crypto.KeyGenerator
import javax.crypto.Mac
import javax.crypto.SecretKey

sealed class PinCheck {
    data object Success : PinCheck()
    data object Invalid : PinCheck()
    data class Locked(val remainingSeconds: Long) : PinCheck()
}

/**
 * Device-local quick unlock only. This PIN never authenticates to the server.
 * The server still requires the user's full username/password credentials.
 * The verifier is an HMAC under a non-exportable Android Keystore key.
 */
class DevicePinStore(context: Context) {
    private val prefs = context.getSharedPreferences("gmai_device_pin", Context.MODE_PRIVATE)
    private val alias = "GoldenMindAI.DevicePinHmacKey"

    fun isConfigured(): Boolean = !prefs.getString("pin_hmac", null).isNullOrBlank()

    fun savePin(pin: String) {
        require(pin.matches(Regex("[0-9]{5}"))) { "PIN must contain exactly five digits" }
        require(pin !in setOf("00000", "11111", "22222", "33333", "44444", "55555", "66666", "77777", "88888", "99999", "12345", "54321")) {
            "Choose a less predictable five-digit PIN"
        }
        val verifier = hmac(pin)
        prefs.edit()
            .putString("pin_hmac", Base64.encodeToString(verifier, Base64.NO_WRAP))
            .putInt("failed_attempts", 0)
            .putLong("locked_until", 0L)
            .apply()
    }

    fun verify(pin: String, nowMillis: Long = System.currentTimeMillis()): PinCheck {
        val lockedUntil = prefs.getLong("locked_until", 0L)
        if (nowMillis < lockedUntil) {
            return PinCheck.Locked(((lockedUntil - nowMillis + 999L) / 1000L).coerceAtLeast(1L))
        }
        if (!pin.matches(Regex("[0-9]{5}")) || !isConfigured()) return PinCheck.Invalid

        val expected = runCatching {
            Base64.decode(prefs.getString("pin_hmac", null), Base64.NO_WRAP)
        }.getOrNull() ?: return PinCheck.Invalid
        val actual = hmac(pin)
        if (MessageDigest.isEqual(expected, actual)) {
            prefs.edit().putInt("failed_attempts", 0).putLong("locked_until", 0L).apply()
            return PinCheck.Success
        }

        val attempts = prefs.getInt("failed_attempts", 0) + 1
        val editor = prefs.edit().putInt("failed_attempts", attempts)
        if (attempts >= 5) {
            editor.putLong("locked_until", nowMillis + 60_000L)
        }
        editor.apply()
        return if (attempts >= 5) PinCheck.Locked(60L) else PinCheck.Invalid
    }

    fun clear() {
        prefs.edit().clear().apply()
        runCatching {
            val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
            if (store.containsAlias(alias)) store.deleteEntry(alias)
        }
    }

    private fun hmac(pin: String): ByteArray {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(key())
        return mac.doFinal(pin.toByteArray(Charsets.UTF_8))
    }

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(alias, null) as? SecretKey)?.let { return it }

        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_HMAC_SHA256, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_SIGN or KeyProperties.PURPOSE_VERIFY)
                .setDigests(KeyProperties.DIGEST_SHA256)
                .build()
        )
        return generator.generateKey()
    }
}
