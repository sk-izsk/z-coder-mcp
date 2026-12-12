package com.izsk.zcoder

import android.os.Bundle
import android.animation.ValueAnimator
import androidx.compose.animation.core.*
import androidx.compose.foundation.interaction.collectIsDraggedAsState
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.lifecycle.compose.currentStateAsState
import kotlinx.coroutines.flow.first
import kotlin.math.sin
import kotlin.math.PI
import androidx.activity.result.contract.ActivityResultContracts
import android.Manifest
import android.os.Build
import android.content.Intent
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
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
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.repeatOnLifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.izsk.zcoder.shared.*
import dev.chrisbanes.haze.HazeState
import dev.chrisbanes.haze.HazeTint
import dev.chrisbanes.haze.hazeEffect
import dev.chrisbanes.haze.hazeSource
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.barcode.common.Barcode
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.debounce

class MainActivity : ComponentActivity() {
    private val permission=registerForActivityResult(ActivityResultContracts.RequestPermission()) {}
    private var incomingChat by mutableStateOf<Pair<String,String?>?>(null)
    private var incomingLink by mutableStateOf<String?>(null)
    private fun accept(intent: Intent) {
        intent.getStringExtra("computer")?.let {incomingChat=it to intent.getStringExtra("session")}
        val uri = intent.data
        if (uri?.scheme == "zcoder" && uri.host == "connect") incomingLink = uri.getQueryParameter("link")
    }
    override fun onNewIntent(intent: Intent) { super.onNewIntent(intent); setIntent(intent); accept(intent) }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        accept(intent)
        if(Build.VERSION.SDK_INT>=33) permission.launch(Manifest.permission.POST_NOTIFICATIONS)
        setContent {
            MaterialTheme(colorScheme = if (isSystemInDarkTheme()) darkColorScheme(
                background = Color.Black, surface = Color(0xFF090B0F), surfaceContainer = Color(0xFF151820),
                primary = Color(0xFF92B7FF), onPrimary = Color(0xFF071A38), onSurface = Color(0xFFF0F2F7),
                primaryContainer = Color(0xFF10223E), onPrimaryContainer = Color(0xFFDCE8FF),
                onSurfaceVariant = Color(0xFFB6BDC9), outline = Color(0xFF444B58),
            ) else lightColorScheme(primary = Color(0xFF2859C5), background = Color(0xFFF5F7FC), surface = Color.White)) {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background,
                    contentColor = MaterialTheme.colorScheme.onSurface) {
                    LiveApp(incomingLink, { incomingLink = null }, incomingChat, {incomingChat=null})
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
@Composable private fun LiveApp(incomingLink: String?, consumeLink: () -> Unit, incomingChat:Pair<String,String?>?, consumeChat:()->Unit, model: BridgeViewModel = viewModel()) {
    LaunchedEffect(incomingLink) { incomingLink?.let { model.connect(it, true); consumeLink() } }
    val state by model.state.collectAsStateWithLifecycle()
    LaunchedEffect(incomingChat) {incomingChat?.let {model.switchComputer(it.first)}}

    val lifecycle = LocalLifecycleOwner.current.lifecycle
    DisposableEffect(lifecycle) {
        val observer=LifecycleEventObserver { _,_ -> model.foreground(lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) }
        lifecycle.addObserver(observer); model.foreground(lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED))
        onDispose { lifecycle.removeObserver(observer); model.foreground(false) }
    }
    var tab by rememberSaveable { mutableStateOf("Computers") }
    LaunchedEffect(state.online,state.selectedComputer,incomingChat) {incomingChat?.let {if(state.online && state.selectedComputer==it.first) {if(it.second=="@usage") {model.select(null);tab="Usage"} else model.select(it.second);consumeChat()}}}
    var chats by rememberSaveable { mutableStateOf(false) }
    var setup by rememberSaveable { mutableStateOf(false) }
    var details by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    var provider by rememberSaveable { mutableStateOf("All") }
    var removing by remember { mutableStateOf<BridgeSession?>(null) }
    val chat=state.activeSession ?: state.snapshot?.sessions?.find { it.key==state.activeKey }
    val haze=remember { HazeState() }; val c=MaterialTheme.colorScheme
    fun back() { if(details) details=false else if(state.activeKey!=null) model.select(null) else chats=false }
    BackHandler(chats || state.activeKey!=null || details) { back() }
    Box(Modifier.fillMaxSize().background(c.background)) {
        Box(Modifier.fillMaxWidth().height(220.dp).background(Brush.verticalGradient(listOf(c.primary.copy(alpha=.07f),Color.Transparent))))
        Scaffold(containerColor=Color.Transparent, topBar={ TopAppBar(title={ Column {
            Text(if(details) "Chat details" else chat?.title ?: if(chats) "Conversations" else "Z Coder",maxLines=1,overflow=TextOverflow.Ellipsis)
            if(chat!=null) Text("${chat.providerName} · ${chat.project}",style=MaterialTheme.typography.labelMedium,color=c.onSurfaceVariant)
        } },navigationIcon={ if(chats || state.activeKey!=null) TextButton(onClick={ back() }) { Text("Back") } },
            actions={ if(chat!=null && !details) TextButton(onClick={details=true;model.loadDetails()}) {Text("Details")}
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
                details && chat!=null -> ChatDiagnostics(state,chat,model)
                chat!=null -> Conversation(state,chat,model)
                chats -> {
                    OutlinedTextField(query,{query=it;model.search(query,provider)},label={Text("Search projects and chats")},singleLine=true,shape=RoundedCornerShape(24.dp),modifier=Modifier.fillMaxWidth().padding(horizontal=20.dp))
                    Row(Modifier.padding(horizontal=20.dp),horizontalArrangement=Arrangement.spacedBy(8.dp)) { listOf("All","Claude","Codex").forEach { label -> FilterChip(provider==label,{provider=label;model.search(query,provider)},label={Text(label)},shape=CircleShape) } }
                    val sessions=BridgeCodec.search(state.snapshot?.sessions.orEmpty().filter {"${it.computerId}:${it.key}" !in state.hidden},query,provider)
                    LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
                        if(sessions.isEmpty()) item {Text("No conversations match. History may still be indexing.")}
                        items(sessions,key={"${it.computerId}:${it.key}"}) { item -> GlassPanel(Modifier.fillMaxWidth().clickable {model.select(item.key)}) {
                            Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(12.dp)) {
                                ProviderBadge(item.providerName)
                                Column(Modifier.weight(1f)) {Text(item.title,style=MaterialTheme.typography.titleMedium,maxLines=2,overflow=TextOverflow.Ellipsis);if(item.unread) Text("New",color=c.primary,style=MaterialTheme.typography.labelSmall);Text("${item.providerName} · ${item.project}",style=MaterialTheme.typography.labelMedium,color=c.onSurfaceVariant)}
                                Column(horizontalAlignment=Alignment.End) {Text(java.time.Instant.ofEpochSecond(item.updatedAt.toLong()).atZone(java.time.ZoneId.systemDefault()).format(java.time.format.DateTimeFormatter.ofPattern("MMM d · HH:mm")),style=MaterialTheme.typography.labelSmall,color=c.onSurfaceVariant);TextButton(onClick={removing=item}) {Text("Hide")}}
                            }
                            Text(item.preview.ifEmpty {"Open conversation"},maxLines=2,overflow=TextOverflow.Ellipsis,color=c.onSurfaceVariant)
                            if(!item.capabilities.sendMessage) Text(item.statusDetail,style=MaterialTheme.typography.labelSmall,maxLines=2,overflow=TextOverflow.Ellipsis)
                        } }
                        if(state.snapshot?.nextCursor!=null) item { TextButton(onClick=model::moreChats,enabled=!state.loadingMoreChats) {Text(if(state.loadingMoreChats) "Loading…" else "Load more conversations")} }
                        if(state.hidden.isNotEmpty()) item {TextButton(onClick=model::restore) {Text("Restore hidden chats")}}
                    }
                }
                tab=="Usage" -> AccountUsage(state,model)
                else -> LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(20.dp)) {
                    item {Column(verticalArrangement=Arrangement.spacedBy(8.dp)) {Text("Your work,\nwithin reach.",style=MaterialTheme.typography.headlineLarge);Text("Keep coding on your desktop. Pick up the conversation here.",color=c.onSurfaceVariant)}}
                    items(state.computers.sortedBy {it.name.lowercase()},key={it.id}) {computer -> GlassPanel(Modifier.fillMaxWidth()) {
                        Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(10.dp)) {
                            Box(Modifier.size(9.dp).background(when(computer.status) {"online"->Color(0xFF32BF78);"pair_again"->Color(0xFFFFB04B);else->c.outline},CircleShape))
                            Text(computer.name,style=MaterialTheme.typography.titleLarge)
                        }
                        Text(when(computer.status) {"online"->"Online";"pair_again"->"Pair again · device key rejected";"offline"->"Offline · waiting for computer";else->"Checking connection…"})
                        Button(onClick={if(state.selectedComputer!=computer.id) model.switchComputer(computer.id) else chats=true},enabled=computer.status=="online") {Text("Open conversations")}
                        TextButton(onClick={model.switchComputer(computer.id)}) {Text("Reconnect")}
                        if(state.selectedComputer==computer.id) TextButton(onClick=model::disconnect) {Text("Remove computer")}
                    }}
                    if(state.snapshot==null) item {GlassPanel(Modifier.fillMaxWidth()) {Text("Connect your Mac",style=MaterialTheme.typography.titleLarge);Text("Open the private mobile setup page on your Mac, then paste its connection link.");Button(onClick={setup=true},shape=CircleShape) {Text("Add computer")}}}
                    state.error?.let {message -> item {Text(message,color=c.error)}}
                    item {Text(state.pushStatus,style=MaterialTheme.typography.bodySmall)}
                    item {Text("Keep the companion running on your Mac. Closed Claude chats are readable; replies require their desktop session.",style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant)}
                }
            }
        } }
    }
    if(setup) ConnectionDialog({setup=false},{address,code->model.pair(address,code);setup=false}) {link,remember -> model.connect(link,remember);setup=false}
    removing?.let {item -> AlertDialog(onDismissRequest={removing=null},title={Text("Hide this chat?")},text={Text("It stays on your Mac. Hidden chats can be restored here.")},confirmButton={TextButton(onClick={model.hide(item.key);removing=null}) {Text("Hide")}},dismissButton={TextButton(onClick={removing=null}) {Text("Cancel")}})}
}

