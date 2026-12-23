package com.izsk.zcoder

import android.Manifest
import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.core.content.IntentCompat
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel

class MainActivity : ComponentActivity() {
    private val permission=registerForActivityResult(ActivityResultContracts.RequestPermission()) {}
    private var incomingChat by mutableStateOf<Pair<String,String?>?>(null)
    private var incomingLink by mutableStateOf<String?>(null)
    private var incomingShare by mutableStateOf<SharedDraft?>(null)
    private fun accept(intent: Intent) {
        if(intent.action==Intent.ACTION_SEND || intent.action==Intent.ACTION_SEND_MULTIPLE) {
            val files=if(intent.action==Intent.ACTION_SEND) listOfNotNull(IntentCompat.getParcelableExtra(intent,Intent.EXTRA_STREAM,android.net.Uri::class.java)) else IntentCompat.getParcelableArrayListExtra(intent,Intent.EXTRA_STREAM,android.net.Uri::class.java).orEmpty()
            // Only files another app shares. A file: address could point into this app's own storage.
            incomingShare=SharedDraft(intent.getStringExtra(Intent.EXTRA_TEXT).orEmpty().take(8000),files.filter {it.scheme=="content"}.take(10))
        }
        intent.getStringExtra("computer")?.let {incomingChat=it to intent.getStringExtra("session")}
        val uri = intent.data
        if (uri?.scheme == "zcoder" && uri.host == "connect") incomingLink = uri.getQueryParameter("link")
    }
    override fun onNewIntent(intent: Intent) { super.onNewIntent(intent); setIntent(intent); accept(intent) }
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        accept(intent)
        if(Build.VERSION.SDK_INT>=33) permission.launch(Manifest.permission.POST_NOTIFICATIONS)
        setContent {ZCoderTheme {Surface(Modifier.fillMaxSize(),color=MaterialTheme.colorScheme.background) {
            App(incomingLink,{incomingLink=null},incomingChat,{incomingChat=it},incomingShare,{incomingShare=null})
        }}}
    }
}

internal enum class Tab(val label:String,val icon:Int) {Inbox("Inbox",R.drawable.ic_inbox),Chats("Chats",R.drawable.ic_chats),Usage("Usage",R.drawable.ic_usage),Computers("Computers",R.drawable.ic_computers)}

