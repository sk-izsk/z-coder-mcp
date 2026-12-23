package com.izsk.zcoder

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.izsk.zcoder.shared.BridgeCodec

@OptIn(ExperimentalMaterial3Api::class)
@Composable internal fun NewChat(state:BridgeUiState,model:BridgeViewModel,dismiss:()->Unit) {
    var provider by rememberSaveable {mutableStateOf("claude")}
    var project by rememberSaveable {mutableStateOf("")}
    var text by rememberSaveable {mutableStateOf("")}
    var picked by rememberSaveable {mutableStateOf("")}
    var effort by rememberSaveable {mutableStateOf("")}
    val options=state.launch
    LaunchedEffect(Unit) {model.loadLaunch()}
    LaunchedEffect(options) {options?.let {if(it.projects.none {p->p.path==project}) project=it.projects.firstOrNull()?.path.orEmpty();if(it.claude.isEmpty() && it.codex.isNotEmpty()) provider="codex"}}
    ModalBottomSheet(dismiss,sheetState=rememberModalBottomSheetState(skipPartiallyExpanded=true)) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal=24.dp).padding(bottom=24.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
            Text("New chat",style=MaterialTheme.typography.headlineSmall)
            when {
                options==null->if(state.startNote==null) LinearProgressIndicator(Modifier.fillMaxWidth())
                options.projects.isEmpty()->Quiet("First choose which projects phones may start chats in. On the Mac, in the Z Coder folder, run: make approve project=<project folder>")
                else->{
                    SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {listOf("claude" to "Claude","codex" to "Codex").forEachIndexed {index,(id,label)->
                        SegmentedButton(provider==id,{provider=id;picked="";effort=""},SegmentedButtonDefaults.itemShape(index,2),enabled=options.models(id).isNotEmpty()) {Text(label)}
                    }}
                    Pick("Project",project,options.projects.map {it.path to it.name}) {project=it}
                    OutlinedTextField(text,{text=it.take(8000)},Modifier.fillMaxWidth(),label={Text("What should it do?")},minLines=3,maxLines=8)
                    val models=options.models(provider);val efforts=models.find {it.id==picked}?.efforts ?: if(provider=="claude") models.firstOrNull()?.efforts.orEmpty() else emptyList()
                    Pick("Model",picked,listOf("" to "Default")+models.map {it.id to it.name}) {picked=it;effort=""}
                    if(efforts.isNotEmpty()) Pick("Effort",effort,listOf("" to "Default")+efforts.map {it to BridgeCodec.effortName(it)}) {effort=it}
                    Quiet("It works inside this project and asks you before anything else.")
                }
            }
            state.startNote?.let {Text(it,color=MaterialTheme.colorScheme.error)}
            if(options?.projects?.isNotEmpty()==true) Button({model.start(provider,project,text,picked,effort,dismiss)},Modifier.fillMaxWidth().heightIn(min=48.dp),enabled=text.isNotBlank() && project.isNotEmpty() && !state.starting) {Text(if(state.starting) "Starting…" else "Start")}
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable private fun Pick(label:String,value:String,choices:List<Pair<String,String>>,choose:(String)->Unit) {
    var open by remember {mutableStateOf(false)}
    ExposedDropdownMenuBox(open,{open=it}) {
        OutlinedTextField(choices.find {it.first==value}?.second.orEmpty(),{},Modifier.fillMaxWidth().menuAnchor(ExposedDropdownMenuAnchorType.PrimaryNotEditable),readOnly=true,singleLine=true,label={Text(label)},trailingIcon={ExposedDropdownMenuDefaults.TrailingIcon(open)})
        ExposedDropdownMenu(open,{open=false}) {choices.forEach {(id,name)->DropdownMenuItem({Text(name)},{choose(id);open=false})}}
    }
}