@Composable private fun ProviderBadge(name:String) {Box(Modifier.size(44.dp).clip(RoundedCornerShape(15.dp)).background(MaterialTheme.colorScheme.primary.copy(alpha=.12f)),contentAlignment=Alignment.Center) {Text(if(name=="Claude") "Cl" else "Cx",color=MaterialTheme.colorScheme.primary,style=MaterialTheme.typography.titleSmall)}}

@Composable private fun ConnectionDialog(dismiss:()->Unit,pair:(String,String)->Unit,connect:(String,Boolean)->Unit) {
    val context=LocalContext.current
    var link by remember {mutableStateOf("")};var remember by remember {mutableStateOf(true)};var error by remember {mutableStateOf<String?>(null)}
    var scanning by remember {mutableStateOf(false)}
    var codeMode by remember {mutableStateOf(false)};var address by remember {mutableStateOf("")};var code by remember {mutableStateOf("")}
    AlertDialog(onDismissRequest=dismiss,title={Text("Connect your Mac")},text={Column(verticalArrangement=Arrangement.spacedBy(12.dp)) {
        Text("Scan the private QR shown on your computer, or paste its connection link below.")
        Button(onClick={
            scanning=true;error=null
            val options=GmsBarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).enableAutoZoom().build()
            GmsBarcodeScanning.getClient(context,options).startScan()
                .addOnSuccessListener { barcode ->
                    scanning=false
                    try {
                        val value=barcode.rawValue.orEmpty()
                        if(value.startsWith("zcoder-pair:")) {val scanned=BridgeCodec.pairingScan(value);address=scanned.address;code=scanned.code;codeMode=true}
                        else {link=BridgeCodec.scannedConnection(value);codeMode=false}
                    }
                    catch (_:Exception) { error="This is not a valid Z Coder connection QR." }
                }
                .addOnCanceledListener { scanning=false }
                .addOnFailureListener { scanning=false;error="Scanner unavailable. Google Play services may need to download its scanner module. You can still paste the connection link." }
        },enabled=!scanning,modifier=Modifier.fillMaxWidth()) {Text(if(scanning) "Opening scanner…" else "Scan QR code")}
        TextButton(onClick={codeMode=!codeMode}) {Text(if(codeMode) "Use private connection link" else "Use connection code")}
        if(codeMode) {
            OutlinedTextField(address,{address=it;error=null},label={Text("Computer address")},placeholder={Text("http://192.168.1.10:47931")},singleLine=true)
            OutlinedTextField(code,{code=it.uppercase().filter {c->c.isLetterOrDigit()}.take(6);error=null},label={Text("6-character connection code")},singleLine=true)
            Text("Enter the address shown below your computer's QR. The code expires in five minutes.",style=MaterialTheme.typography.bodySmall)
        } else OutlinedTextField(link,{link=it;error=null},label={Text("Connection link")},visualTransformation=PasswordVisualTransformation(),singleLine=true)
        Row(verticalAlignment=Alignment.CenterVertically) {Checkbox(remember,{remember=it});Text("Remember securely on this device")}
        error?.let {Text(it,color=MaterialTheme.colorScheme.error)}
    }},confirmButton={TextButton(onClick={try {if(codeMode) {BridgeCodec.pairingAddress(address);pair(address,code)} else {BridgeCodec.connection(link);connect(link,remember)}} catch(failure:Exception) {error=failure.message}},enabled=if(codeMode) address.isNotBlank() && code.length==6 else link.isNotBlank()) {Text("Connect")}},dismissButton={TextButton(onClick=dismiss) {Text("Cancel")}})
}

