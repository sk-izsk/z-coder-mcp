package com.izsk.zcoder

import android.os.Bundle
import android.content.Intent
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.izsk.zcoder.shared.*
import dev.chrisbanes.haze.HazeState
import dev.chrisbanes.haze.HazeTint
import dev.chrisbanes.haze.hazeEffect
import dev.chrisbanes.haze.hazeSource

class MainActivity : ComponentActivity() {
    private var incomingLink by mutableStateOf<String?>(null)
    private fun accept(intent: Intent) {
        val uri = intent.data
        if (uri?.scheme == "zcoder" && uri.host == "connect") incomingLink = uri.getQueryParameter("link")
    }
    override fun onNewIntent(intent: Intent) { super.onNewIntent(intent); setIntent(intent); accept(intent) }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        accept(intent)
        setContent {
            MaterialTheme(colorScheme = if (isSystemInDarkTheme()) darkColorScheme(
                background = Color.Black, surface = Color(0xFF090B0F), surfaceContainer = Color(0xFF151820),
                primary = Color(0xFF92B7FF), onPrimary = Color(0xFF071A38), onSurface = Color(0xFFF0F2F7),
                primaryContainer = Color(0xFF10223E), onPrimaryContainer = Color(0xFFDCE8FF),
                onSurfaceVariant = Color(0xFFB6BDC9), outline = Color(0xFF444B58),
            ) else lightColorScheme(primary = Color(0xFF2859C5), background = Color(0xFFF5F7FC), surface = Color.White)) {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background,
                    contentColor = MaterialTheme.colorScheme.onSurface) {
                    LiveApp(incomingLink, { incomingLink = null })
                }
            }
        }
    }
}

