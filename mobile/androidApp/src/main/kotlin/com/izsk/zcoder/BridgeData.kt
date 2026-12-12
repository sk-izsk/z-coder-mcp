package com.izsk.zcoder

import android.app.Application
import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.izsk.zcoder.shared.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.io.IOException
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyStore
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

private class BridgeHttpError(val status: Int, message: String) : IOException(message)

/** OS-keystore-encrypted connection link; Android backup is disabled in the manifest. */
private class ConnectionVault(context: Context) {
    private val prefs = context.getSharedPreferences("bridge_secret", Context.MODE_PRIVATE)
    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey("zcoder.connection", null) as? SecretKey)?.let { return it }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
            init(KeyGenParameterSpec.Builder("zcoder.connection", KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        }.generateKey()
    }
    fun put(name: String, value: String?) {
        if (value == null) { prefs.edit().remove(name).apply(); return }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
        val encrypted = cipher.iv + cipher.doFinal(value.toByteArray(Charsets.UTF_8))
        check(prefs.edit().putString(name, Base64.encodeToString(encrypted, Base64.NO_WRAP)).commit())
    }
    fun get(name: String): String? = runCatching {
        val bytes = Base64.decode(prefs.getString(name, null) ?: return null, Base64.NO_WRAP)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, bytes.copyOfRange(0, 12))) }
        String(cipher.doFinal(bytes.copyOfRange(12, bytes.size)), Charsets.UTF_8)
    }.getOrNull()
}

private suspend fun request(connection: BridgeConnection, path: String, body: String? = null): String = withContext(Dispatchers.IO) {
    val http = URL(connection.baseUrl + path).openConnection() as HttpURLConnection
    try {
        http.connectTimeout = 8000; http.readTimeout = if (body == null) 10000 else 45000
        http.instanceFollowRedirects = false
        http.setRequestProperty("Authorization", "Bearer ${connection.token}")
        http.setRequestProperty("Accept", "application/json")
        if (body != null) {
            http.requestMethod = "POST"; http.doOutput = true
            http.setRequestProperty("Content-Type", "application/json")
            http.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
        }
        val code = http.responseCode
        val data = (if (code in 200..299) http.inputStream else http.errorStream)?.use { stream ->
            val output = ByteArrayOutputStream(); val buffer = ByteArray(8192)
            while (true) {
                val count = stream.read(buffer); if (count < 0) break
                check(output.size() + count <= 10 * 1024 * 1024) { "This page is too large for the test client." }
                output.write(buffer, 0, count)
            }; output.toByteArray()
        } ?: byteArrayOf()
        val text = String(data, Charsets.UTF_8)
        if (code !in 200..299) throw BridgeHttpError(code, BridgeCodec.error(text, code))
        text
    } finally { http.disconnect() }
}

data class BridgeUiState(
    val snapshot: BridgeSnapshot? = null, val online: Boolean = false, val connecting: Boolean = false,
    val keyRejected: Boolean = false, val error: String? = null, val historyError: String? = null,
    val activeKey: String? = null, val history: BridgeHistory? = null,
    val messages: List<BridgeMessage> = emptyList(), val nextBefore: Long? = null,
    val loadingHistory: Boolean = false, val sending: Boolean = false, val delivery: String? = null,
    val hidden: Set<String> = emptySet(), val drafts: Map<String, String> = emptyMap(),
    val uncertainKeys: Set<String> = emptySet(),
)

class BridgeViewModel(application: Application) : AndroidViewModel(application) {
    private val vault = ConnectionVault(application)
    private val prefs = application.getSharedPreferences("bridge_ui", Context.MODE_PRIVATE)
    private val mutable = MutableStateFlow(BridgeUiState(hidden = prefs.getStringSet("hidden", emptySet())!!.toSet(), uncertainKeys = prefs.getStringSet("uncertain", emptySet())!!.toSet()))
    val state = mutable.asStateFlow()
    private var connection: BridgeConnection? = null
    private var poll: Job? = null
    private var foreground = false
    private var epoch = 0
    private var activeEpoch = 0

