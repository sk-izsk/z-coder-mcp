package com.izsk.zcoder

import androidx.compose.animation.core.*
import kotlinx.coroutines.flow.first
import android.content.Intent
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.selected
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.unit.dp
import androidx.compose.ui.platform.LocalContext
import com.izsk.zcoder.shared.*

internal fun metric(value:Double?):String = value?.let {java.text.NumberFormat.getIntegerInstance().format(it)} ?: "Unavailable"
internal fun localTime(value:String?):String = value?.let {runCatching {java.time.OffsetDateTime.parse(it).atZoneSameInstant(java.time.ZoneId.systemDefault()).format(java.time.format.DateTimeFormatter.ofLocalizedDateTime(java.time.format.FormatStyle.SHORT))}.getOrDefault(it)} ?: "Unavailable"

@Composable internal fun AccountUsage(state:BridgeUiState,model:BridgeViewModel) {
    var confirm by remember {mutableStateOf(false)}
    var resetBinding by remember {mutableStateOf<String?>(null)}
    if(confirm) AlertDialog(onDismissRequest={confirm=false},title={Text("Use a banked Codex reset?")},text={Text("This consumes one saved reset if the provider finds eligible usage. Review your remaining allowance first. It does not buy a reset.")},confirmButton={TextButton(onClick={confirm=false;resetBinding?.let(model::redeemReset)}) {Text("Use saved reset")}},dismissButton={TextButton(onClick={confirm=false}) {Text("Cancel")}})
    val context=LocalContext.current
    LaunchedEffect(state.online,state.selectedComputer) {if(state.online) model.loadUsageHistory()}
    LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
        state.delivery?.let {item {Text(it)}}
        val accounts=state.usage?.accounts.orEmpty()
        state.usage?.suggestion?.let {item {Text(it,style=MaterialTheme.typography.titleMedium)}}
        if(accounts.isEmpty()) item {Panel {Text("Usage unavailable",style=MaterialTheme.typography.titleLarge);Text("Connect a computer with a supported account-usage source.")}}
        itemsIndexed(accounts,key={index,account->account.provider+account.label+index}) {_,account -> Panel {
            Text(account.label,style=MaterialTheme.typography.titleLarge)
            account.plan?.let {Text(it,style=MaterialTheme.typography.labelLarge)}
            if(account.stale || !state.online) Text("Not updated recently. Showing the last known numbers.",color=MaterialTheme.colorScheme.error)
            account.windows.forEach {window ->
                Text(window.label,style=MaterialTheme.typography.titleSmall)
                Text(window.usedPercent?.let {"${metric(it)}% used, ${metric(window.remainingPercent)}% left"} ?: "Unavailable")
                window.usedPercent?.let {LinearProgressIndicator(progress={(it/100).toFloat().coerceIn(0f,1f)},modifier=Modifier.fillMaxWidth())}
                when(window.pace) {
                    "runs_out"->Text("At this pace it runs out ${localTime(window.runsOutAt)}",color=MaterialTheme.colorScheme.error)
                    "lasts"->Quiet("At this pace it lasts until the reset")
                    "used_up"->Text("Used up",color=MaterialTheme.colorScheme.error)
                }
                Text("Resets ${localTime(window.resetsAt)}",style=MaterialTheme.typography.bodySmall)
            }
            account.resets?.let {resets->
                Text(resets.availableCount?.let {if(it==1) "1 saved reset available" else "$it saved resets available"} ?: "Saved reset availability unknown")
                resets.credits.filter {it.status=="available"}.forEach {credit->Text("${credit.title}, expires ${localTime(credit.expiresAt)}",style=MaterialTheme.typography.bodySmall)}
                if((resets.availableCount ?: 0)>0 && !account.stale && state.online && account.accountBinding!=null) Button(onClick={resetBinding=account.accountBinding;confirm=true}) {Text("Review saved reset")}
            }
            TextButton(onClick={context.startActivity(Intent(Intent.ACTION_VIEW,android.net.Uri.parse(if(account.provider=="claude") "https://claude.ai/settings/usage" else "https://chatgpt.com/codex/settings/usage")))}) {Text("Open official Usage & offers")}
            Text("Updated ${localTime(account.sourceUpdatedAt)} from ${account.source}",style=MaterialTheme.typography.labelSmall)
        }}
        state.usageHistory?.takeIf {history->history.days.any {it.total>0}}?.let {item {Week(it)}}
    }
}

