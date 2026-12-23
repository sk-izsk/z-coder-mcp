package com.izsk.zcoder

import android.animation.ValueAnimator
import androidx.compose.animation.core.*
import androidx.compose.foundation.interaction.collectIsDraggedAsState
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.lifecycle.compose.currentStateAsState
import kotlinx.coroutines.flow.first
import kotlin.math.sin
import kotlin.math.PI
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.repeatOnLifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.izsk.zcoder.shared.*
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.launch

@OptIn(kotlinx.coroutines.FlowPreview::class)
@Composable internal fun Conversation(state:BridgeUiState,chat:BridgeSession,model:BridgeViewModel) {
    val clipboard=LocalClipboardManager.current
    val scope=rememberCoroutineScope()
    val documents=rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments(),model::attach)
    val gallery=rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(10),model::attach)
    // Saved, because Android may close this screen while the camera is open.
    var shot by rememberSaveable {mutableStateOf<String?>(null)}
    val captured={saved:Boolean->if(saved) shot?.let {model.attach(listOf(android.net.Uri.parse(it)))};shot=null}
    val photo=rememberLauncherForActivityResult(ActivityResultContracts.TakePicture(),captured)
    val video=rememberLauncherForActivityResult(ActivityResultContracts.CaptureVideo(),captured)
    fun capture(kind:String,extension:String,camera:androidx.activity.result.ActivityResultLauncher<android.net.Uri>) {scope.launch {
        val uri=model.cameraFile("$kind ${java.text.SimpleDateFormat("yyyy-MM-dd HH.mm.ss",java.util.Locale.US).format(java.util.Date())}.$extension")
        shot=uri.toString()
        try {camera.launch(uri)} catch(_:android.content.ActivityNotFoundException) {model.notice("This device has no camera app.")}
    }}
    val files=model.filesFor(chat.key)
    val listState=rememberLazyListState();var followLatest by remember(chat.key) {mutableStateOf(state.focus==null)}
    var stopping by remember(chat.key) {mutableStateOf(false)}
    if(stopping) AlertDialog({stopping=false},title={Text("Stop this chat?")},text={Text("Changes it already made stay. You can send another message to carry on.")},
        confirmButton={TextButton({stopping=false;model.stop(chat.key)}) {Text("Stop",color=MaterialTheme.colorScheme.error)}},dismissButton={TextButton({stopping=false}) {Text("Keep going")}})
    val currentMessages by rememberUpdatedState(state.messages)
    // Activity sits under the message it followed.
    val timeline=remember(state.messages,state.steps,state.nextBefore) {
        val groups=state.steps.groupBy {it.after};val first=state.messages.firstOrNull()?.sequence ?: Long.MAX_VALUE
        (if(state.nextBefore==null) groups.filterKeys {it<first} else emptyMap()).map {(after,steps)->after to (steps as Any)}+state.messages.flatMap {listOfNotNull(it.sequence to it,groups[it.sequence]?.let {steps->it.sequence to steps})}
    }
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
    LaunchedEffect(chat.key,timeline.lastOrNull(),timeline.size,state.history?.questions,working,state.historyError,viewport,followLatest,state.loadingHistory) {
        if(followLatest && !state.loadingHistory && !state.viewingEarlier && !state.hasNewer) {
            val count=2+timeline.size+(state.history?.questions?.size ?: 0)+(if(working) 1 else 0)+(if(state.history?.partial==true) 1 else 0)+(if(state.historyError!=null) 1 else 0)
            snapshotFlow {listState.layoutInfo.totalItemsCount}.first {it==count}
            withFrameNanos { }
            // A bottom anchor also exposes the END of an unusually tall message.
            listState.scrollToItem(count-1)
        }
    }
    LaunchedEffect(state.focus,state.messages.isEmpty()) {
        val at=timeline.indexOfFirst {it.first==state.focus && it.second is BridgeMessage}
        if(at>=0) {followLatest=false;listState.scrollToItem(at+1+(if(state.history?.partial==true) 1 else 0))}
    }
    Column(Modifier.fillMaxSize().imePadding()) {
        LazyColumn(Modifier.weight(1f),state=listState,contentPadding=PaddingValues(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
            item {if(state.nextBefore!=null) TextButton(onClick={followLatest=false;model.older()}) {Text("Load earlier messages")};if(state.loadingHistory) CircularProgressIndicator(Modifier.size(24.dp))}
            if(state.history?.partial==true) item {Text("Some transcript data is incomplete or still syncing.",style=MaterialTheme.typography.labelSmall,color=MaterialTheme.colorScheme.onSurfaceVariant)}
            items(timeline,key={(after,row)->if(row is BridgeMessage) row.id else "steps:$after"}) {(_,row)->
                @Suppress("UNCHECKED_CAST")
                val message=row as? BridgeMessage ?: return@items Activity(row as List<BridgeStep>,working && row===timeline.last().second)
                val outgoing=message.role=="user"
                Row(Modifier.fillMaxWidth(),horizontalArrangement=if(outgoing) Arrangement.End else Arrangement.Start) {
                    Column(Modifier.widthIn(max=620.dp).fillMaxWidth(if(outgoing) .9f else .97f).clip(RoundedCornerShape(22.dp)).background(if(outgoing) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainer).then(if(message.sequence==state.focus) Modifier.border(2.dp,MaterialTheme.colorScheme.primary,RoundedCornerShape(22.dp)) else Modifier).padding(16.dp),verticalArrangement=Arrangement.spacedBy(6.dp)) {
                        Text(if(outgoing) "You" else chat.providerName,style=MaterialTheme.typography.labelSmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                        var expanded by remember(message.id) {mutableStateOf(false)}
                        val visible=if(expanded || message.text.length<=8000) message.text else message.text.take(8000)+"…"
                        CompositionLocalProvider(LocalContentColor provides if(outgoing) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurface) {MessageBody(visible,outgoing,model::image)}
                        if(message.text.length>8000) Row {TextButton(onClick={expanded=!expanded}) {Text(if(expanded) "Show less" else "Expand message")};TextButton(onClick={clipboard.setText(AnnotatedString(message.text))}) {Text("Copy full text")}}
                    }
                }
            }
            state.history?.questions?.forEach {request -> item(key="question:${request.id}") {RequestCard(request,request.id in state.answering) {answers,text->model.respond(state.selectedComputer.orEmpty(),chat.key,request.id,answers,text)}}}
            if(working) item(key="typing") {Row(verticalAlignment=Alignment.Bottom,horizontalArrangement=Arrangement.spacedBy(12.dp)) {
                TypingBubble(chat.providerName)
                if(chat.capabilities.stop) TextButton({stopping=true}) {Glyph(R.drawable.ic_stop);Text("Stop",Modifier.padding(start=4.dp))}
                else Quiet(if(chat.provider=="claude") "Send a message to redirect it. Stop it in the desktop app." else "Stop it in the Codex app on your Mac.",Modifier.weight(1f))
            }}
            state.historyError?.let {item {Text(it,color=MaterialTheme.colorScheme.error)}}
            item(key="conversationBottom") {Spacer(Modifier.height(1.dp))}
        }
        files.forEach {file->Row(Modifier.padding(horizontal=16.dp),verticalAlignment=Alignment.CenterVertically) {
            Text("${file.name}, ${if(file.status=="uploading") "${(file.progress*100).toInt()}%" else file.status}",Modifier.weight(1f),maxLines=1,overflow=TextOverflow.Ellipsis)
            if(file.status=="failed") TextButton(onClick={model.retryFile(file.id)}) {Text("Retry")}
            TextButton(onClick={model.removeFile(file.id)},enabled=file.status!="uploading") {Text("Remove")}
        }}
        state.delivery?.let {Text(it,Modifier.padding(horizontal=20.dp,vertical=6.dp),style=MaterialTheme.typography.bodySmall)}
        val uncertain="${chat.computerId}:${chat.key}" in state.uncertainKeys
        if(uncertain) Column(Modifier.padding(horizontal=20.dp)) {
            Text("Delivery is uncertain. Check the Mac conversation before sending again.",style=MaterialTheme.typography.bodySmall)
            TextButton(onClick=model::acknowledgeUncertain) {Text("I checked the chat")}
        }
        if(!followLatest || state.viewingEarlier || state.hasNewer) FilledTonalButton(onClick={followLatest=true;model.latest()},modifier=Modifier.align(Alignment.CenterHorizontally)) {Glyph(R.drawable.ic_down);Text("Latest",Modifier.padding(start=4.dp))}
        val blocked=state.history?.questions?.any {it.state=="pending"}==true
        if(!chat.capabilities.sendMessage || blocked) Text(if(blocked) "Answer the pending question before sending another message." else chat.statusDetail,Modifier.padding(16.dp),style=MaterialTheme.typography.bodySmall)
        else Column {
        ModelPicker(state,chat,model)
        Row(Modifier.padding(start=12.dp,end=12.dp,bottom=12.dp).clip(RoundedCornerShape(28.dp)).background(MaterialTheme.colorScheme.surface.copy(alpha=.95f)).border(1.dp,MaterialTheme.colorScheme.outline.copy(alpha=.25f),RoundedCornerShape(28.dp)).padding(8.dp),verticalAlignment=Alignment.Bottom,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
            val draft=model.draftFor(chat.key)
            var adding by remember {mutableStateOf(false)}
            Box {
                GlyphButton(R.drawable.ic_add,"Attach something or use a saved prompt",enabled=!state.sending) {adding=true}
                DropdownMenu(adding,{adding=false}) {
                    DropdownMenuItem({Text("Take a photo")},{adding=false;capture("Photo","jpg",photo)},leadingIcon={Glyph(R.drawable.ic_camera)})
                    DropdownMenuItem({Text("Record a video")},{adding=false;capture("Video","mp4",video)},leadingIcon={Glyph(R.drawable.ic_video)})
                    DropdownMenuItem({Text("Choose photos or videos")},{adding=false;gallery.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageAndVideo))},leadingIcon={Glyph(R.drawable.ic_photo)})
                    DropdownMenuItem({Text("Browse files")},{adding=false;documents.launch(arrayOf("*/*"))},leadingIcon={Glyph(R.drawable.ic_attach)})
                    if(draft.isNotBlank() && draft !in state.prompts) DropdownMenuItem({Text("Save this message as a prompt")},{adding=false;model.setPrompts(listOf(draft.trim())+state.prompts)},leadingIcon={Glyph(R.drawable.ic_check)})
                    state.prompts.forEach {prompt->DropdownMenuItem({Text(prompt,maxLines=2,overflow=TextOverflow.Ellipsis)},{adding=false;model.draft(listOf(draft,prompt).filter {it.isNotBlank()}.joinToString("\n"))},
                        trailingIcon={GlyphButton(R.drawable.ic_close,"Delete saved prompt") {model.setPrompts(state.prompts-prompt)}})}
                }
            }
            OutlinedTextField(draft,model::draft,placeholder={Text("Message ${chat.providerName}")},modifier=Modifier.weight(1f),maxLines=5,shape=RoundedCornerShape(22.dp))
            Button(onClick=model::send,enabled=(draft.isNotBlank() || files.isNotEmpty()) && files.all {it.status=="ready"} && draft.length<=8000 && !state.sending && !uncertain && state.historyError==null,shape=CircleShape,contentPadding=PaddingValues(12.dp),modifier=Modifier.size(48.dp)) {Glyph(R.drawable.ic_send,"Send message")}
        }
        }
    }
}