@Composable private fun GlassPanel(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    val c = MaterialTheme.colorScheme
    CompositionLocalProvider(LocalContentColor provides c.onSurface) {
        Column(modifier.clip(RoundedCornerShape(24.dp)).background(Brush.verticalGradient(listOf(c.surface.copy(alpha=.94f), c.surfaceContainer.copy(alpha=.82f))))
            .border(1.dp,c.outline.copy(alpha=.24f),RoundedCornerShape(24.dp)).padding(18.dp), verticalArrangement=Arrangement.spacedBy(10.dp), content=content)
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable private fun LiveApp(incomingLink: String?, consumeLink: () -> Unit, model: BridgeViewModel = viewModel()) {
    LaunchedEffect(incomingLink) { incomingLink?.let { model.connect(it, true); consumeLink() } }
    val state by model.state.collectAsStateWithLifecycle()
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    DisposableEffect(lifecycle) {
        val observer=LifecycleEventObserver { _,_ -> model.foreground(lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) }
        lifecycle.addObserver(observer); model.foreground(lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED))
        onDispose { lifecycle.removeObserver(observer); model.foreground(false) }
    }
    var tab by rememberSaveable { mutableStateOf("Computers") }
    var chats by rememberSaveable { mutableStateOf(false) }
    var setup by rememberSaveable { mutableStateOf(false) }
    var details by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    var provider by rememberSaveable { mutableStateOf("All") }
    var removing by remember { mutableStateOf<BridgeSession?>(null) }
    val chat=state.snapshot?.sessions?.find { it.key==state.activeKey }
    val haze=remember { HazeState() }; val c=MaterialTheme.colorScheme
    fun back() { if(details) details=false else if(state.activeKey!=null) model.select(null) else chats=false }
    BackHandler(chats || state.activeKey!=null || details) { back() }
    Box(Modifier.fillMaxSize().background(c.background)) {
        Box(Modifier.fillMaxWidth().height(220.dp).background(Brush.verticalGradient(listOf(c.primary.copy(alpha=.07f),Color.Transparent))))
        Scaffold(containerColor=Color.Transparent, topBar={ TopAppBar(title={ Column {
            Text(if(details) "Chat details" else chat?.title ?: if(chats) "Conversations" else "Z Coder",maxLines=1,overflow=TextOverflow.Ellipsis)
            if(chat!=null) Text("${chat.providerName} · ${chat.project}",style=MaterialTheme.typography.labelMedium,color=c.onSurfaceVariant)
        } },navigationIcon={ if(chats || state.activeKey!=null) TextButton(onClick={ back() }) { Text("Back") } },
            actions={ if(chat!=null && !details) TextButton(onClick={details=true}) {Text("Details")}
                else if(!chats) TextButton(onClick={setup=true}) {Text("Connect")} },
            colors=TopAppBarDefaults.topAppBarColors(containerColor=Color.Transparent),
            modifier=Modifier.hazeEffect(haze) { backgroundColor=c.background; tints=listOf(HazeTint(c.surface.copy(alpha=.8f))); blurRadius=16.dp }) },
            bottomBar={ if(!chats && state.activeKey==null) NavigationBar(containerColor=c.surface.copy(alpha=.92f),modifier=Modifier.padding(horizontal=20.dp,vertical=8.dp).clip(RoundedCornerShape(28.dp))) {
                listOf("Computers","Usage").forEach { label -> NavigationBarItem(tab==label,{tab=label},icon={Text(if(label=="Computers") "PC" else "%")},label={Text(label)}) }
            } }
        ) { insets -> Column(Modifier.padding(insets).fillMaxSize().hazeSource(haze)) {
            if(state.connecting) LinearProgressIndicator(Modifier.fillMaxWidth())
            when {
                (state.activeKey!=null || chats) && !state.online -> GlassPanel(Modifier.padding(20.dp)) {
                    Text(if(state.keyRejected) "Pair again" else "Mac offline",style=MaterialTheme.typography.headlineSmall)
                    Text(state.error ?: "Reconnecting. Your draft is preserved; sending is paused.")
                    Button(onClick={if(state.keyRejected) setup=true else model.retry()}) { Text(if(state.keyRejected) "Paste connection link" else "Retry connection") }
                }
                details && chat!=null -> LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
                    item { GlassPanel { Text(chat.title,style=MaterialTheme.typography.titleLarge);Text("${chat.providerName} · ${chat.project}");Text(state.snapshot?.computer?.name.orEmpty());Text(chat.statusDetail) } }
                    item { GlassPanel { Text("Context & tokens",style=MaterialTheme.typography.titleMedium);Text("Unavailable from this bridge. Chat history is live; telemetry is a later connection.") } }
                    item { GlassPanel { Text("Estimated API-equivalent cost",style=MaterialTheme.typography.titleMedium);Text("Unavailable. Subscription billing is separate.") } }
                }
                chat!=null -> Conversation(state,chat,model)
                chats -> {
                    OutlinedTextField(query,{query=it},label={Text("Search projects and chats")},singleLine=true,shape=RoundedCornerShape(24.dp),modifier=Modifier.fillMaxWidth().padding(horizontal=20.dp))
                    Row(Modifier.padding(horizontal=20.dp),horizontalArrangement=Arrangement.spacedBy(8.dp)) { listOf("All","Claude","Codex").forEach { label -> FilterChip(provider==label,{provider=label},label={Text(label)},shape=CircleShape) } }
                    val sessions=BridgeCodec.search(state.snapshot?.sessions.orEmpty().filter {"${it.computerId}:${it.key}" !in state.hidden},query,provider)
                    LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
                        if(sessions.isEmpty()) item {Text("No conversations match. Only enrolled test chats appear in this build.")}
                        items(sessions,key={"${it.computerId}:${it.key}"}) { item -> GlassPanel(Modifier.fillMaxWidth().clickable {model.select(item.key)}) {
                            Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(12.dp)) {
                                ProviderBadge(item.providerName)
                                Column(Modifier.weight(1f)) {Text(item.title,style=MaterialTheme.typography.titleMedium);Text("${item.providerName} · ${item.project}",style=MaterialTheme.typography.labelMedium,color=c.onSurfaceVariant)}
                                TextButton(onClick={removing=item}) {Text("Hide")}
                            }
                            Text(item.preview.ifEmpty {"Open conversation"},maxLines=2,overflow=TextOverflow.Ellipsis,color=c.onSurfaceVariant)
                            if(!item.capabilities.sendMessage) Text("Desktop session closed · history available",style=MaterialTheme.typography.labelSmall)
                        } }
                        if(state.hidden.isNotEmpty()) item {TextButton(onClick=model::restore) {Text("Restore hidden chats")}}
                    }
                }
                tab=="Usage" -> LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
                    item {Text("Account usage",style=MaterialTheme.typography.headlineMedium)}
                    items(listOf("Claude","Codex")) { name -> GlassPanel(Modifier.fillMaxWidth()) {Text(name,style=MaterialTheme.typography.titleLarge);Text("5-hour window · Unavailable\nWeekly window · Unavailable");Text("The chat bridge does not collect account limits yet.",style=MaterialTheme.typography.bodySmall)} }
                }
                else -> LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(20.dp)) {
                    item {Column(verticalArrangement=Arrangement.spacedBy(8.dp)) {Text("Your work,\nwithin reach.",style=MaterialTheme.typography.headlineLarge);Text("Keep coding on your desktop. Pick up the conversation here.",color=c.onSurfaceVariant)}}
                    state.snapshot?.let { snapshot -> item {GlassPanel(Modifier.fillMaxWidth()) {
                        Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(10.dp)) {Box(Modifier.size(9.dp).background(if(state.online) Color(0xFF32BF78) else c.outline,CircleShape));Text(snapshot.computer.name,style=MaterialTheme.typography.titleLarge)}
                        Text(if(state.online) "Online · ${snapshot.sessions.size} enrolled conversations" else if(state.keyRejected) "Pair again · connection key rejected" else "Offline · reconnecting automatically")
                        Text("Local network test",style=MaterialTheme.typography.labelMedium,color=c.onSurfaceVariant)
                        Button(onClick={chats=true},enabled=state.online,shape=CircleShape) {Text("Open conversations")}
                        Row {TextButton(onClick=model::retry) {Text("Reconnect")};TextButton(onClick=model::disconnect) {Text("Remove computer")}}
                    } } }
                    if(state.snapshot==null) item {GlassPanel(Modifier.fillMaxWidth()) {Text("Connect your Mac",style=MaterialTheme.typography.titleLarge);Text("Open the private mobile setup page on your Mac, then paste its connection link.");Button(onClick={setup=true},shape=CircleShape) {Text("Add computer")}}}
                    state.error?.let {message -> item {Text(message,color=c.error)}}
                    item {Text("Foreground chat and question answers. Keep your Mac awake and the test chats open.",style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant)}
                }
            }
        } }
    }
    if(setup) ConnectionDialog({setup=false}) {link,remember -> model.connect(link,remember);setup=false}
    removing?.let {item -> AlertDialog(onDismissRequest={removing=null},title={Text("Hide this chat?")},text={Text("It stays on your Mac. Hidden chats can be restored here.")},confirmButton={TextButton(onClick={model.hide(item.key);removing=null}) {Text("Hide")}},dismissButton={TextButton(onClick={removing=null}) {Text("Cancel")}})}
}

