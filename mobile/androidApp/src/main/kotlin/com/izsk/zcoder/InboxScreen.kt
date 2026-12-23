package com.izsk.zcoder

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.izsk.zcoder.shared.*

@OptIn(ExperimentalMaterial3Api::class)
@Composable internal fun InboxList(state:BridgeUiState,model:BridgeViewModel,openChat:(String,String)->Unit) {
    val inboxes=state.inboxes.values.sortedBy {it.computer.name}
    val waiting=inboxes.flatMap {inbox->inbox.waiting.map {inbox.computer to it}}
    val recent=inboxes.flatMap {inbox->inbox.recent.map {inbox.computer to it}}.sortedByDescending {it.second.createdAt}
    fun place(computer:BridgeComputer,project:String)=if(state.computers.size>1) "$project on ${computer.name}" else project
    LazyColumn(contentPadding=PaddingValues(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
        state.inboxNote?.let {note->item(key="note") {Quiet(note)}}
        if(waiting.isEmpty()) item(key="empty") {Column(Modifier.padding(vertical=24.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
            Text("Nothing is waiting for you",style=MaterialTheme.typography.titleLarge)
            Quiet("Questions and permission requests show up here while you are away from the Mac.")
        }}
        items(waiting,key={"${it.first.id}:${it.second.id}"}) {(computer,item)->
            RequestCard(item.request,item.id in state.answering,{
                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).clickable(onClickLabel="Open chat") {openChat(computer.id,item.sessionKey)},horizontalArrangement=Arrangement.spacedBy(12.dp),verticalAlignment=Alignment.CenterVertically) {
                    ProviderMark(item.provider)
                    Column(Modifier.weight(1f)) {
                        Text(item.title,style=MaterialTheme.typography.titleSmall,maxLines=2,overflow=TextOverflow.Ellipsis)
                        Text(place(computer,item.project),style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }) {answers,text->model.respond(computer.id,item.sessionKey,item.id,answers,text)}
        }
        if(recent.isNotEmpty()) {
            item(key="recent") {Row(verticalAlignment=Alignment.CenterVertically) {Text("Since you last looked",Modifier.weight(1f),style=MaterialTheme.typography.titleMedium);TextButton(model::clearRecent) {Text("Clear")}}}
            items(recent,key={"${it.first.id}:${it.second.sequence}"}) {(computer,event)->
                val failed=event.kind=="failed"
                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).clickable(onClickLabel="Open chat") {openChat(computer.id,event.sessionKey)}.padding(vertical=8.dp),horizontalArrangement=Arrangement.spacedBy(12.dp)) {
                    ProviderMark(event.provider)
                    Column(Modifier.weight(1f)) {
                        Text(event.title,style=MaterialTheme.typography.titleSmall,maxLines=1,overflow=TextOverflow.Ellipsis)
                        Text(if(failed) "Stopped with an error" else event.preview.ifEmpty {"Finished"},maxLines=2,overflow=TextOverflow.Ellipsis,style=MaterialTheme.typography.bodyMedium,color=if(failed) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
                        Text(place(computer,event.project),style=MaterialTheme.typography.labelMedium,color=MaterialTheme.colorScheme.primary)
                    }
                    Text(shortTime(event.createdAt),style=MaterialTheme.typography.labelMedium,color=MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
        items(inboxes,key={"presence:"+it.computer.id}) {inbox->Column(Modifier.padding(top=16.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
            Text(if(inboxes.size>1) "Where ${inbox.computer.name} asks" else "Where to ask you",style=MaterialTheme.typography.titleMedium)
            SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                listOf("auto" to "Automatic","phone" to "Phone","desk" to "Mac").forEachIndexed {index,(mode,label)->
                    SegmentedButton(inbox.presence.mode==mode,{model.askOn(inbox.computer.id,mode)},SegmentedButtonDefaults.itemShape(index,3)) {Text(label)}
                }
            }
            Quiet(when(inbox.presence.mode) {"phone"->"Everything comes here, even when you are at the Mac.";"desk"->"Everything stays on the Mac.";else->if(inbox.presence.answering=="desk") "You are using the Mac, so it asks there right now." else "You are away from the Mac, so it asks here right now."})
        }}
    }
}

/** One question or permission request, in the inbox and inside its chat. */
@Composable internal fun RequestCard(request:BridgeRequest,busy:Boolean,heading:(@Composable ()->Unit)?=null,submit:(Map<String,List<String>>,Map<String,String>)->Unit) {
    val c=MaterialTheme.colorScheme;val enabled=request.canResolve && !busy
    Panel(needsYou=true) {
        CompositionLocalProvider(LocalContentColor provides c.onSurface) {
            heading?.invoke()
            Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {NeedsYouDot();Text(request.approval?.title ?: if(request.kind=="approval") "Permission needed" else if(request.state=="resolution_unknown") "Asked on the desktop" else "Needs your answer",style=MaterialTheme.typography.titleMedium)}
            val approval=request.approval
            if(approval!=null && request.questions.isNotEmpty()) Approval(request.questions[0].text,approval,enabled,submit) else Choices(request,enabled,submit)
            if(!request.canResolve) Text("Answer this one in the desktop app.",style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant)
            else request.expiresAt?.let {Text("Goes back to the Mac at ${shortTime(it)} if you don’t answer.",style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant)}
        }
    }
}

@Composable private fun Approval(question:String,approval:ApprovalDetail,enabled:Boolean,submit:(Map<String,List<String>>,Map<String,String>)->Unit) {
    val c=MaterialTheme.colorScheme
    var full by remember(question) {mutableStateOf(false)}
    var denying by remember(question) {mutableStateOf(false)}
    var reason by remember(question) {mutableStateOf("")}
    var confirming by remember(question) {mutableStateOf(false)}
    val allow={submit(mapOf(question to listOf("Allow once")),emptyMap())}
    if(approval.note.isNotEmpty()) Text(approval.note)
    val command=if(full && approval.input.isNotEmpty()) approval.input else approval.command
    if(command.isNotEmpty()) SelectionContainer {Text(if(full || command.length<=600) command else command.take(600)+"…",Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(c.surface).padding(12.dp),fontFamily=FontFamily.Monospace,style=MaterialTheme.typography.bodyMedium)}
    if(approval.input.isNotEmpty()) TextButton({full=!full}) {Text(if(full) "Show less" else "Show the full request")}
    if(approval.folder.isNotEmpty()) Text("In ${approval.folder}",style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant)
    Text(approval.riskLabel,style=MaterialTheme.typography.labelLarge,color=if(approval.risk=="high") c.error else c.onSurface)
    if(denying) OutlinedTextField(reason,{reason=it.take(4000)},Modifier.fillMaxWidth(),label={Text("What should it do instead? (optional)")},maxLines=4)
    Row(horizontalArrangement=Arrangement.spacedBy(12.dp)) {
        OutlinedButton({if(denying) submit(mapOf(question to listOf("Deny")),mapOf(question to reason)) else denying=true},Modifier.weight(1f).heightIn(min=48.dp),enabled) {Text("Deny")}
        if(denying) TextButton({denying=false},Modifier.weight(1f).heightIn(min=48.dp)) {Text("Cancel")}
        else Button({if(approval.risk=="high") confirming=true else allow()},Modifier.weight(1f).heightIn(min=48.dp),enabled) {Text("Allow once")}
    }
    if(confirming) AlertDialog({confirming=false},title={Text("Allow this once?")},text={Text(approval.riskLabel)},
        confirmButton={TextButton({confirming=false;allow()}) {Text("Allow once",color=c.error)}},dismissButton={TextButton({confirming=false}) {Text("Cancel")}})
}

@Composable private fun Choices(request:BridgeRequest,enabled:Boolean,submit:(Map<String,List<String>>,Map<String,String>)->Unit) {
    val c=MaterialTheme.colorScheme
    var picked by remember(request.id) {mutableStateOf(emptyMap<String,List<String>>())}
    var written by remember(request.id) {mutableStateOf(emptyMap<String,String>())}
    request.questions.forEach {question->
        Text(question.text)
        question.options.forEach {option->
            val selected=option in picked[question.text].orEmpty()
            val row=Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).then(
                if(question.multiSelect) Modifier.toggleable(selected,enabled,Role.Checkbox) {on->val old=picked[question.text].orEmpty();picked=picked+(question.text to if(on) old+option else old-option)}
                else Modifier.selectable(selected,enabled,Role.RadioButton) {picked=picked+(question.text to listOf(option));written=written-question.text})
            Row(row.heightIn(min=48.dp).padding(8.dp),verticalAlignment=Alignment.CenterVertically) {
                if(question.multiSelect) Checkbox(selected,null,enabled=enabled) else RadioButton(selected,null,enabled=enabled)
                Column(Modifier.padding(start=8.dp)) {
                    Text(option)
                    question.descriptions[option]?.takeIf {it.isNotBlank()}?.let {Text(it,style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant)}
                }
            }
        }
        if(request.allowText && request.canResolve) OutlinedTextField(written[question.text].orEmpty(),{value->
            written=written+(question.text to value.take(4000))
            if(!question.multiSelect && value.isNotBlank()) picked=picked-question.text
        },Modifier.fillMaxWidth(),enabled,label={Text(if(question.options.isEmpty()) "Your answer" else "Or answer in your own words")},maxLines=5)
    }
    if(request.canResolve) Button({submit(picked.filterValues {it.isNotEmpty()},written)},Modifier.heightIn(min=48.dp),enabled && request.questions.all {picked[it.text].orEmpty().isNotEmpty() || !written[it.text].isNullOrBlank()}) {Text("Send answer")}
}
