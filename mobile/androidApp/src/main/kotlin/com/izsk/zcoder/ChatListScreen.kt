package com.izsk.zcoder

import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.izsk.zcoder.shared.BridgeCodec
import com.izsk.zcoder.shared.BridgeSession
import java.time.*
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

/** Time for today, weekday for this week, otherwise a date. */
internal fun shortTime(epoch:Double):String {
    val at=Instant.ofEpochSecond(epoch.toLong()).atZone(ZoneId.systemDefault());val days=Duration.between(at.toLocalDate().atStartOfDay(),LocalDate.now().atStartOfDay()).toDays()
    return at.format(when {days<=0L->DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT);days<7->DateTimeFormatter.ofPattern("EEE");else->DateTimeFormatter.ofPattern("d MMM")})
}

@Composable internal fun ChatList(state:BridgeUiState,model:BridgeViewModel) {
    var query by rememberSaveable {mutableStateOf("")}
    var provider by rememberSaveable {mutableStateOf("All")}
    var hiding by remember {mutableStateOf<BridgeSession?>(null)}
    val sessions=BridgeCodec.search(state.snapshot?.sessions.orEmpty().filter {"${it.computerId}:${it.key}" !in state.hidden},query,provider)
    Column(Modifier.fillMaxSize()) {
        OutlinedTextField(query,{query=it;model.search(it,provider)},placeholder={Text("Search projects and chats")},leadingIcon={Glyph(R.drawable.ic_search)},
            trailingIcon={if(query.isNotEmpty()) GlyphButton(R.drawable.ic_close,"Clear search") {query="";model.search("",provider)}},
            singleLine=true,shape=CircleShape,modifier=Modifier.fillMaxWidth().padding(horizontal=16.dp))
        Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal=16.dp),horizontalArrangement=Arrangement.spacedBy(8.dp)) {
            listOf("All","Claude","Codex").forEach {label->FilterChip(provider==label,{provider=label;model.search(query,label)},{Text(label)})}
        }
        LazyColumn(Modifier.fillMaxSize(),contentPadding=PaddingValues(bottom=24.dp)) {
            if(sessions.isEmpty()) item {Quiet(if(query.isBlank()) "No chats yet. If you just connected, history may still be loading." else "Nothing matches “$query”.",Modifier.padding(24.dp))}
            items(sessions,key={"${it.computerId}:${it.key}"}) {item->ChatRow(item,item.key==state.activeKey,{model.select(item.key)},{name,value->model.setChat(item.key,name,value)}) {hiding=item}}
            if(state.snapshot?.nextCursor!=null) item {TextButton(model::moreChats,Modifier.padding(horizontal=8.dp),enabled=!state.loadingMoreChats) {Text(if(state.loadingMoreChats) "Loading…" else "Load more chats")}}
            if(state.hidden.isNotEmpty()) item {TextButton(model::restore,Modifier.padding(horizontal=8.dp)) {Text("Restore hidden chats")}}
        }
    }
    hiding?.let {item->AlertDialog({hiding=null},title={Text("Hide this chat?")},text={Text("It stays on your Mac. You can restore hidden chats at the end of this list.")},
        confirmButton={TextButton({model.hide(item.key);hiding=null}) {Text("Hide")}},dismissButton={TextButton({hiding=null}) {Text("Cancel")}})}
}

@Composable private fun ChatRow(item:BridgeSession,selected:Boolean,open:()->Unit,change:(String,Any)->Unit,hide:()->Unit) {
    val c=MaterialTheme.colorScheme;var menu by remember {mutableStateOf(false)}
    Surface(color=if(selected) c.surfaceContainerHigh else c.background,modifier=Modifier.fillMaxWidth().clickable(onClick=open)) {
        Row(Modifier.padding(start=16.dp,top=12.dp,bottom=12.dp),horizontalArrangement=Arrangement.spacedBy(12.dp)) {
            ProviderMark(item.provider)
            Column(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(2.dp)) {
                Text(item.title,style=MaterialTheme.typography.titleMedium,fontWeight=if(item.unread) FontWeight.Bold else FontWeight.Medium,maxLines=1,overflow=TextOverflow.Ellipsis)
                Text(item.preview.ifEmpty {item.statusDetail},maxLines=2,overflow=TextOverflow.Ellipsis,style=MaterialTheme.typography.bodyMedium,color=c.onSurfaceVariant)
                Text(if(item.muted) "${item.project}, muted" else item.project,maxLines=1,overflow=TextOverflow.Ellipsis,style=MaterialTheme.typography.labelMedium,color=c.primary)
            }
            Column(horizontalAlignment=Alignment.End) {
                Text(shortTime(item.updatedAt),Modifier.padding(end=16.dp),style=MaterialTheme.typography.labelMedium,color=if(item.unread) c.primary else c.onSurfaceVariant)
                Box {
                    GlyphButton(R.drawable.ic_more,"More for ${item.title}") {menu=true}
                    DropdownMenu(menu,{menu=false}) {DropdownMenuItem({Text(if(item.muted) "Unmute alerts" else "Mute alerts")},{menu=false;change("muted",!item.muted)});DropdownMenuItem({Text("Hide")},{menu=false;hide()})}
                }
            }
        }
    }
}
