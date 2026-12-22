package com.izsk.zcoder

import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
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

@Composable internal fun ConnectionDialog(dismiss:()->Unit,pair:(String,String)->Unit,connect:(String,Boolean)->Unit) {
    val context=LocalContext.current
    var link by remember {mutableStateOf("")};var remember by remember {mutableStateOf(true)};var error by remember {mutableStateOf<String?>(null)}
    var scanning by remember {mutableStateOf(false)}
    var codeMode by remember {mutableStateOf(false)};var address by remember {mutableStateOf("")};var code by remember {mutableStateOf("")}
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

@Composable internal fun Welcome(connect:()->Unit) = Column(Modifier.fillMaxSize().padding(24.dp),verticalArrangement=Arrangement.spacedBy(16.dp,Alignment.CenterVertically)) {
    Text("Connect your Mac",style=MaterialTheme.typography.headlineMedium)
    Quiet("On the Mac, open the Z Coder pairing page and scan its QR code here. Your chats stay on your own computers.")
    Button(connect) {Text("Connect a Mac")}
}

@Composable internal fun Offline(state:BridgeUiState,pair:()->Unit,retry:()->Unit) = Column(Modifier.fillMaxSize().padding(24.dp),verticalArrangement=Arrangement.spacedBy(16.dp,Alignment.CenterVertically)) {
    val name=state.computers.find {it.id==state.selectedComputer}?.name ?: "Your Mac"
    Text(if(state.keyRejected) "Pair $name again" else "$name is offline",style=MaterialTheme.typography.headlineMedium)
    Quiet(state.error ?: "Reconnecting. Your draft is kept and sending is paused.")
    Button(if(state.keyRejected) pair else retry) {Text(if(state.keyRejected) "Pair again" else "Try again")}
}

@Composable internal fun Computers(state:BridgeUiState,model:BridgeViewModel,connect:()->Unit,openChats:()->Unit) {
    var removing by remember {mutableStateOf<ComputerProfile?>(null)}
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
                if(state.selectedComputer==computer.id) TextButton({removing=computer}) {Text("Remove")}
            }
        }}
        item {Quiet(state.pushStatus)}
    }
    removing?.let {computer->AlertDialog({removing=null},title={Text("Remove ${computer.name}?")},text={Text("This phone forgets its key. Nothing on the Mac is deleted.")},
        confirmButton={TextButton({model.disconnect();removing=null}) {Text("Remove")}},dismissButton={TextButton({removing=null}) {Text("Cancel")}})}
}
