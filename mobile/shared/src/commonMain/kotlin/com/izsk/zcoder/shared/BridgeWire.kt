package com.izsk.zcoder.shared

import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** Never include a code or token in logs or diagnostics. */
class PairingConnection(val address:String,val code:String,val fingerprint:String="")

class BridgeConnection(val baseUrl: String, val token: String, val fingerprint: String = "") {
    override fun toString() = "BridgeConnection($baseUrl, token=redacted)"
}

@Serializable data class BridgeComputer(val id: String, val name: String)
@Serializable data class BridgeCapabilities(
    val readMessages: Boolean = false, val sendMessage: Boolean = false,
    val resolveStructuredQuestion: Boolean = false, val answerApproval: Boolean = false, val stop: Boolean = false,
    val changeModel: Boolean = false,
)
@Serializable data class BridgeSession(
    val key: String, val id: String, val computerId: String, val provider: String,
    val title: String, val project: String, val capabilities: BridgeCapabilities,
    val preview: String = "", val availability: String = "unknown", val statusDetail: String = "",
    val model: String? = null, val effort: String? = null, val unread: Boolean = false, val latestSequence: Long = 0,
    val updatedAt: Double = 0.0, val projectPath: String = "", val archived: Boolean = false,
    val pinned:Boolean=false,val muted:Boolean=false,val renamed:Boolean=false,
) {
    val providerName: String get() = if (provider == "claude") "Claude" else "Codex"
}
@Serializable data class BridgeSnapshot(val computer: BridgeComputer, val sessions: List<BridgeSession>, val nextCursor: String? = null)
@Serializable data class BridgeMessage(val id: String, val role: String, val text: String, val timestamp: String? = null, val sequence: Long = 0)
@Serializable data class BridgeQuestion(
    val text: String, val options: List<String> = emptyList(), val multiSelect: Boolean = false,
    val descriptions: Map<String, String> = emptyMap(),
)
@Serializable data class BridgeRequest(
    val id: String, val questions: List<BridgeQuestion>, val state: String,
    val canResolve: Boolean = false, val replyAsChat: Boolean = false, val expiresAt: Double? = null, val kind:String="question",
    val allowText:Boolean=false,val approval:ApprovalDetail?=null,
)
/** What exactly an approval would allow. The risk is the Mac's hint, never a decision. */
@Serializable data class ApprovalDetail(val tool:String="",val command:String="",val note:String="",val folder:String="",
    val risk:String="medium",val riskReason:String="",val input:String="") {
    val title:String get()=when(tool) {"Bash"->"Run this command?";"Edit","Write","NotebookEdit"->"Change this file?";"Read"->"Read this file?";"WebFetch"->"Open this page?";else->"Use $tool?"}
    val riskLabel:String get()=(when(risk) {"high"->"High risk";"low"->"Low risk";else->"Medium risk"})+(if(riskReason.isEmpty()) "" else ". $riskReason.")
}
@Serializable data class InboxItem(val id:String,val questions:List<BridgeQuestion>,val state:String,val canResolve:Boolean=false,val expiresAt:Double?=null,
    val kind:String="question",val allowText:Boolean=false,val approval:ApprovalDetail?=null,val sessionKey:String,val provider:String,val title:String,val project:String="") {
    val request:BridgeRequest get()=BridgeRequest(id,questions,state,canResolve,false,expiresAt,kind,allowText,approval)
}
@Serializable data class InboxEvent(val sequence:Long,val kind:String,val createdAt:Double=0.0,val sessionKey:String,val provider:String,val title:String,val project:String="",val preview:String="")
@Serializable data class AlertSettings(val questions:Boolean=true,val approvals:Boolean=true,val failures:Boolean=true,val finished:Boolean=true,
    val messages:Boolean=false,val quota:Boolean=true,val summary:Boolean=false,val quiet:Boolean=false,val quietFrom:String="22:00",val quietTo:String="08:00")