@Composable private fun Week(history:UsageHistory) {
    val dark=isSystemInDarkTheme();val c=MaterialTheme.colorScheme
    var picked by remember(history.days.lastOrNull()?.day) {mutableStateOf<Int?>(null)}
    val most=history.days.maxOf {it.total}
    fun name(day:String,style:java.time.format.TextStyle)=java.time.LocalDate.parse(day).dayOfWeek.getDisplayName(style,java.util.Locale.getDefault())
    Panel {
        Text("Last 7 days",style=MaterialTheme.typography.titleLarge)
        val day=history.days[picked ?: history.days.lastIndex]
        Text("${name(day.day,java.time.format.TextStyle.FULL)}: ${BridgeCodec.tokens(day.total)} tokens")
        // The legend doubles as the values of the chosen day.
        Row(horizontalArrangement=Arrangement.spacedBy(20.dp)) {listOf(Triple("claude","Claude",day.claude),Triple("codex","Codex",day.codex)).forEach {(id,label,value)->
            Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {Box(Modifier.size(10.dp).background(providerColor(id,dark),CircleShape));Text("$label ${BridgeCodec.tokens(value)}",style=MaterialTheme.typography.bodyMedium)}
        }}
        Row(Modifier.fillMaxWidth().padding(top=8.dp),verticalAlignment=Alignment.Bottom) {history.days.forEachIndexed {index,item->
            Column(Modifier.weight(1f).clip(RoundedCornerShape(8.dp)).clickable {picked=if(picked==index) null else index}.semantics(mergeDescendants=true) {selected=index==picked;contentDescription="${name(item.day,java.time.format.TextStyle.FULL)}, Claude ${BridgeCodec.tokens(item.claude)}, Codex ${BridgeCodec.tokens(item.codex)} tokens"},horizontalAlignment=Alignment.CenterHorizontally) {
                Column(Modifier.height(140.dp).width(24.dp).alpha(if(picked==null || index==picked) 1f else .55f),verticalArrangement=Arrangement.spacedBy(2.dp,Alignment.Bottom)) {
                    listOf("codex" to item.codex,"claude" to item.claude).filter {it.second>0}.forEachIndexed {part,(id,value)->
                        Box(Modifier.fillMaxWidth().height(maxOf(2f,136f*value/most).dp).background(providerColor(id,dark),if(part==0) RoundedCornerShape(topStart=4.dp,topEnd=4.dp) else RoundedCornerShape(0.dp)))
                    }
                }
                HorizontalDivider(color=c.outlineVariant)
                Text(name(item.day,java.time.format.TextStyle.SHORT),Modifier.padding(vertical=8.dp),style=MaterialTheme.typography.bodySmall,color=if(index==picked) c.onSurface else c.onSurfaceVariant)
            }
        }}
        Shares("By project",history.projects);Shares("By model",history.models)
        BridgeCodec.apiValue(history.cost)?.let {Quiet("$it Your plan is not billed this way.")}
        Quiet("Counts the chats Z Coder can see on this computer, including text read from the cache.")
    }
}

@Composable private fun Shares(title:String,rows:List<UsageShare>) {
    if(rows.isEmpty()) return
    Text(title,Modifier.padding(top=8.dp),style=MaterialTheme.typography.titleSmall)
    rows.forEach {Row(Modifier.fillMaxWidth()) {Text(it.name,Modifier.weight(1f),maxLines=1,overflow=androidx.compose.ui.text.style.TextOverflow.Ellipsis);Text(BridgeCodec.tokens(it.tokens),color=MaterialTheme.colorScheme.onSurfaceVariant)}}
}