@Composable private fun ModelPicker(state:BridgeUiState,chat:BridgeSession,model:BridgeViewModel) {
    var open by remember(chat.key) {mutableStateOf(false)}
    LaunchedEffect(chat.key) {if(state.launch==null) model.loadLaunch()}
    val options=state.launch ?: com.izsk.zcoder.shared.LaunchOptions()
    val choice=state.choices[chat.key]?.takeIf {chat.capabilities.changeModel} ?: options.current(chat)
    Box(Modifier.padding(horizontal=12.dp)) {
        val label=options.label(chat,choice)
        TextButton({open=true},Modifier.heightIn(min=48.dp).semantics {contentDescription="Model: $label"}) {Text(label,style=MaterialTheme.typography.labelLarge);Glyph(R.drawable.ic_down,modifier=Modifier.padding(start=4.dp).size(16.dp))}
        DropdownMenu(open,{open=false}) {
            @Composable fun option(name:String,on:Boolean,next:com.izsk.zcoder.shared.ModelChoice)=DropdownMenuItem({Text(name)},{model.choose(chat.key,next);open=false},Modifier.semantics {selected=on},trailingIcon={if(on) Glyph(R.drawable.ic_check)})
            if(!chat.capabilities.changeModel) Quiet("This chat belongs to the desktop app. Change its model there.",Modifier.padding(horizontal=16.dp,vertical=8.dp).widthIn(max=260.dp))
            else if(state.launch==null) Quiet(state.startNote ?: "Loading models…",Modifier.padding(16.dp).widthIn(max=260.dp))
            else {
                options.models(chat.provider).forEach {option(it.name,it.id==choice.model,options.switch(chat.provider,choice,it.id))}
                val efforts=options.efforts(chat.provider,choice.model)
                if(efforts.isNotEmpty()) {
                    HorizontalDivider();Text("Effort",Modifier.padding(horizontal=12.dp,vertical=8.dp),style=MaterialTheme.typography.labelMedium,color=MaterialTheme.colorScheme.onSurfaceVariant)
                    efforts.forEach {option(BridgeCodec.effortName(it),it==choice.effort,com.izsk.zcoder.shared.ModelChoice(choice.model,it))}
                }
            }
        }
    }
}