@Serializable data class BridgePresence(val mode:String="auto",val answering:String="phone")
@Serializable data class BridgeInbox(val computer:BridgeComputer,val presence:BridgePresence=BridgePresence(),val waiting:List<InboxItem> = emptyList(),val recent:List<InboxEvent> = emptyList())
@Serializable data class BridgeHistory(
    val messages: List<BridgeMessage>, val questions: List<BridgeRequest> = emptyList(),
    val partial: Boolean = false, val truncated: Boolean = false, val nextBefore: Long? = null,
    val streamId: String? = null, val activity:String="unknown",val steps:List<BridgeStep> = emptyList(),
)
/** Something the assistant did after the message with sequence `after`. */
@Serializable data class BridgeStep(val id:String,val kind:String,val title:String="",val detail:String="",val status:String="done",
    val passed:Int?=null,val failed:Int?=null,val result:String="",val after:Long=0) {
    val verb:String get()=when(kind) {"command"->if(status=="running") "Running" else "Ran";"edit"->"Edited";"read"->"Read";"search"->"Searched for";"web"->"Looked up";"error"->"Stopped with an error:";else->"Used"}
}
@Serializable data class MessageHit(val sessionKey:String,val provider:String,val title:String,val project:String="",val sequence:Long,val role:String="",val timestamp:String?=null,val snippet:String="")
@Serializable private data class HitList(val results:List<MessageHit>)
@Serializable data class ChangedFile(val path:String,val status:String="changed",val added:Int=0,val removed:Int=0,val diff:String="",val note:String="")
@Serializable data class ProjectChanges(val available:Boolean,val reason:String="",val branch:String="",val files:List<ChangedFile> = emptyList(),val truncated:Boolean=false)
@Serializable data class BridgeReceipt(
    val status: String, val commandId: String? = null, val deliveryConfirmed: Boolean = false,
    val message: String? = null, val requestId: String? = null, val sessionKey: String? = null,
) {
    val displayText: String get() = when (status) {
        "queued" -> "Queued on your Mac. The desktop chat must be open to continue."
        "sent_to_inbox" -> "Sent. Waiting for the reply."
        "answer_submitted" -> "Answer submitted. Waiting for the assistant to continue."
        "started" -> "Started on your Mac."
        "rejected" -> message ?: "The desktop rejected this message."
        else -> "Delivery is uncertain. Check the conversation before sending again."
    }
}
@Serializable data class LaunchProject(val path:String,val name:String)
@Serializable data class LaunchModel(val id:String,val name:String,val efforts:List<String> = emptyList())
data class ModelChoice(val model:String,val effort:String)
@Serializable data class LaunchOptions(val projects:List<LaunchProject> = emptyList(),val claude:List<LaunchModel> = emptyList(),val codex:List<LaunchModel> = emptyList()) {
    fun models(provider:String):List<LaunchModel> = if(provider=="claude") claude else codex
    /** What a chat uses now. Claude reports full names such as claude-haiku-5-5 for the model listed as haiku. */
    fun current(chat:BridgeSession):ModelChoice {
        val used=chat.model.orEmpty();val known=models(chat.provider)
        return ModelChoice((known.find {it.id==used} ?: known.find {it.id in used})?.id.orEmpty(),chat.effort.orEmpty())
    }
    fun efforts(provider:String,model:String):List<String> = models(provider).find {it.id==model}?.efforts.orEmpty()
    /** The same effort with another model, where that model has it. */
    fun switch(provider:String,choice:ModelChoice,model:String) = ModelChoice(model,choice.effort.takeIf {it in efforts(provider,model)}.orEmpty())
    fun label(chat:BridgeSession,choice:ModelChoice):String =
        listOf(models(chat.provider).find {it.id==choice.model}?.name ?: chat.model ?: "Model",BridgeCodec.effortName(choice.effort)).filter {it.isNotEmpty()}.joinToString(", ")
}
@Serializable private data class LaunchCommand(val provider:String,val project:String,val text:String,val model:String?,val effort:String?,val commandId:String)
@Serializable private data class SendCommand(val text: String, val commandId: String, val attachments:List<String> = emptyList(),val model:String?=null,val effort:String?=null)
@Serializable private data class AnswerCommand(val answers: Map<String, List<String>>, val text:Map<String,String> = emptyMap())
@Serializable private data class ReadCommand(val sequence: Long)
@Serializable private data class VisibilityCommand(val hidden: Boolean)
@Serializable data class TokenMetrics(val input: Double? = null, val output: Double? = null,
    val cacheRead: Double? = null, val cacheWrite: Double? = null, val reasoning: Double? = null, val total: Double? = null)
@Serializable data class ContextMetrics(val usedTokens: Double? = null, val windowTokens: Double? = null,
    val percent: Double? = null, val measurement: String = "unavailable", val windowSource:String="unavailable")
