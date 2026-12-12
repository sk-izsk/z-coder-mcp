package com.izsk.zcoder.shared

import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** Local-prototype credentials. Never include the token in logs or diagnostics. */
class BridgeConnection(val baseUrl: String, val token: String) {
    override fun toString() = "BridgeConnection($baseUrl, token=redacted)"
}

@Serializable data class BridgeComputer(val id: String, val name: String)
@Serializable data class BridgeCapabilities(
    val readMessages: Boolean = false, val sendMessage: Boolean = false,
    val resolveStructuredQuestion: Boolean = false, val answerApproval: Boolean = false,
)
@Serializable data class BridgeSession(
    val key: String, val id: String, val computerId: String, val provider: String,
    val title: String, val project: String, val capabilities: BridgeCapabilities,
    val preview: String = "", val availability: String = "unknown", val statusDetail: String = "",
) {
    val providerName: String get() = if (provider == "claude") "Claude" else "Codex"
}
@Serializable data class BridgeSnapshot(val computer: BridgeComputer, val sessions: List<BridgeSession>)
@Serializable data class BridgeMessage(val id: String, val role: String, val text: String, val timestamp: String? = null, val sequence: Long = 0)
@Serializable data class BridgeQuestion(
    val text: String, val options: List<String> = emptyList(), val multiSelect: Boolean = false,
    val descriptions: Map<String, String> = emptyMap(),
)
@Serializable data class BridgeRequest(
    val id: String, val questions: List<BridgeQuestion>, val state: String,
    val canResolve: Boolean = false, val replyAsChat: Boolean = false, val expiresAt: Double? = null,
)
@Serializable data class BridgeHistory(
    val messages: List<BridgeMessage>, val questions: List<BridgeRequest> = emptyList(),
    val partial: Boolean = false, val truncated: Boolean = false, val nextBefore: Long? = null,
)
@Serializable data class BridgeReceipt(
    val status: String, val commandId: String? = null, val deliveryConfirmed: Boolean = false,
    val message: String? = null, val requestId: String? = null,
) {
    val displayText: String get() = when (status) {
        "queued" -> "Queued on your Mac. The desktop chat must be open to continue."
        "sent_to_inbox" -> "Submitted to Claude. Waiting for its reply."
        "answer_submitted" -> "Answer submitted. Waiting for Claude to continue."
        "rejected" -> message ?: "The desktop rejected this message."
        else -> "Delivery is uncertain. Check the conversation before sending again."
    }
}
@Serializable private data class SendCommand(val text: String, val commandId: String)
@Serializable private data class AnswerCommand(val answers: Map<String, List<String>>)

object BridgeCodec {
    private val json = Json { ignoreUnknownKeys = true }

    @Throws(Exception::class)
    fun connection(link: String): BridgeConnection {
        // Deliberately limited to literal private IPv4/loopback for this HTTP LAN prototype.
        // Production enrollment/TLS is a separate protocol, not a switch to permit public HTTP.
        val match = Regex("^http://((?:[0-9]{1,3}\\.){3}[0-9]{1,3}):([0-9]{1,5})/?#key=([A-Za-z0-9_-]{32,256})$")
            .matchEntire(link.trim()) ?: throw IllegalArgumentException("Paste the complete local connection link from your Mac.")
        val octets = match.groupValues[1].split('.').map { it.toInt() }
        require(octets.all { it in 0..255 } && (octets[0] == 10 || octets[0] == 127 ||
            (octets[0] == 192 && octets[1] == 168) || (octets[0] == 172 && octets[1] in 16..31))) {
            "This test build connects only to a private LAN address."
        }
        val port = match.groupValues[2].toInt()
        require(port in 1..65535) { "Invalid bridge port." }
        return BridgeConnection("http://${match.groupValues[1]}:$port", match.groupValues[3])
    }

    @Throws(Exception::class) fun snapshot(value: String): BridgeSnapshot = json.decodeFromString(value)
    @Throws(Exception::class) fun history(value: String): BridgeHistory = json.decodeFromString(value)
    @Throws(Exception::class) fun receipt(value: String): BridgeReceipt = json.decodeFromString(value)
    fun command(text: String, commandId: String): String = json.encodeToString(SendCommand(text, commandId))
    fun answer(answers: Map<String, List<String>>): String = json.encodeToString(AnswerCommand(answers))
    fun error(value: String, status: Int): String = runCatching {
        json.parseToJsonElement(value).jsonObject["error"]?.jsonPrimitive?.content
    }.getOrNull() ?: "The bridge returned HTTP $status."
    fun search(sessions: List<BridgeSession>, query: String, provider: String): List<BridgeSession> {
        val words = query.lowercase().split(Regex("\\s+")).filter { it.isNotEmpty() }
        return sessions.filter { session ->
            (provider == "All" || session.providerName == provider) &&
                words.all { it in "${session.project} ${session.title} ${session.preview}".lowercase() }
        }
    }
}
