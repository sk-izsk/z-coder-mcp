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
import androidx.compose.ui.Modifier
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
    LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
        state.delivery?.let {item {Text(it)}}
        val accounts=state.usage?.accounts.orEmpty()
        if(accounts.isEmpty()) item {Panel {Text("Usage unavailable",style=MaterialTheme.typography.titleLarge);Text("Connect a computer with a supported account-usage source.")}}
        itemsIndexed(accounts,key={index,account->account.provider+account.label+index}) {_,account -> Panel {
            Text(account.label,style=MaterialTheme.typography.titleLarge)
            account.plan?.let {Text(it,style=MaterialTheme.typography.labelLarge)}
            if(account.stale || !state.online) Text("Not updated recently. Showing the last known numbers.",color=MaterialTheme.colorScheme.error)
            account.windows.forEach {window ->
                Text(window.label,style=MaterialTheme.typography.titleSmall)
                Text(window.usedPercent?.let {"${metric(it)}% used, ${metric(window.remainingPercent)}% left"} ?: "Unavailable")
                window.usedPercent?.let {LinearProgressIndicator(progress={(it/100).toFloat().coerceIn(0f,1f)},modifier=Modifier.fillMaxWidth())}
                Text("Resets: ${localTime(window.resetsAt)}",style=MaterialTheme.typography.bodySmall)
            }
            account.resets?.let {resets->
                Text(resets.availableCount?.let {"$it saved resets available"} ?: "Saved reset availability unknown")
                resets.credits.filter {it.status=="available"}.forEach {credit->Text("${credit.title}, expires ${localTime(credit.expiresAt)}",style=MaterialTheme.typography.bodySmall)}
                if((resets.availableCount ?: 0)>0 && !account.stale && state.online && account.accountBinding!=null) Button(onClick={resetBinding=account.accountBinding;confirm=true}) {Text("Review saved reset")}
            }
            TextButton(onClick={context.startActivity(Intent(Intent.ACTION_VIEW,android.net.Uri.parse(if(account.provider=="claude") "https://claude.ai/settings/usage" else "https://chatgpt.com/codex/settings/usage")))}) {Text("Open official Usage & offers")}
            Text("Updated ${localTime(account.sourceUpdatedAt)} from ${account.source}",style=MaterialTheme.typography.labelSmall)
        }}
    }
}