@Serializable data class CostMetrics(val amount: Double? = null, val currency: String = "USD",
    val measurement: String = "unavailable", val label: String = "Estimated API-equivalent cost",
    val minimum:Double?=null,val maximum:Double?=null,val coverage:String="",val pricingVerifiedAt:String?=null)
@Serializable data class ChatTelemetry(val model: String? = null, val availability: String = "unavailable",
    val tokens: TokenMetrics = TokenMetrics(), val context: ContextMetrics = ContextMetrics(),
    val cost: CostMetrics = CostMetrics(), val observedAt: String? = null, val coverage: String = "")
@Serializable data class UsageWindow(val id: String, val label: String, val usedPercent: Double? = null,
    val remainingPercent: Double? = null, val resetsAt: String? = null, val windowSeconds: Double? = null,
    val pace:String="",val runsOutAt:String?=null)
@Serializable data class ResetCredit(val id:String, val title:String="Banked reset", val description:String="", val status:String="unknown", val resetType:String="unknown", val expiresAt:String?=null)
@Serializable data class ResetSummary(val availability:String="unavailable",val availableCount:Int?=null,val credits:List<ResetCredit> = emptyList())
@Serializable data class UsageAccount(val provider: String, val label: String, val plan: String? = null,
    val windows: List<UsageWindow> = emptyList(), val source: String = "", val sourceUpdatedAt: String? = null,
    val stale: Boolean = true, val availability: String = "unavailable", val resets:ResetSummary?=null,val accountBinding:String?=null)
@Serializable data class UsageSnapshot(val accounts: List<UsageAccount> = emptyList(), val stale: Boolean = true,val suggestion:String?=null)
@Serializable data class UsageDay(val day:String,val claude:Long=0,val codex:Long=0) {val total:Long get()=claude+codex}
@Serializable data class UsageShare(val name:String,val tokens:Long)
@Serializable data class UsageCost(val minimum:Double?=null,val maximum:Double?=null,val measurement:String="unavailable")
@Serializable data class UsageHistory(val days:List<UsageDay> = emptyList(),val projects:List<UsageShare> = emptyList(),val models:List<UsageShare> = emptyList(),val cost:UsageCost=UsageCost())

@Serializable data class ProviderHealth(val version:String?=null,val ok:Boolean=false,val detail:String="")
@Serializable data class HookHealth(val projects:List<String> = emptyList(),val missing:List<String> = emptyList())
@Serializable data class BridgeHealth(val computer:BridgeComputer,val version:String="",val startedAt:Double=0.0,val lastScan:Double?=null,
    val issues:Int=0,val addresses:List<String> = emptyList(),val providers:Map<String,ProviderHealth> = emptyMap(),val hooks:HookHealth=HookHealth(),val androidBuild:Int?=null)
@Serializable data class PairedDevice(val id:String,val name:String,val createdAt:Double=0.0,val expiresAt:Double=0.0,val current:Boolean=false)
@Serializable private data class DeviceList(val devices:List<PairedDevice>)

object BridgeCodec {
    private val json = Json { ignoreUnknownKeys = true }

    private const val CODE_PORT=47932
    /** Private IPv4 only. Everything except a simulator on the Mac itself is encrypted. */
    private fun base(scheme:String,host:String,port:String):String {
        val octets=host.split('.').map {it.toInt()}
        require(octets.all {it in 0..255} && (octets[0]==10 || octets[0]==127 || (octets[0]==192 && octets[1]==168) || (octets[0]==100 && octets[1] in 64..127) || (octets[0]==172 && octets[1] in 16..31))) {
            "Z Coder connects only to a private address, on your network or Tailscale."
        }
        require(port.toInt() in 1..65535) {"That port number is not valid."}
        require(scheme=="https" || octets[0]==127) {"This Mac now uses an encrypted connection. Pair again with a new QR code."}
        return "$scheme://$host:$port"
    }
    private const val HOST="((?:[0-9]{1,3}\\.){3}[0-9]{1,3})"
    /** The fingerprint is the SHA-256 of the Mac's certificate, so no other computer can answer in its place. */
    @Throws(Exception::class)
    fun connection(link: String): BridgeConnection {
        val (scheme,host,port,token,fingerprint)=Regex("^(https?)://$HOST:([0-9]{1,5})/?#key=([A-Za-z0-9_-]{32,256})(?:&fp=([A-Za-z0-9_-]{43}))?$")
            .matchEntire(link.trim())?.destructured ?: throw IllegalArgumentException("Paste the complete connection link from your Mac.")
        val base=base(scheme,host,port)
        require(scheme=="http" || fingerprint.isNotEmpty()) {"Paste the complete connection link from your Mac."}
        return BridgeConnection(base,token,fingerprint)
    }
    fun link(connection:BridgeConnection):String = connection.baseUrl+"/#key="+connection.token+(if(connection.fingerprint.isEmpty()) "" else "&fp="+connection.fingerprint)
    /** Saved by a version from before encryption, or damaged. */
    fun mustPairAgain(link:String):Boolean = runCatching {connection(link)}.isFailure