@Composable private fun ProviderBadge(name:String) {Box(Modifier.size(44.dp).clip(RoundedCornerShape(15.dp)).background(MaterialTheme.colorScheme.primary.copy(alpha=.12f)),contentAlignment=Alignment.Center) {Text(if(name=="Claude") "Cl" else "Cx",color=MaterialTheme.colorScheme.primary,style=MaterialTheme.typography.titleSmall)}}

@Composable private fun ConnectionDialog(dismiss:()->Unit,connect:(String,Boolean)->Unit) {
    var link by remember {mutableStateOf("")};var remember by remember {mutableStateOf(true)};var error by remember {mutableStateOf<String?>(null)}
    AlertDialog(onDismissRequest=dismiss,title={Text("Connect your Mac")},text={Column(verticalArrangement=Arrangement.spacedBy(12.dp)) {
        Text("Paste the private connection link. This test build uses your local network.")
        OutlinedTextField(link,{link=it;error=null},label={Text("Connection link")},visualTransformation=PasswordVisualTransformation(),singleLine=true)
        Row(verticalAlignment=Alignment.CenterVertically) {Checkbox(remember,{remember=it});Text("Remember securely on this device")}
        error?.let {Text(it,color=MaterialTheme.colorScheme.error)}
    }},confirmButton={TextButton(onClick={try {BridgeCodec.connection(link);connect(link,remember)} catch(failure:Exception) {error=failure.message}},enabled=link.isNotBlank()) {Text("Connect")}},dismissButton={TextButton(onClick=dismiss) {Text("Cancel")}})
}