@Composable internal fun TypingBubble(provider:String) {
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

@Composable internal fun ChatDiagnostics(state:BridgeUiState,chat:BridgeSession,model:BridgeViewModel) {
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(chat.key,lifecycle) {lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {while(true) {model.loadDetails();kotlinx.coroutines.delay(5000)}}}
    val data=state.details
    LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
        item {Panel {Text(chat.title,style=MaterialTheme.typography.titleLarge);Quiet("${chat.providerName} in ${chat.project}");Text("Model: ${data?.model ?: chat.model ?: "Unavailable"}");Text(chat.statusDetail,style=MaterialTheme.typography.bodySmall)}}
        item {Panel {
            Text("Context window",style=MaterialTheme.typography.titleMedium)
            Text("Used: ${metric(data?.context?.usedTokens)} tokens")
            Text("${if(data?.context?.windowSource=="model_specification") "Model maximum" else "Capacity"}: ${metric(data?.context?.windowTokens)} tokens")
            Text(data?.context?.measurement ?: "Unavailable",style=MaterialTheme.typography.labelMedium)
        }}
        item {Panel {
            Text("Token usage",style=MaterialTheme.typography.titleMedium)
            Text("Input: ${metric(data?.tokens?.input)}\nOutput: ${metric(data?.tokens?.output)}\nCache read: ${metric(data?.tokens?.cacheRead)}\nCache write: ${metric(data?.tokens?.cacheWrite)}\nReasoning: ${metric(data?.tokens?.reasoning)}\nProvider total: ${metric(data?.tokens?.total)}")
            Text(data?.coverage ?: "Loading provider diagnostics…",style=MaterialTheme.typography.bodySmall)
        }}
        item {Panel {Text(data?.cost?.label ?: "Estimated cost",style=MaterialTheme.typography.titleMedium);Text(data?.cost?.amount?.let {"${data.cost.currency} %.4f".format(it)} ?: data?.cost?.minimum?.let {"USD %.4f – %.4f".format(it,data.cost.maximum)} ?: "Unavailable");Text(data?.cost?.coverage?.ifBlank {"Separate from subscription billing."} ?: "Separate from subscription billing.",style=MaterialTheme.typography.bodySmall);data?.cost?.pricingVerifiedAt?.let {Text("Pricing checked: $it",style=MaterialTheme.typography.labelSmall)};Text("Measured: ${localTime(data?.observedAt)}",style=MaterialTheme.typography.bodySmall)}}
    }
}