    /** What someone types: the address alone is enough. */
    @Throws(Exception::class)
    fun pairingAddress(value:String):String {
        val (scheme,host,port)=Regex("^(?:(https?)://)?$HOST(?::([0-9]{1,5}))?/?$").matchEntire(value.trim())?.destructured
            ?: throw IllegalArgumentException("Enter the address shown on the pairing page, such as 192.168.1.10:$CODE_PORT.")
        return base(scheme.ifEmpty {"https"},host,port.ifEmpty {"$CODE_PORT"})
    }
    @Throws(Exception::class)
    fun pairingScan(value:String):PairingConnection {
        val (address,code,fingerprint)=Regex("^zcoder-pair:(https?://[^#]+)#code=([A-Z2-9]{6})(?:&fp=([A-Za-z0-9_-]{43}))?$").matchEntire(value.trim())?.destructured
            ?: throw IllegalArgumentException("This is not a Z Coder pairing QR.")
        val checked=pairingAddress(address)
        require(checked.startsWith("http:") || fingerprint.isNotEmpty()) {"This is not a Z Coder pairing QR."}
        return PairingConnection(checked,code,fingerprint)
    }

    @Throws(Exception::class)
    fun scannedConnection(value: String): String = link(connection(value.trim().replace("/mobile#key=", "/#key=")))

