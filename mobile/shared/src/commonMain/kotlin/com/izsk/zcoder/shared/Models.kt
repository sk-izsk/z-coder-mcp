package com.izsk.zcoder.shared

enum class ConnectionState(val label: String) {
    ONLINE("Online"), RECONNECTING("Reconnecting"), OFFLINE("Offline"), PAIRING_REQUIRED("Pair again");
    val canOpenChats: Boolean get() = this == ONLINE
}

data class Computer(val id: String, val name: String, val state: ConnectionState, val detail: String)
data class Chat(
    val id: String, val computerId: String, val provider: String,
    val project: String, val title: String, val preview: String, val unread: Boolean,
)

object DemoCatalog {
    fun computers() = listOf(
        Computer("demo-mac", "Mac mini", ConnectionState.ONLINE, "Demo computer · 2 conversations"),
        Computer("demo-laptop", "MacBook", ConnectionState.OFFLINE, "Demo computer · Last seen 12 minutes ago"),
        Computer("demo-pair", "Work computer", ConnectionState.PAIRING_REQUIRED, "Demo computer · Device trust expired"),
    )
    fun chats() = listOf(
        Chat("demo-claude", "demo-mac", "Claude", "z-coder-mcp", "Mobile companion", "Which layout would you prefer?", true),
        Chat("demo-codex", "demo-mac", "Codex", "z-coder-mcp", "Connection states", "Ready for your review.", false),
    )
    fun search(chats: List<Chat>, query: String, provider: String): List<Chat> {
        val words = query.lowercase().split(Regex("\\s+")).filter { it.isNotEmpty() }
        return chats.filter { chat ->
            (provider == "All" || chat.provider == provider) &&
                words.all { it in "${chat.project} ${chat.title} ${chat.preview}".lowercase() }
        }
    }
}