@OptIn(kotlinx.coroutines.FlowPreview::class)
@Composable private fun Conversation(state:BridgeUiState,chat:BridgeSession,model:BridgeViewModel) {
    val clipboard=LocalClipboardManager.current
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) {uri->uri?.let(model::attach)}
    val files=model.filesFor(chat.key)
    val listState=rememberLazyListState();var followLatest by remember(chat.key) {mutableStateOf(true)}
    val currentMessages by rememberUpdatedState(state.messages)
    val working=state.online && state.historyError==null && !state.viewingEarlier && !state.hasNewer && state.history?.activity=="working" && state.history?.questions?.none {it.state=="pending"}!=false
    val dragged by listState.interactionSource.collectIsDraggedAsState()
    val viewport by remember {derivedStateOf {listState.layoutInfo.viewportSize}}
    LaunchedEffect(dragged) {if(dragged) followLatest=false}
    LaunchedEffect(listState,chat.key) {
        snapshotFlow {!listState.isScrollInProgress && !listState.canScrollForward && listState.layoutInfo.totalItemsCount>0}
            .distinctUntilChanged().collect {atBottom->if(atBottom) followLatest=true}
    }
    LaunchedEffect(listState,chat.key) {
        snapshotFlow { listState.layoutInfo.visibleItemsInfo.mapNotNull { visible -> currentMessages.find { it.id==visible.key }?.sequence }.maxOrNull() }
            .distinctUntilChanged().debounce(250).collect { sequence -> if(sequence!=null) model.markRead(sequence) }
    }
    LaunchedEffect(chat.key,state.messages.lastOrNull(),state.history?.questions,working,state.historyError,viewport,followLatest,state.loadingHistory) {
        if(followLatest && !state.loadingHistory && !state.viewingEarlier && !state.hasNewer) {
            val count=2+state.messages.size+(state.history?.questions?.size ?: 0)+(if(working) 1 else 0)+(if(state.history?.partial==true) 1 else 0)+(if(state.historyError!=null) 1 else 0)
            snapshotFlow {listState.layoutInfo.totalItemsCount}.first {it==count}
            withFrameNanos { }
            // A bottom anchor also exposes the END of an unusually tall message.
            listState.scrollToItem(count-1)
        }
    }
    Column(Modifier.fillMaxSize().imePadding()) {
        LazyColumn(Modifier.weight(1f),state=listState,contentPadding=PaddingValues(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
            item {if(state.nextBefore!=null) TextButton(onClick={followLatest=false;model.older()}) {Text("Load earlier messages")};if(state.loadingHistory) CircularProgressIndicator(Modifier.size(24.dp))}
            if(state.history?.partial==true) item {Text("Some transcript data is incomplete or still syncing.",style=MaterialTheme.typography.labelSmall,color=MaterialTheme.colorScheme.onSurfaceVariant)}
            items(state.messages,key={it.id}) {message -> val outgoing=message.role=="user"
                Row(Modifier.fillMaxWidth(),horizontalArrangement=if(outgoing) Arrangement.End else Arrangement.Start) {
                    Column(Modifier.widthIn(max=620.dp).fillMaxWidth(if(outgoing) .9f else .97f).clip(RoundedCornerShape(22.dp)).background(if(outgoing) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainer).padding(16.dp),verticalArrangement=Arrangement.spacedBy(6.dp)) {
                        Text(if(outgoing) "You" else chat.providerName,style=MaterialTheme.typography.labelSmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                        var expanded by remember(message.id) {mutableStateOf(false)}
                        val visible=if(expanded || message.text.length<=8000) message.text else message.text.take(8000)+"…"
                        SelectionContainer {Text(visible,color=if(outgoing) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurface,fontFamily=if(visible.contains("```")) FontFamily.Monospace else FontFamily.Default)}
                        if(message.text.length>8000) Row {TextButton(onClick={expanded=!expanded}) {Text(if(expanded) "Show less" else "Expand message")};TextButton(onClick={clipboard.setText(AnnotatedString(message.text))}) {Text("Copy full text")}}
                    }
                }
            }
            state.history?.questions?.forEach {request -> item(key="question:${request.id}") {QuestionPanel(request,state.sending) {model.answer(request.id,it)}}}
            if(working) item(key="typing") {TypingBubble(chat.providerName)}
            state.historyError?.let {item {Text(it,color=MaterialTheme.colorScheme.error)}}
            item(key="conversationBottom") {Spacer(Modifier.height(1.dp))}
        }
        files.forEach {file->Row(Modifier.padding(horizontal=16.dp),verticalAlignment=Alignment.CenterVertically) {
            Text("${file.name} · ${if(file.status=="uploading") "${(file.progress*100).toInt()}%" else file.status}",Modifier.weight(1f),maxLines=1,overflow=TextOverflow.Ellipsis)
            if(file.status=="failed") TextButton(onClick={model.retryFile(file.id)}) {Text("Retry")}
            TextButton(onClick={model.removeFile(file.id)},enabled=file.status!="uploading") {Text("Remove")}
        }}
        state.delivery?.let {Text(it,Modifier.padding(horizontal=20.dp,vertical=6.dp),style=MaterialTheme.typography.bodySmall)}
        val uncertain="${chat.computerId}:${chat.key}" in state.uncertainKeys
        if(uncertain) Column(Modifier.padding(horizontal=20.dp)) {
            Text("Delivery is uncertain. Check the Mac conversation before sending again.",style=MaterialTheme.typography.bodySmall)
            TextButton(onClick=model::acknowledgeUncertain) {Text("I checked the chat")}
        }
        if(!followLatest || state.viewingEarlier || state.hasNewer) TextButton(onClick={followLatest=true;model.latest()}) {Text("Go to latest messages")}
        val blocked=state.history?.questions?.any {it.state=="pending"}==true
        if(!chat.capabilities.sendMessage || blocked) Text(if(blocked) "Answer the pending question before sending another message." else chat.statusDetail,Modifier.padding(16.dp),style=MaterialTheme.typography.bodySmall)
        else Row(Modifier.padding(12.dp).clip(RoundedCornerShape(28.dp)).background(MaterialTheme.colorScheme.surface.copy(alpha=.95f)).border(1.dp,MaterialTheme.colorScheme.outline.copy(alpha=.25f),RoundedCornerShape(28.dp)).padding(8.dp),verticalAlignment=Alignment.Bottom,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
            val draft=model.draftFor(chat.key)
            TextButton(onClick={picker.launch(arrayOf("*/*"))},enabled=!state.sending) {Text("Attach")}
            OutlinedTextField(draft,model::draft,placeholder={Text("Message ${chat.providerName}")},modifier=Modifier.weight(1f),maxLines=5,shape=RoundedCornerShape(22.dp))
            Button(onClick=model::send,enabled=(draft.isNotBlank() || files.isNotEmpty()) && files.all {it.status=="ready"} && draft.length<=8000 && !state.sending && !uncertain && state.historyError==null,shape=CircleShape,contentPadding=PaddingValues(14.dp)) {Text(if(state.sending) "…" else "Send")}
        }
    }
}

@Composable private fun TypingBubble(provider:String) {
    val foreground=LocalLifecycleOwner.current.lifecycle.currentStateAsState().value.isAtLeast(Lifecycle.State.STARTED)
    val animate=remember(foreground) {foreground && ValueAnimator.areAnimatorsEnabled()}
    val phase=if(animate) rememberInfiniteTransition(label="Typing dots").animateFloat(
        initialValue=0f,targetValue=1f,animationSpec=infiniteRepeatable(tween(1200,easing=LinearEasing)),label="Dot wave") else remember {mutableFloatStateOf(0f)}
    Column(verticalArrangement=Arrangement.spacedBy(5.dp),modifier=Modifier.clearAndSetSemantics {contentDescription="$provider is working"}) {
        Text(provider,style=MaterialTheme.typography.labelSmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
        Row(Modifier.clip(RoundedCornerShape(20.dp,20.dp,20.dp,6.dp)).background(MaterialTheme.colorScheme.surfaceContainer).padding(horizontal=18.dp,vertical=12.dp),horizontalArrangement=Arrangement.spacedBy(6.dp),verticalAlignment=Alignment.CenterVertically) {
            repeat(3) {index->
                Box(Modifier.height(18.dp).width(8.dp),contentAlignment=Alignment.Center) {
                    Box(Modifier.size(8.dp).graphicsLayer {
                        val lift=if(animate) sin((phase.value-index*0.15f)*2*PI).toFloat().coerceAtLeast(0f) else 0f
                        translationY=-4.dp.toPx()*lift;alpha=0.55f+0.45f*lift
                    }.background(MaterialTheme.colorScheme.onSurfaceVariant,CircleShape))
                }
            }
        }
    }
}

@Composable private fun QuestionPanel(request:BridgeRequest,busy:Boolean,submit:(Map<String,List<String>>)->Unit) {
    val c=MaterialTheme.colorScheme
    var selections by remember(request.id) {mutableStateOf(emptyMap<String,List<String>>())}
    GlassPanel(Modifier.fillMaxWidth()) {
        Text(if(request.kind=="approval") "Permission needed · review carefully" else if(request.state=="resolution_unknown") "Desktop question · status unknown" else "Needs your answer",style=MaterialTheme.typography.titleMedium,color=c.onSurface)
        request.questions.forEach {question -> Text(question.text,color=c.onSurface);question.options.forEach {option -> val selected=selections[question.text].orEmpty().contains(option)
            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).clickable(enabled=request.canResolve && !busy) {val old=selections[question.text].orEmpty();selections=selections+(question.text to if(question.multiSelect) (if(selected) old-option else old+option) else listOf(option))}.padding(8.dp),verticalAlignment=Alignment.CenterVertically) {
                if(question.multiSelect) Checkbox(selected,null,enabled=request.canResolve && !busy) else RadioButton(selected,null,enabled=request.canResolve && !busy)
                Column(Modifier.padding(start=8.dp)) {
                    Text(option,color=if(request.canResolve) c.onSurface else c.onSurfaceVariant)
                    question.descriptions[option]?.takeIf {it.isNotBlank()}?.let {Text(it,style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant)}
                }
            }
        } }
        if(request.canResolve) Button(onClick={submit(selections)},enabled=!busy && request.questions.all {selections[it.text].orEmpty().isNotEmpty()}) {Text("Submit answer")}
        else Text("Answer this native form in the desktop app.",style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant)
    }
}