    init { vault.get("connection")?.let { connect(it, true) } }
    fun foreground(value: Boolean) { foreground = value; restartPolling() }
    private fun restartPolling() {
        poll?.cancel()
        if (foreground && connection != null) poll = viewModelScope.launch {
            var tick = 0
            while (isActive) {
                if (tick++ % 6 == 0 || !mutable.value.online) refresh()
                refreshHistory()
                delay(if (mutable.value.online) 3000 else 6000)
            }
        }
    }
    fun connect(link: String, remember: Boolean) {
        val next = try { BridgeCodec.connection(link) } catch (error: Exception) {
            mutable.value = mutable.value.copy(error = error.message); return
        }
        poll?.cancel(); epoch++; activeEpoch++; connection = next
        mutable.value = mutable.value.copy(connecting = true, online = false, error = null, keyRejected = false,
            snapshot = null, activeKey = null, history = null, messages = emptyList(), sending = false)
        val attempt = epoch
        viewModelScope.launch {
            if (refresh() && attempt == epoch) {
                runCatching { vault.put("connection", if (remember) link.trim() else null) }.onFailure {
                    mutable.value = mutable.value.copy(error = "Connected for this launch. Secure storage is unavailable.")
                }
            }
            if (attempt == epoch) restartPolling()
        }
    }
    fun disconnect() {
        poll?.cancel(); epoch++; activeEpoch++; connection = null
        runCatching { vault.put("connection", null) }
        mutable.value = BridgeUiState(hidden = mutable.value.hidden, uncertainKeys = mutable.value.uncertainKeys)
    }
    fun retry() { viewModelScope.launch { refresh(); refreshHistory() } }
    private suspend fun refresh(): Boolean {
        val current = connection ?: return false
        val attempt = epoch
        return try {
            val snapshot = BridgeCodec.snapshot(request(current, "/api/sessions"))
            if (attempt != epoch) return false
            mutable.value = mutable.value.copy(snapshot = snapshot, online = true, connecting = false, error = null, keyRejected = false)
            true
        } catch (cancel: CancellationException) { throw cancel }
        catch (error: Exception) {
            if (attempt == epoch) mutable.value = mutable.value.copy(online = false, connecting = false,
                keyRejected = error is BridgeHttpError && error.status == 401,
                error = if (error is BridgeHttpError) error.message else "Mac unreachable. Keep the bridge running and use the same Wi-Fi.")
            false
        }
    }
    fun select(key: String?) {
        activeEpoch++
        mutable.value = mutable.value.copy(activeKey = key, history = null, messages = emptyList(), nextBefore = null,
            historyError = null, delivery = null, loadingHistory = key != null)
        if (key != null) viewModelScope.launch { refreshHistory() }
    }
    private suspend fun refreshHistory(before: Long? = null) {
        val current = connection ?: return
        val key = mutable.value.activeKey ?: return
        if (!mutable.value.online) return
        val attempt = epoch; val selection = activeEpoch
        try {
            val suffix = if (before == null) "?limit=50" else "?limit=50&before=$before"
            val history = BridgeCodec.history(request(current, "/api/sessions/$key/messages$suffix"))
            if (attempt != epoch || selection != activeEpoch) return
            val old = mutable.value
            val merged = (old.messages + history.messages).associateBy { it.id }.values.sortedBy { it.sequence }.takeLast(600)
            mutable.value = old.copy(messages = merged, history = if (before == null) history else old.history,
                nextBefore = if (before != null || old.messages.isEmpty()) history.nextBefore else old.nextBefore,
                historyError = null, loadingHistory = false)
        } catch (cancel: CancellationException) { throw cancel }
        catch (error: Exception) {
            if (attempt == epoch && selection == activeEpoch) mutable.value = mutable.value.copy(loadingHistory = false,
                historyError = if (error is BridgeHttpError) error.message else "Connection interrupted. Reconnecting…",
                online = if (error is BridgeHttpError && error.status != 401) mutable.value.online else false)
        }
    }
    fun older() { mutable.value.nextBefore?.let { before -> viewModelScope.launch { refreshHistory(before) } } }
    fun draft(text: String) { val key = mutable.value.activeKey ?: return; mutable.value = mutable.value.copy(drafts = mutable.value.drafts + (key to text)) }
    fun hide(key: String) {
        val hidden = mutable.value.hidden + "${mutable.value.snapshot?.computer?.id}:$key"
        prefs.edit().putStringSet("hidden", hidden).apply(); mutable.value = mutable.value.copy(hidden = hidden)
    }
    fun restore() { prefs.edit().remove("hidden").apply(); mutable.value = mutable.value.copy(hidden = emptySet()) }
    fun acknowledgeUncertain() {
        val key = "${mutable.value.snapshot?.computer?.id}:${mutable.value.activeKey}"
        val next = mutable.value.uncertainKeys - key
        prefs.edit().putStringSet("uncertain", next).apply()
        mutable.value = mutable.value.copy(uncertainKeys = next, delivery = null)
    }
    fun send() {
        val current = connection ?: return
        val key = mutable.value.activeKey ?: return
        val text = mutable.value.drafts[key].orEmpty()
        if (text.isBlank() || text.length > 8000 || mutable.value.sending || !mutable.value.online || "${mutable.value.snapshot?.computer?.id}:$key" in mutable.value.uncertainKeys) return
        submit(current, key, "/api/sessions/$key/messages", BridgeCodec.command(text, UUID.randomUUID().toString()), true)
    }
    fun answer(requestId: String, answers: Map<String, List<String>>) {
        val current = connection ?: return; val key = mutable.value.activeKey ?: return
        if (mutable.value.sending || !mutable.value.online) return
        submit(current, key, "/api/sessions/$key/questions/$requestId/answer", BridgeCodec.answer(answers), false)
    }
    private fun submit(current: BridgeConnection, key: String, path: String, body: String, clearDraft: Boolean) {
        val attempt = epoch
        val identity = "${mutable.value.snapshot?.computer?.id}:$key"
        mutable.value = mutable.value.copy(sending = true, delivery = "Submitting…")
        viewModelScope.launch {
            var outcome = "unknown"
            val delivery = try { val receipt = BridgeCodec.receipt(request(current, path, body)); outcome = receipt.status; receipt.displayText }
                catch (error: Exception) { if (error is BridgeHttpError && error.status < 500) { outcome = "rejected"; error.message ?: "Request rejected." }
                    else "Delivery is uncertain. Check this chat on your Mac before sending again." }
            if (attempt != epoch) return@launch
            val uncertain = if (outcome == "unknown") mutable.value.uncertainKeys + identity else mutable.value.uncertainKeys
            prefs.edit().putStringSet("uncertain", uncertain).apply()
            mutable.value = mutable.value.copy(sending = false,
                delivery = if (mutable.value.activeKey == key) delivery else mutable.value.delivery,
                drafts = if (clearDraft && outcome in setOf("queued", "sent_to_inbox")) mutable.value.drafts - key else mutable.value.drafts,
                uncertainKeys = uncertain)
            refreshHistory()
        }
    }
}