    /** The same computer and key at another of its addresses, after its network changed. */
    @Throws(Exception::class)
    fun moved(link:String,address:String):String = connection(link).let {current->
        val port=current.baseUrl.substringAfterLast(':')
        link(BridgeConnection(current.baseUrl.substringBefore("://")+"://$address:$port",current.token,current.fingerprint)).also {connection(it)}
    }
    @Throws(Exception::class) fun health(value:String):BridgeHealth = json.decodeFromString(value)
    @Throws(Exception::class) fun devices(value:String):List<PairedDevice> = json.decodeFromString<DeviceList>(value).devices.sortedByDescending {it.current}
    @Throws(Exception::class) fun snapshot(value: String): BridgeSnapshot = json.decodeFromString(value)
    @Throws(Exception::class) fun history(value: String): BridgeHistory = json.decodeFromString(value)
    @Throws(Exception::class) fun receipt(value: String): BridgeReceipt = json.decodeFromString(value)
    @Throws(Exception::class) fun details(value: String): ChatTelemetry = json.decodeFromString(value)
    @Throws(Exception::class) fun usage(value: String): UsageSnapshot = json.decodeFromString(value)
    fun command(text: String, commandId: String): String = json.encodeToString(SendCommand(text, commandId))
    /** `choice` only when the user picked another model or effort for this chat. */
    fun attachmentCommand(text:String, commandId:String, attachments:List<String>,choice:ModelChoice?=null):String =
        json.encodeToString(SendCommand(text,commandId,attachments,choice?.model?.ifEmpty {null},choice?.effort?.ifEmpty {null}))
    /** `text` is an answer in the user's own words, or why an approval was denied. */
    fun answer(answers: Map<String, List<String>>, text:Map<String,String> = emptyMap()): String = json.encodeToString(AnswerCommand(answers,text.mapValues {it.value.trim()}.filterValues {it.isNotEmpty()}))
    @Throws(Exception::class) fun alerts(value:String):AlertSettings = json.decodeFromString(value)
    /** What a lock screen or a push without a connection may say. */
    fun alertText(kind:String):String = when(kind) {
        "question"->"A question needs your answer";"approval"->"A request needs your permission";"failed"->"A task stopped with an error"
        "finished"->"A task finished";"message"->"New message";"summary"->"Your daily summary is ready";else->"Usage changed"
    }
    @Throws(Exception::class) fun session(value:String):BridgeSession = json.decodeFromString(value)
    @Throws(Exception::class) fun hits(value:String):List<MessageHit> = json.decodeFromString<HitList>(value).results
    @Throws(Exception::class) fun changes(value:String):ProjectChanges = json.decodeFromString(value)
    /** One line for a run of activity, ending with the latest test result. */
    fun stepSummary(steps:List<BridgeStep>):String {
        fun count(n:Int,one:String,many:String)="$n ${if(n==1) one else many}"
        val by=steps.groupBy {it.kind};val parts=mutableListOf<String>()
        by["command"]?.let {parts+="ran "+count(it.size,"command","commands")};by["edit"]?.let {parts+="edited "+count(it.distinctBy {s->s.title}.size,"file","files")}
        by["read"]?.let {parts+="read "+count(it.distinctBy {s->s.title}.size,"file","files")};by["search"]?.let {parts+="searched "+count(it.size,"time","times")}
        by["web"]?.let {parts+="looked up "+count(it.size,"page","pages")};by["tool"]?.let {parts+="used "+count(it.size,"tool","tools")}
        val tests=steps.lastOrNull {it.passed!=null}?.let {if((it.failed ?: 0)>0) " ${count(it.failed!!,"test","tests")} failed." else " ${count(it.passed!!,"test","tests")} passed."}.orEmpty()
        val error=if("error" in by) " Stopped with an error." else ""
        return ((if(parts.isEmpty()) "" else parts.joinToString(", ").replaceFirstChar {it.uppercase()}+".")+tests+error).trim()
    }
    @Throws(Exception::class) fun usageHistory(value:String):UsageHistory = json.decodeFromString(value)
    /** 12400000 as 12.4M. */
    fun tokens(value:Long):String {
        val (size,unit)=listOf(1_000_000_000L to "B",1_000_000L to "M",1_000L to "K").firstOrNull {value>=it.first} ?: return value.toString()
        val tenths=value*10/size
        return "${tenths/10}"+(if(tenths%10==0L) "" else ".${tenths%10}")+unit
    }
    fun dollars(value:Double):String {val cents=kotlin.math.round(value*100).toLong();return "$${cents/100}."+(cents%100).toString().padStart(2,'0')}
    /** What the same Claude requests would have cost through the paid API; null when nothing could be priced. */
    fun apiValue(cost:UsageCost):String? {
        val low=cost.minimum ?: return null;val high=cost.maximum ?: low
        return "The Claude part would cost about "+dollars(low)+(if(high-low>=0.01) " to "+dollars(high) else "")+" through the paid API"+(if(cost.measurement=="partial_estimate") ", not counting models without a known price." else ".")
    }
    @Throws(Exception::class) fun launchOptions(value:String):LaunchOptions = json.decodeFromString(value)
    /** An empty model or effort means the provider's own default. */
    fun launch(provider:String,project:String,text:String,model:String,effort:String,commandId:String):String =
        json.encodeToString(LaunchCommand(provider,project,text.trim(),model.ifEmpty {null},effort.ifEmpty {null},commandId))
    fun effortName(value:String):String = when(value) {"xhigh"->"Extra high";else->value.replaceFirstChar {it.uppercase()}}
    @Throws(Exception::class) fun inbox(value:String):BridgeInbox = json.decodeFromString(value)
    fun read(sequence: Long): String = json.encodeToString(ReadCommand(sequence))
    fun visibility(hidden: Boolean): String = json.encodeToString(VisibilityCommand(hidden))
    fun error(value: String, status: Int): String = runCatching {
        json.parseToJsonElement(value).jsonObject["error"]?.jsonPrimitive?.content
    }.getOrNull() ?: "The bridge returned HTTP $status."
    /** Bound both row count and text memory while retaining a contiguous history window. */
    fun window(messages:List<BridgeMessage>,keepOldest:Boolean):List<BridgeMessage> {
        var bytes=0L;var count=0
        val ordered=if(keepOldest) messages else messages.asReversed()
        for(message in ordered) {
            val size=message.text.length.toLong()*2
            if(count>=600 || (count>0 && bytes+size>4*1024*1024)) break
            bytes+=size;count++
        }
        return if(keepOldest) messages.take(count) else messages.takeLast(count)
    }
    fun search(sessions: List<BridgeSession>, query: String, provider: String): List<BridgeSession> {
        val words = query.lowercase().split(Regex("\\s+")).filter { it.isNotEmpty() }
        return sessions.filter { session ->
            (provider == "All" || session.providerName == provider) &&
                words.all { it in "${session.project} ${session.title} ${session.preview}".lowercase() }
        }
    }
}