@OptIn(ExperimentalMaterial3Api::class)
@Composable private fun App(incomingLink:String?,consumeLink:()->Unit,incomingChat:Pair<String,String?>?,setChat:(Pair<String,String?>?)->Unit,incomingShare:SharedDraft?,consumeShare:()->Unit,model:BridgeViewModel=viewModel()) {
    val state by model.state.collectAsStateWithLifecycle()
    var tab by rememberSaveable {mutableStateOf(Tab.Inbox)}
    var details by rememberSaveable {mutableStateOf(false)}
    var changes by rememberSaveable {mutableStateOf(false)}
    var starting by rememberSaveable {mutableStateOf(false)}
    var setup by rememberSaveable {mutableStateOf(false)}
    var settings by rememberSaveable {mutableStateOf(false)}
    LaunchedEffect(incomingLink) {incomingLink?.let {model.connect(it,true);consumeLink()}}
    LaunchedEffect(incomingShare) {incomingShare?.let {model.select(null);model.share(it);tab=Tab.Chats;consumeShare()}}
    LaunchedEffect(incomingChat) {incomingChat?.let {if(state.selectedComputer!=it.first) model.switchComputer(it.first)}}
    LaunchedEffect(state.online,state.selectedComputer,incomingChat) {incomingChat?.let {
        if(state.online && state.selectedComputer==it.first) {
            if(it.second=="@usage") {model.select(null);tab=Tab.Usage} else if(it.second=="@inbox") {model.select(null);tab=Tab.Inbox} else {tab=Tab.Chats;model.select(it.second)}
            setChat(null)
        }
    }}
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    DisposableEffect(lifecycle) {
        val observer=LifecycleEventObserver {_,_->model.foreground(lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED))}
        lifecycle.addObserver(observer);model.foreground(lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED))
        onDispose {lifecycle.removeObserver(observer);model.foreground(false)}
    }
    val chat=state.activeSession ?: state.snapshot?.sessions?.find {it.key==state.activeKey}
    val open=chat!=null && tab==Tab.Chats
    LaunchedEffect(state.activeKey) {details=false;changes=false}
    val inside=details || changes
    BackHandler(open) {if(inside) {details=false;changes=false} else model.select(null)}
    BackHandler(!open && tab!=Tab.Inbox) {if(settings && tab==Tab.Computers) settings=false else tab=Tab.Inbox}

    BoxWithConstraints {
        val wide=maxWidth>=840.dp
        val waiting=state.inboxes.values.sumOf {it.waiting.size}
        val tabs:@Composable (Tab)->Unit={item->
            BadgedBox({if(item==Tab.Inbox && waiting>0) Badge(Modifier.semantics {contentDescription="$waiting waiting"},containerColor=MaterialTheme.colorScheme.tertiary,contentColor=MaterialTheme.colorScheme.onTertiary) {Text("$waiting")}}) {Glyph(item.icon)}
        }
        Row {
            if(wide) NavigationRail(containerColor=MaterialTheme.colorScheme.background) {
                Spacer(Modifier.weight(1f))
                Tab.entries.forEach {item->NavigationRailItem(tab==item,{tab=item;settings=false},{tabs(item)},label={Text(item.label)})}
                Spacer(Modifier.weight(1f))
            }
            Scaffold(Modifier.weight(1f),
                topBar={TopAppBar(
                    title={
                        if(open) Column {
                            Text(if(details) "Chat details" else if(changes) "Changed files" else chat.title,maxLines=1,overflow=TextOverflow.Ellipsis,style=MaterialTheme.typography.titleMedium)
                            Text("${chat.providerName} in ${chat.project}",maxLines=1,overflow=TextOverflow.Ellipsis,style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                        } else Text(if(tab==Tab.Computers && settings) state.computers.find {it.id==state.selectedComputer}?.name ?: tab.label else tab.label,style=MaterialTheme.typography.headlineSmall)
                    },
                    navigationIcon={if(open && (!wide || inside)) GlyphButton(R.drawable.ic_back,"Back") {if(inside) {details=false;changes=false} else model.select(null)}
                        else if(tab==Tab.Computers && settings) GlyphButton(R.drawable.ic_back,"Back") {settings=false}},
                    actions={
                        if(open && !inside) GlyphButton(R.drawable.ic_changes,"Changed files") {changes=true}
                        if(open && !inside) GlyphButton(R.drawable.ic_info,"Chat details") {details=true;model.loadDetails()}
                        if(tab==Tab.Chats && state.online && (!open || wide)) GlyphButton(R.drawable.ic_add,"New chat") {starting=true}
                        if(tab==Tab.Computers) GlyphButton(R.drawable.ic_add,"Add a computer") {setup=true}
                    },
                    colors=TopAppBarDefaults.topAppBarColors(containerColor=MaterialTheme.colorScheme.background))},
                bottomBar={if(!wide && !open) NavigationBar(containerColor=MaterialTheme.colorScheme.surfaceContainer) {
                    Tab.entries.forEach {item->NavigationBarItem(tab==item,{tab=item;settings=false},{tabs(item)},label={Text(item.label)})}
                }}
            ) {insets->Column(Modifier.padding(insets).consumeWindowInsets(insets).fillMaxSize()) {
                if(state.connecting) LinearProgressIndicator(Modifier.fillMaxWidth())
                when(tab) {
                    Tab.Inbox->if(state.computers.isEmpty() && state.snapshot==null) Welcome(state.error) {setup=true} else InboxList(state,model) {computer,key->tab=Tab.Chats;setChat(computer to key)}
                    Tab.Chats->when {
                        state.computers.isEmpty() && state.snapshot==null->Welcome(state.error) {setup=true}
                        !state.online && !state.connecting->Offline(state,{setup=true},model::retry)
                        wide->Row {
                            Box(Modifier.width(360.dp)) {ChatList(state,model)}
                            VerticalDivider(color=MaterialTheme.colorScheme.outlineVariant)
                            if(chat==null) Quiet("Choose a chat to read it here.",Modifier.padding(32.dp))
                            else if(changes) Changes(state,model) else if(details) ChatDiagnostics(state,chat,model) else Conversation(state,chat,model)
                        }
                        chat==null->ChatList(state,model)
                        changes->Changes(state,model)
                        details->ChatDiagnostics(state,chat,model)
                        else->Conversation(state,chat,model)
                    }
                    Tab.Usage->AccountUsage(state,model)
                    Tab.Computers->if(settings) ComputerSettings(state,model) {settings=false} else Computers(state,model,{setup=true},{settings=true}) {tab=Tab.Chats}
                }
            }}
        }
    }
    if(starting) NewChat(state,model) {starting=false}
    if(setup) ConnectionDialog({setup=false},{address,code,fingerprint->model.pair(address,code,fingerprint);setup=false}) {link,remember->model.connect(link,remember);setup=false}
}
