package com.izsk.zcoder

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.background
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.izsk.zcoder.shared.*

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = if (isSystemInDarkTheme()) darkColorScheme() else lightColorScheme(primary = Color(0xFF2458C6))) {
                CompanionApp()
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable private fun CompanionApp() {
    var tab by rememberSaveable { mutableStateOf("Computers") }
    var computerId by rememberSaveable { mutableStateOf<String?>(null) }
    var chatId by rememberSaveable { mutableStateOf<String?>(null) }
    var details by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    var provider by rememberSaveable { mutableStateOf("All") }
    var hiddenIds by rememberSaveable { mutableStateOf(emptyList<String>()) }
    var removeChat by remember { mutableStateOf<Chat?>(null) }
    var notice by remember { mutableStateOf<String?>(null) }
    val computers = remember { DemoCatalog.computers() }
    val computer = computers.find { it.id == computerId }
    val chat = DemoCatalog.chats().find { it.id == chatId }
    fun back() { if (details) details = false else if (chatId != null) chatId = null else computerId = null }
    BackHandler(computerId != null) { back() }
    Scaffold(
        topBar = { TopAppBar(title = { Text(if (details) "Chat details" else chat?.title ?: computer?.name ?: "Z Coder") },
            navigationIcon = { if (computerId != null) TextButton(onClick = { back() }) { Text("Back") } },
            actions = { if (chat != null && !details) TextButton(onClick = { details = true }) { Text("Details") } }) },
        bottomBar = { if (computerId == null) NavigationBar {
            listOf("Computers", "Usage").forEach { label -> NavigationBarItem(selected = tab == label,
                onClick = { tab = label }, icon = { Text(if (label == "Computers") "PC" else "%") }, label = { Text(label) }) }
        } },
    ) { insets ->
        Column(Modifier.padding(insets).fillMaxSize()) {
            Text("Preview · Sample data", style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(horizontal = 20.dp, vertical = 8.dp))
            when {
                details && chat != null -> LazyColumn {
                    item { InfoRow("${chat.provider} · ${chat.project}", "${chat.title}\nComputer: ${computer?.name}") }
                    item { InfoRow("Context window", "Unavailable · Waiting for a provider measurement") }
                    item { InfoRow("Token usage", "Unavailable · Input, output and cached tokens will appear separately") }
                    item { InfoRow("Estimated API-equivalent cost", "Unavailable · This is separate from subscription billing") }
                }
                chat != null -> {
                    LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        items(listOf("Your desktop conversations will appear here.", chat.preview), key = { it }) { message ->
                            Surface(shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.surfaceContainer) {
                                Text(message, Modifier.padding(16.dp))
                            }
                        }
                    }
                    Text("Sending and question answers connect in the next milestone.", Modifier.padding(20.dp), style = MaterialTheme.typography.bodySmall)
                }
                computer != null -> {
                    OutlinedTextField(query, { query = it }, label = { Text("Search projects and conversations") },
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp), singleLine = true)
                    Row(Modifier.padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("All", "Claude", "Codex").forEach { label -> FilterChip(selected = provider == label, onClick = { provider = label }, label = { Text(label) }) }
                    }
                    val visible = DemoCatalog.search(DemoCatalog.chats().filter { it.computerId == computer.id && it.id !in hiddenIds }, query, provider)
                    LazyColumn {
                        if (visible.isEmpty()) item { InfoRow("No conversations", "Try another search or restore hidden sample chats.") }
                        items(visible, key = { "${it.computerId}:${it.provider}:${it.id}" }) { item ->
                            ListItem(headlineContent = { Text(item.title) }, supportingContent = { Text("${item.provider} · ${item.project}\n${item.preview}") },
                                leadingContent = { Text(if (item.unread) "New" else "Read", style = MaterialTheme.typography.labelSmall) },
                                trailingContent = { Column { TextButton(onClick = { chatId = item.id }) { Text("Open") }; TextButton(onClick = { removeChat = item }) { Text("Remove") } } })
                            HorizontalDivider()
                        }
                        if (hiddenIds.isNotEmpty()) item { TextButton(onClick = { hiddenIds = emptyList() }) { Text("Restore hidden sample chats") } }
                    }
                }
                tab == "Usage" -> LazyColumn {
                    item { InfoRow("Account usage", "Usage is separate from each chat's context window and token count.") }
                    items(listOf("Claude", "Codex"), key = { it }) { name ->
                        InfoRow(name, "5-hour window: unavailable\nWeekly window: unavailable\nConnect a computer to load reported values.")
                    }
                }
                else -> LazyColumn {
                    item { InfoRow("Your computers", "Follow the work. Answer when it needs you.") }
                    items(computers, key = { it.id }) { item ->
                        ListItem(headlineContent = { Text(item.name) }, supportingContent = { Text("${item.state.label}\n${item.detail}") },
                            leadingContent = { Box(Modifier.size(12.dp).background(when (item.state) {
                                ConnectionState.ONLINE -> Color(0xFF247047)
                                ConnectionState.OFFLINE -> MaterialTheme.colorScheme.outline
                                else -> Color(0xFFA96500)
                            }, CircleShape)) },
                            trailingContent = { TextButton(onClick = { if (item.state.canOpenChats) computerId = item.id else notice = "${item.state.label}: ${item.detail}. Chat entry is unavailable." }) {
                                Text(if (item.state.canOpenChats) "Open" else "Details")
                            } })
                        HorizontalDivider()
                    }
                    item { TextButton(onClick = { notice = "QR pairing will be connected to the companion service in a later milestone." }, modifier = Modifier.padding(12.dp)) { Text("Add computer") } }
                }
            }
        }
    }
    removeChat?.let { item -> AlertDialog(onDismissRequest = { removeChat = null }, title = { Text("Remove from this app?") },
        text = { Text("The original desktop conversation stays on your computer. You can restore this sample chat.") },
        confirmButton = { TextButton(onClick = { hiddenIds = hiddenIds + item.id; removeChat = null }) { Text("Remove") } },
        dismissButton = { TextButton(onClick = { removeChat = null }) { Text("Cancel") } }) }
    notice?.let { message -> AlertDialog(onDismissRequest = { notice = null }, title = { Text("Connection details") }, text = { Text(message) },
        confirmButton = { TextButton(onClick = { notice = null }) { Text("Done") } }) }
}

@Composable private fun InfoRow(title: String, detail: String) {
    Column(Modifier.fillMaxWidth().padding(20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(title, style = MaterialTheme.typography.titleMedium)
        Text(detail, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