private fun metric(value:Double?):String = value?.let {java.text.NumberFormat.getIntegerInstance().format(it)} ?: "Unavailable"
private fun localTime(value:String?):String = value?.let {runCatching {java.time.OffsetDateTime.parse(it).atZoneSameInstant(java.time.ZoneId.systemDefault()).format(java.time.format.DateTimeFormatter.ofLocalizedDateTime(java.time.format.FormatStyle.SHORT))}.getOrDefault(it)} ?: "Unavailable"

@Composable private fun ChatDiagnostics(state:BridgeUiState,chat:BridgeSession,model:BridgeViewModel) {
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(chat.key,lifecycle) {lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {while(true) {model.loadDetails();kotlinx.coroutines.delay(5000)}}}
    val data=state.details
    LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
        item {GlassPanel(Modifier.fillMaxWidth()) {Text(chat.title,style=MaterialTheme.typography.titleLarge);Text("${chat.providerName} · ${chat.project}");Text("Model: ${data?.model ?: chat.model ?: "Unavailable"}");Text(chat.statusDetail,style=MaterialTheme.typography.bodySmall)}}
        item {GlassPanel(Modifier.fillMaxWidth()) {
            Text("Context window",style=MaterialTheme.typography.titleMedium)
            Text("Used: ${metric(data?.context?.usedTokens)} tokens")
            Text("${if(data?.context?.windowSource=="model_specification") "Model maximum" else "Capacity"}: ${metric(data?.context?.windowTokens)} tokens")
            Text(data?.context?.measurement ?: "Unavailable",style=MaterialTheme.typography.labelMedium)
        }}
        item {GlassPanel(Modifier.fillMaxWidth()) {
            Text("Token usage",style=MaterialTheme.typography.titleMedium)
            Text("Input: ${metric(data?.tokens?.input)}\nOutput: ${metric(data?.tokens?.output)}\nCache read: ${metric(data?.tokens?.cacheRead)}\nCache write: ${metric(data?.tokens?.cacheWrite)}\nReasoning: ${metric(data?.tokens?.reasoning)}\nProvider total: ${metric(data?.tokens?.total)}")
            Text(data?.coverage ?: "Loading provider diagnostics…",style=MaterialTheme.typography.bodySmall)
        }}
        item {GlassPanel(Modifier.fillMaxWidth()) {Text(data?.cost?.label ?: "Estimated cost",style=MaterialTheme.typography.titleMedium);Text(data?.cost?.amount?.let {"${data.cost.currency} %.4f".format(it)} ?: data?.cost?.minimum?.let {"USD %.4f – %.4f".format(it,data.cost.maximum)} ?: "Unavailable");Text(data?.cost?.coverage?.ifBlank {"Separate from subscription billing."} ?: "Separate from subscription billing.",style=MaterialTheme.typography.bodySmall);data?.cost?.pricingVerifiedAt?.let {Text("Pricing checked: $it",style=MaterialTheme.typography.labelSmall)};Text("Measured: ${localTime(data?.observedAt)}",style=MaterialTheme.typography.bodySmall)}}
    }
}
@Composable private fun AccountUsage(state:BridgeUiState,model:BridgeViewModel) {
    var confirm by remember {mutableStateOf(false)}
    var resetBinding by remember {mutableStateOf<String?>(null)}
    if(confirm) AlertDialog(onDismissRequest={confirm=false},title={Text("Use a banked Codex reset?")},text={Text("This consumes one saved reset if the provider finds eligible usage. Review your remaining allowance first. It does not buy a reset.")},confirmButton={TextButton(onClick={confirm=false;resetBinding?.let(model::redeemReset)}) {Text("Use saved reset")}},dismissButton={TextButton(onClick={confirm=false}) {Text("Cancel")}})
    val context=LocalContext.current
    LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
        item {Text("Account usage",style=MaterialTheme.typography.headlineMedium);Text("Usage for the selected computer");state.delivery?.let {Text(it)}}
        val accounts=state.usage?.accounts.orEmpty()
        if(accounts.isEmpty()) item {GlassPanel {Text("Usage unavailable",style=MaterialTheme.typography.titleLarge);Text("Connect a computer with a supported account-usage source.")}}
        itemsIndexed(accounts,key={index,account->account.provider+account.label+index}) {_,account -> GlassPanel(Modifier.fillMaxWidth()) {
            Text(account.label,style=MaterialTheme.typography.titleLarge)
            account.plan?.let {Text(it,style=MaterialTheme.typography.labelLarge)}
            if(account.stale || !state.online) Text("Stale · showing last-known usage",color=MaterialTheme.colorScheme.error)
            account.windows.forEach {window ->
                Text(window.label,style=MaterialTheme.typography.titleSmall)
                Text(window.usedPercent?.let {"${metric(it)}% used · ${metric(window.remainingPercent)}% remaining"} ?: "Unavailable")
                window.usedPercent?.let {LinearProgressIndicator(progress={(it/100).toFloat().coerceIn(0f,1f)},modifier=Modifier.fillMaxWidth())}
                Text("Resets: ${localTime(window.resetsAt)}",style=MaterialTheme.typography.bodySmall)
            }
            account.resets?.let {resets->
                Text(resets.availableCount?.let {"$it banked resets available"} ?: "Banked reset availability unknown")
                resets.credits.filter {it.status=="available"}.forEach {credit->Text("${credit.title} · expires ${localTime(credit.expiresAt)}",style=MaterialTheme.typography.bodySmall)}
                if((resets.availableCount ?: 0)>0 && !account.stale && state.online && account.accountBinding!=null) Button(onClick={resetBinding=account.accountBinding;confirm=true}) {Text("Review saved reset")}
            }
            TextButton(onClick={context.startActivity(Intent(Intent.ACTION_VIEW,android.net.Uri.parse(if(account.provider=="claude") "https://claude.ai/settings/usage" else "https://chatgpt.com/codex/settings/usage")))}) {Text("Open official Usage & offers")}
            Text("${account.source} · ${localTime(account.sourceUpdatedAt)}",style=MaterialTheme.typography.labelSmall)
        }}
    }
}
