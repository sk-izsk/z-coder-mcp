package com.izsk.zcoder

import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.toggleable
import androidx.compose.ui.semantics.Role
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.platform.LocalContext
import com.izsk.zcoder.shared.*
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.barcode.common.Barcode

@Composable internal fun ConnectionDialog(dismiss:()->Unit,pair:(String,String,String)->Unit,connect:(String,Boolean)->Unit) {
    val context=LocalContext.current
    var link by remember {mutableStateOf("")};var remember by remember {mutableStateOf(true)};var error by remember {mutableStateOf<String?>(null)}
    var scanning by remember {mutableStateOf(false)}
    var codeMode by remember {mutableStateOf(false)};var address by remember {mutableStateOf("")};var code by remember {mutableStateOf("")};var fingerprint by remember {mutableStateOf("")}
    AlertDialog(onDismissRequest=dismiss,title={Text("Connect your Mac")},text={Column(verticalArrangement=Arrangement.spacedBy(12.dp)) {
        Text("Scan the QR code on the Mac's pairing page, or enter its details below.")
        Button(onClick={
            scanning=true;error=null
            val options=GmsBarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).enableAutoZoom().build()
            GmsBarcodeScanning.getClient(context,options).startScan()
                .addOnSuccessListener { barcode ->
                    scanning=false
                    try {
                        val value=barcode.rawValue.orEmpty()
                        if(value.startsWith("zcoder-pair:")) {val scanned=BridgeCodec.pairingScan(value);address=scanned.address.removePrefix("https://");code=scanned.code;fingerprint=scanned.fingerprint;codeMode=true}
                        else {link=BridgeCodec.scannedConnection(value);codeMode=false}
                    }
                    catch (_:Exception) { error="This is not a valid Z Coder connection QR." }
                }
                .addOnCanceledListener { scanning=false }
                .addOnFailureListener { scanning=false;error="Scanner unavailable. Google Play services may need to download its scanner module. You can still paste the connection link." }
        },enabled=!scanning,modifier=Modifier.fillMaxWidth()) {Text(if(scanning) "Opening scanner…" else "Scan QR code")}
        TextButton(onClick={codeMode=!codeMode}) {Text(if(codeMode) "Use private connection link" else "Use connection code")}
        if(codeMode) {
            OutlinedTextField(address,{address=it;fingerprint="";error=null},label={Text("Computer address")},placeholder={Text("192.168.1.10:47932")},singleLine=true)
            OutlinedTextField(code,{code=it.uppercase().filter {c->c.isLetterOrDigit()}.take(6);error=null},label={Text("6-character connection code")},singleLine=true)
            Text("Enter the address shown below your computer's QR. The code expires in five minutes.",style=MaterialTheme.typography.bodySmall)
        } else OutlinedTextField(link,{link=it;error=null},label={Text("Connection link")},visualTransformation=PasswordVisualTransformation(),singleLine=true)
        Row(verticalAlignment=Alignment.CenterVertically) {Checkbox(remember,{remember=it});Text("Remember securely on this device")}
        error?.let {Text(it,color=MaterialTheme.colorScheme.error)}
    }},confirmButton={TextButton(onClick={try {if(codeMode) {BridgeCodec.pairingAddress(address);pair(address,code,fingerprint)} else {BridgeCodec.connection(link);connect(link,remember)}} catch(failure:Exception) {error=failure.message}},enabled=if(codeMode) address.isNotBlank() && code.length==6 else link.isNotBlank()) {Text("Connect")}},dismissButton={TextButton(onClick=dismiss) {Text("Cancel")}})
}

@Composable internal fun Welcome(error:String?,connect:()->Unit) = Column(Modifier.fillMaxSize().padding(24.dp),verticalArrangement=Arrangement.spacedBy(16.dp,Alignment.CenterVertically)) {
    Text("Connect your Mac",style=MaterialTheme.typography.headlineMedium)
    Quiet("On the Mac, open the Z Coder pairing page and scan its QR code here. Your chats stay on your own computers.")
    error?.let {Text(it,color=MaterialTheme.colorScheme.error)}
    Button(connect) {Text("Connect a Mac")}
}