@Composable private fun Conversation(state:BridgeUiState,chat:BridgeSession,model:BridgeViewModel) {
    val listState=rememberLazyListState();var followLatest by remember(chat.key) {mutableStateOf(true)}
    LaunchedEffect(listState.isScrollInProgress) {if(listState.isScrollInProgress) followLatest=listState.layoutInfo.visibleItemsInfo.lastOrNull()?.index==listState.layoutInfo.totalItemsCount-1}
    LaunchedEffect(state.messages.lastOrNull()?.id) {if(followLatest && state.messages.isNotEmpty()) listState.scrollToItem(state.messages.size)}
    Column(Modifier.fillMaxSize().imePadding()) {
        LazyColumn(Modifier.weight(1f),state=listState,contentPadding=PaddingValues(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
            item {if(state.nextBefore!=null && state.messages.size<600) TextButton(onClick={followLatest=false;model.older()}) {Text("Load earlier messages")};if(state.loadingHistory) CircularProgressIndicator(Modifier.size(24.dp))}
            items(state.messages,key={it.id}) {message -> val outgoing=message.role=="user"
                Row(Modifier.fillMaxWidth(),horizontalArrangement=if(outgoing) Arrangement.End else Arrangement.Start) {
                    Column(Modifier.widthIn(max=620.dp).fillMaxWidth(if(outgoing) .9f else .97f).clip(RoundedCornerShape(22.dp)).background(if(outgoing) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainer).padding(16.dp),verticalArrangement=Arrangement.spacedBy(6.dp)) {
                        Text(if(outgoing) "You" else chat.providerName,style=MaterialTheme.typography.labelSmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                        SelectionContainer {Text(message.text,color=if(outgoing) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurface,fontFamily=if(message.text.contains("```")) FontFamily.Monospace else FontFamily.Default)}
                    }
                }
            }
            state.history?.questions?.forEach {request -> item(key="question:${request.id}") {QuestionPanel(request,state.sending) {model.answer(request.id,it)}}}
            state.historyError?.let {item {Text(it,color=MaterialTheme.colorScheme.error)}}
        }
        state.delivery?.let {Text(it,Modifier.padding(horizontal=20.dp,vertical=6.dp),style=MaterialTheme.typography.bodySmall)}
        val uncertain="${chat.computerId}:${chat.key}" in state.uncertainKeys
        if(uncertain) Column(Modifier.padding(horizontal=20.dp)) {
            Text("Delivery is uncertain. Check the Mac conversation before sending again.",style=MaterialTheme.typography.bodySmall)
            TextButton(onClick=model::acknowledgeUncertain) {Text("I checked the chat")}
        }
        if(state.history?.truncated==true) Text("Paged history · up to 600 messages in this test window",Modifier.padding(horizontal=20.dp),style=MaterialTheme.typography.labelSmall)
        val blocked=state.history?.questions?.any {it.state=="pending"}==true
        if(!chat.capabilities.sendMessage || blocked) Text(if(blocked) "Answer the pending question before sending another message." else chat.statusDetail,Modifier.padding(16.dp),style=MaterialTheme.typography.bodySmall)
        else Row(Modifier.padding(12.dp).clip(RoundedCornerShape(28.dp)).background(MaterialTheme.colorScheme.surface.copy(alpha=.95f)).border(1.dp,MaterialTheme.colorScheme.outline.copy(alpha=.25f),RoundedCornerShape(28.dp)).padding(8.dp),verticalAlignment=Alignment.Bottom,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
            val draft=state.drafts[chat.key].orEmpty()
            OutlinedTextField(draft,model::draft,placeholder={Text("Message ${chat.providerName}")},modifier=Modifier.weight(1f),maxLines=5,shape=RoundedCornerShape(22.dp))
            Button(onClick=model::send,enabled=draft.isNotBlank() && draft.length<=8000 && !state.sending && !uncertain && state.historyError==null,shape=CircleShape,contentPadding=PaddingValues(14.dp)) {Text(if(state.sending) "…" else "Send")}
        }
    }
}

@Composable private fun QuestionPanel(request:BridgeRequest,busy:Boolean,submit:(Map<String,List<String>>)->Unit) {
    val c=MaterialTheme.colorScheme
    var selections by remember(request.id) {mutableStateOf(emptyMap<String,List<String>>())}
    GlassPanel(Modifier.fillMaxWidth()) {
        Text("Needs your answer",style=MaterialTheme.typography.titleMedium,color=c.onSurface)
        request.questions.forEach {question -> Text(question.text,color=c.onSurface);question.options.forEach {option -> val selected=selections[question.text].orEmpty().contains(option)
            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).clickable(enabled=request.canResolve && !busy) {val old=selections[question.text].orEmpty();selections=selections+(question.text to if(question.multiSelect) (if(selected) old-option else old+option) else listOf(option))}.padding(8.dp),verticalAlignment=Alignment.CenterVertically) {
                if(question.multiSelect) Checkbox(selected,null,enabled=request.canResolve && !busy) else RadioButton(selected,null,enabled=request.canResolve && !busy)
                Text(option,Modifier.padding(start=8.dp),color=if(request.canResolve) c.onSurface else c.onSurfaceVariant)
            }
        } }
        if(request.canResolve) Button(onClick={submit(selections)},enabled=!busy && request.questions.all {selections[it.text].orEmpty().isNotEmpty()}) {Text("Submit answer")}
        else Text("Answer this native form in the desktop app.",style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant)
    }
}