@Composable internal fun Offline(state:BridgeUiState,pair:()->Unit,retry:()->Unit) = Column(Modifier.fillMaxSize().padding(24.dp),verticalArrangement=Arrangement.spacedBy(16.dp,Alignment.CenterVertically)) {
    val name=state.computers.find {it.id==state.selectedComputer}?.name ?: "Your Mac"
    Text(if(state.keyRejected) "Pair $name again" else "$name is offline",style=MaterialTheme.typography.headlineMedium)
    Quiet(state.error ?: "Reconnecting. Your draft is kept and sending is paused.")
    Button(if(state.keyRejected) pair else retry) {Text(if(state.keyRejected) "Pair again" else "Try again")}
}

@Composable internal fun Computers(state:BridgeUiState,model:BridgeViewModel,connect:()->Unit,openSettings:()->Unit,openChats:()->Unit) {
    LazyColumn(contentPadding=PaddingValues(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
        if(state.computers.isEmpty()) item {Quiet("No computers yet.");Button(connect,Modifier.padding(top=12.dp)) {Text("Connect a Mac")}}
        items(state.computers.sortedBy {it.name.lowercase()},key={it.id}) {computer->Panel {
            Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(12.dp)) {
                Glyph(R.drawable.ic_computers)
                Column(Modifier.weight(1f)) {
                    Text(computer.name,style=MaterialTheme.typography.titleMedium)
                    Text(when(computer.status) {"online"->"Online";"pair_again"->"Needs pairing again";"offline"->"Offline";else->"Checking…"},style=MaterialTheme.typography.bodyMedium,
                        color=when(computer.status) {"online"->Color.Online;"pair_again"->MaterialTheme.colorScheme.tertiary;else->MaterialTheme.colorScheme.onSurfaceVariant})
                }
            }
            Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                if(computer.status=="pair_again") Button(connect) {Text("Pair again")}
                else FilledTonalButton({if(state.selectedComputer!=computer.id) model.switchComputer(computer.id);openChats()},enabled=computer.status=="online") {Text("Open chats")}
                if(computer.status=="offline") TextButton({model.switchComputer(computer.id)}) {Text("Try again")}
                TextButton({if(state.selectedComputer!=computer.id) model.switchComputer(computer.id);openSettings()}) {Text("Settings")}
            }
        }}
    }
}

@Composable internal fun SectionTitle(text:String) = Text(text,Modifier.padding(top=12.dp),style=MaterialTheme.typography.titleMedium)

@Composable internal fun Fact(name:String,value:String) = Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(16.dp)) {
    Text(name,Modifier.weight(1f),color=MaterialTheme.colorScheme.onSurfaceVariant);Text(value,Modifier.weight(1.4f))
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable private fun TimeButton(label:String,value:String,set:(String)->Unit) {
    var open by remember {mutableStateOf(false)};val (hour,minute)=value.split(":").map {it.toInt()}
    OutlinedButton({open=true}) {Text("$label $value")}
    if(open) {
        val picker=rememberTimePickerState(hour,minute)
        AlertDialog({open=false},title={Text(label)},text={TimeInput(picker)},confirmButton={TextButton({set("%02d:%02d".format(java.util.Locale.ROOT,picker.hour,picker.minute));open=false}) {Text("Save")}},dismissButton={TextButton({open=false}) {Text("Cancel")}})
    }
}

@Composable internal fun ComputerSettings(state:BridgeUiState,model:BridgeViewModel,close:()->Unit) {
    val computer=state.computers.find {it.id==state.selectedComputer} ?: return
    val health=state.health;val context=LocalContext.current
    var removing by remember {mutableStateOf<ComputerProfile?>(null)}
    var revoking by remember {mutableStateOf<PairedDevice?>(null)}
    LaunchedEffect(state.online,computer.id) {if(state.online) model.loadComputer()}
    LazyColumn(contentPadding=PaddingValues(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
        item {SectionTitle("Health")}
        item {Panel {
            Fact("Companion",if(state.online) "Running${health?.version?.let {", version $it"}.orEmpty()}" else "Not reachable")
            health?.lastScan?.let {Fact("Last looked for new messages",shortTime(it))}
            if((health?.issues ?: 0)>0) Fact("Unreadable chats","${health!!.issues}")
            val installed=androidx.core.content.pm.PackageInfoCompat.getLongVersionCode(context.packageManager.getPackageInfo(context.packageName,0))
            if((health?.androidBuild ?: 0)>installed) Button(model::update,Modifier.heightIn(min=48.dp),enabled=!state.updating) {Text(if(state.updating) "Downloading…" else "Update Z Coder")}
            health?.providers?.forEach {(name,provider)->Fact(if(name=="claude") "Claude" else "Codex",listOfNotNull(provider.version,provider.detail).joinToString(". "))}
        }}
        health?.hooks?.takeIf {it.projects.isNotEmpty() || it.missing.isNotEmpty()}?.let {hooks->item {Panel {
            Text("Answering from this phone",style=MaterialTheme.typography.titleSmall)
            Quiet(if(hooks.projects.isEmpty()) "Not set up for any Claude project yet." else "Set up for "+hooks.projects.joinToString())
            if(hooks.missing.isNotEmpty()) Quiet("Not set up for "+hooks.missing.joinToString()+". Add a project with “make hooks project=<folder>” on the Mac.")
        }}}
        state.alerts?.let {alerts->
            item {SectionTitle("Alerts on this phone")}
            item {Panel {
                listOf(Triple("questions","Questions",alerts.questions),Triple("approvals","Permission requests",alerts.approvals),Triple("failures","Failed tasks",alerts.failures),
                    Triple("finished","Finished tasks",alerts.finished),Triple("messages","Every new message",alerts.messages),Triple("quota","Usage limits and resets",alerts.quota),Triple("summary","Daily summary at 8 pm",alerts.summary),Triple("quiet","Quiet hours",alerts.quiet)).forEach {(name,label,on)->
                    Row(Modifier.fillMaxWidth().heightIn(min=48.dp).toggleable(on,role=Role.Switch) {model.setAlert(name,it)},verticalAlignment=Alignment.CenterVertically) {Text(label,Modifier.weight(1f));Switch(on,null)}
                }
                if(alerts.quiet) Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {TimeButton("From",alerts.quietFrom) {model.setAlert("quietFrom",it)};TimeButton("Until",alerts.quietTo) {model.setAlert("quietTo",it)}}
                if(state.pushStatus.isNotEmpty()) Quiet(state.pushStatus)
            }}
        }
        item {SectionTitle("Paired devices")}
        items(state.devices,key={it.id}) {device->Panel {
            Row(verticalAlignment=Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {Text(device.name);Quiet(if(device.current) "This device" else "Paired ${shortTime(device.createdAt)}")}
                if(!device.current) TextButton({revoking=device}) {Text("Revoke")}
            }
        }}
        state.error?.let {message->item {Text(message,color=MaterialTheme.colorScheme.error)}}
        item {TextButton({removing=computer}) {Text("Remove ${computer.name} from this phone",color=MaterialTheme.colorScheme.error)}}
    }
    revoking?.let {device->AlertDialog({revoking=null},title={Text("Revoke ${device.name}?")},text={Text("It loses access right away and has to be paired again.")},
        confirmButton={TextButton({model.revoke(device);revoking=null}) {Text("Revoke")}},dismissButton={TextButton({revoking=null}) {Text("Cancel")}})}
    removing?.let {computer->AlertDialog({removing=null},title={Text("Remove ${computer.name}?")},text={Text("This phone forgets its key. Nothing on the Mac is deleted.")},
        confirmButton={TextButton({model.disconnect();removing=null;close()}) {Text("Remove")}},dismissButton={TextButton({removing=null}) {Text("Cancel")}})}
}
