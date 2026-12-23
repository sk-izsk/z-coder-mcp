package com.izsk.zcoder

import android.app.Application
import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.izsk.zcoder.shared.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.io.IOException
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URLEncoder
import java.security.KeyStore
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

private class BridgeHttpError(val status: Int, message: String) : IOException(message)

/** OS-keystore-encrypted connection link; Android backup is disabled in the manifest. */
internal class ConnectionVault(context: Context) {
    private val prefs = context.getSharedPreferences("bridge_secret", Context.MODE_PRIVATE)
    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey("zcoder.connection", null) as? SecretKey)?.let { return it }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
            init(KeyGenParameterSpec.Builder("zcoder.connection", KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        }.generateKey()
    }
    fun put(name: String, value: String?) {
        if (value == null) { prefs.edit().remove(name).apply(); return }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
        val encrypted = cipher.iv + cipher.doFinal(value.toByteArray(Charsets.UTF_8))
        check(prefs.edit().putString(name, Base64.encodeToString(encrypted, Base64.NO_WRAP)).commit())
    }
    fun get(name: String): String? = runCatching {
        val bytes = Base64.decode(prefs.getString(name, null) ?: return null, Base64.NO_WRAP)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, bytes.copyOfRange(0, 12))) }
        String(cipher.doFinal(bytes.copyOfRange(12, bytes.size)), Charsets.UTF_8)
    }.getOrNull()
}

private object PageCache {
    private val pages=linkedMapOf<String,Pair<String,String>>()
    @Synchronized fun get(key:String)=pages[key]
    @Synchronized fun put(key:String,tag:String,body:String) {
        if(body.length>2*1024*1024) return
        pages.remove(key);pages[key]=tag to body
        while(pages.size>16 || pages.values.sumOf {it.second.length.toLong()*2}>8*1024*1024) pages.remove(pages.keys.first())
    }
}

internal suspend fun request(connection: BridgeConnection, path: String, body: String? = null, deviceId: String = "default", connectMillis: Int = 8000): String = withContext(Dispatchers.IO) {
    val cacheKey=connection.baseUrl+path+deviceId+java.security.MessageDigest.getInstance("SHA-256").digest(connection.token.toByteArray()).joinToString("") {"%02x".format(it)}
    val cached=if(body==null) PageCache.get(cacheKey) else null
    val http = PinnedTls.open(connection.baseUrl + path, connection.fingerprint)
    try {
        http.connectTimeout = connectMillis; http.readTimeout = if (body == null) 10000 else 45000
        http.instanceFollowRedirects = false
        http.setRequestProperty("Authorization", "Bearer ${connection.token}")
        http.setRequestProperty("Accept", "application/json")
        http.setRequestProperty("X-ZCoder-Device", deviceId)
        cached?.let {http.setRequestProperty("If-None-Match",it.first)}
        if (body != null) {
            http.requestMethod = "POST"; http.doOutput = true
            http.setRequestProperty("Content-Type", "application/json")
            http.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
        }
        val code = http.responseCode
        if(code==304 && cached!=null) return@withContext cached.second
        val data = (if (code in 200..299) http.inputStream else http.errorStream)?.use { stream ->
            val output = ByteArrayOutputStream(); val buffer = ByteArray(8192)
            while (true) {
                val count = stream.read(buffer); if (count < 0) break
                check(output.size() + count <= 10 * 1024 * 1024) { "This page is too large for the test client." }
                output.write(buffer, 0, count)
            }; output.toByteArray()
        } ?: byteArrayOf()
        val text = String(data, Charsets.UTF_8)
        if (code !in 200..299) throw BridgeHttpError(code, BridgeCodec.error(text, code))
        if(body==null) http.getHeaderField("ETag")?.let {PageCache.put(cacheKey,it,text)}
        text
    } finally { http.disconnect() }
}

/** An image the Mac agreed to show, no larger than the screen needs. */
internal suspend fun requestImage(connection:BridgeConnection,path:String,deviceId:String):android.graphics.Bitmap? = withContext(Dispatchers.IO) {
    val http=PinnedTls.open(connection.baseUrl+path,connection.fingerprint)
    try {
        http.connectTimeout=8000;http.readTimeout=20000;http.instanceFollowRedirects=false
        http.setRequestProperty("Authorization","Bearer ${connection.token}");http.setRequestProperty("X-ZCoder-Device",deviceId)
        if(http.responseCode!=200 || http.contentLengthLong>10*1024*1024) return@withContext null
        val data=http.inputStream.use {it.readBytes()}
        val size=android.graphics.BitmapFactory.Options().apply {inJustDecodeBounds=true};android.graphics.BitmapFactory.decodeByteArray(data,0,data.size,size)
        android.graphics.BitmapFactory.decodeByteArray(data,0,data.size,android.graphics.BitmapFactory.Options().apply {inSampleSize=maxOf(1,maxOf(size.outWidth,size.outHeight)/1600)})
    } finally {http.disconnect()}
}

/** The app package this Mac built, for the system installer. Android itself refuses one signed by anyone else. */
internal suspend fun downloadUpdate(context:Context,connection:BridgeConnection,deviceId:String):java.io.File = withContext(Dispatchers.IO) {
    val http=PinnedTls.open(connection.baseUrl+"/api/downloads/android",connection.fingerprint)
    try {
        http.connectTimeout=8000;http.readTimeout=60000;http.instanceFollowRedirects=false
        http.setRequestProperty("Authorization","Bearer ${connection.token}");http.setRequestProperty("X-ZCoder-Device",deviceId)
        if(http.responseCode!=200) throw BridgeHttpError(http.responseCode,"The Mac has no app to offer right now.")
        java.io.File(context.cacheDir,"update").apply {mkdirs()}.resolve("z-coder.apk").also {file->http.inputStream.use {input->file.outputStream().use {input.copyTo(it)}}}
    } finally {http.disconnect()}
}

/** A Mac changes address with its network. Ask each one it has reported; its identity must match. */
internal suspend fun relocate(id:String,link:String,addresses:List<String>,deviceId:String):String? {
    for(address in addresses) {
        val candidate=runCatching {BridgeCodec.moved(link,address)}.getOrNull() ?: continue
        if(candidate==link) continue
        val found=try {BridgeCodec.health(request(BridgeCodec.connection(candidate),"/api/health",deviceId=deviceId,connectMillis=2500))}
            catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {null}
        if(found?.computer?.id==id) return candidate
    }
    return null
}

internal data class SavedComputer(val id:String,val name:String,val link:String,val addresses:List<String>) {
    fun json()=org.json.JSONObject().put("id",id).put("name",name).put("link",link).put("addresses",org.json.JSONArray(addresses))
    companion object {
        fun all(vault:ConnectionVault):List<SavedComputer> {
            val rows=org.json.JSONArray(vault.get("computers") ?: "[]")
            return (0 until rows.length()).map {rows.getJSONObject(it)}.map {row->
                val known=row.optJSONArray("addresses");SavedComputer(row.getString("id"),row.getString("name"),row.getString("link"),(0 until (known?.length() ?: 0)).map(known!!::getString))
            }
        }
    }
}

data class DraftFile(val id:String,val name:String,val path:String,val size:Long,val status:String="uploading",val progress:Float=0f)

/** Text and files another app handed over, waiting for the user to pick a chat. */
data class SharedDraft(val text:String,val files:List<android.net.Uri>)

data class ComputerProfile(val id: String, val name: String, val status: String = "reconnecting")

data class BridgeUiState(
    val pushStatus:String="",
    val files:Map<String,List<DraftFile>> = emptyMap(),
    val computers: List<ComputerProfile> = emptyList(), val selectedComputer: String? = null,
    val snapshot: BridgeSnapshot? = null, val online: Boolean = false, val connecting: Boolean = false,
    val keyRejected: Boolean = false, val error: String? = null, val historyError: String? = null,
    val activeKey: String? = null, val history: BridgeHistory? = null,
    val steps:List<BridgeStep> = emptyList(),val focus:Long?=null,val hits:List<MessageHit> = emptyList(),val changes:ProjectChanges?=null,
    val byProject:Boolean=false,val prompts:List<String> = emptyList(),val share:SharedDraft?=null,
    val updating:Boolean=false,val usageHistory:UsageHistory?=null,val launch:LaunchOptions?=null,val choices:Map<String,ModelChoice> = emptyMap(),val starting:Boolean=false,val startNote:String?=null,
    val messages: List<BridgeMessage> = emptyList(), val nextBefore: Long? = null,
    val loadingHistory: Boolean = false, val sending: Boolean = false, val delivery: String? = null,
    val hidden: Set<String> = emptySet(), val drafts: Map<String, String> = emptyMap(),
    val uncertainKeys: Set<String> = emptySet(),
    val activeSession: BridgeSession? = null, val details: ChatTelemetry? = null,
    val usage: UsageSnapshot? = null, val loadingMoreChats: Boolean = false,
    val viewingEarlier: Boolean = false, val hasNewer: Boolean = false,
    val inboxes:Map<String,BridgeInbox> = emptyMap(),val answering:Set<String> = emptySet(),val inboxNote:String?=null,
    val health: BridgeHealth? = null, val devices: List<PairedDevice> = emptyList(),val alerts:AlertSettings?=null,
)

class BridgeViewModel(application: Application) : AndroidViewModel(application) {
    private val vault = ConnectionVault(application)
    private val prefs = application.getSharedPreferences("bridge_ui", Context.MODE_PRIVATE)
    private val deviceId = prefs.getString("device", null) ?: UUID.randomUUID().toString().also { prefs.edit().putString("device", it).apply() }
    private val mutable = MutableStateFlow(BridgeUiState(hidden = prefs.getStringSet("hidden", emptySet())!!.toSet(), uncertainKeys = prefs.getStringSet("uncertain", emptySet())!!.toSet()))
    val state = mutable.asStateFlow()
    private val saved = linkedMapOf<String, SavedComputer>()
    private var pendingRemember = false
    private var pendingLink = ""
    private var connection: BridgeConnection? = null
    private var poll: Job? = null
    private var heartbeats:Job?=null
    private var foreground = false
    private var epoch = 0
    private var activeEpoch = 0
    private var searchQuery = ""; private var searchProvider = "All"; private var searchEpoch = 0
    private var searchJob: Job? = null
    private var draftJob:Job?=null
    private suspend fun call(connection: BridgeConnection, path: String, body: String? = null) = request(connection, path, body, deviceId)
    private fun listPath(cursor: String? = null): String {
        val params = mutableListOf("limit=50")
        if (searchQuery.isNotBlank()) params += "query=" + URLEncoder.encode(searchQuery.take(500), "UTF-8")
        if (searchProvider != "All") params += "provider=" + searchProvider.lowercase()
        if (cursor != null) params += "before=" + URLEncoder.encode(cursor, "UTF-8")
        return "/api/sessions?" + params.joinToString("&")
    }

    init {
        runCatching {
            val scopes=org.json.JSONObject(vault.get("files") ?: "{}")
            val restored=scopes.keys().asSequence().associateWith {scope->
                val rows=scopes.getJSONArray(scope)
                (0 until rows.length()).mapNotNull {index->
                    val row=rows.getJSONObject(index);val path=java.io.File(getApplication<Application>().cacheDir,"upload-"+row.getString("id"))
                    val ready=row.optString("status")=="ready"
                    if(ready || path.isFile) DraftFile(row.getString("id"),row.getString("name"),path.absolutePath,row.getLong("size"),if(ready) "ready" else "failed",if(ready) 1f else 0f) else null
                }
            }
            mutable.value=mutable.value.copy(files=restored)
        }
        runCatching {val savedDrafts=org.json.JSONObject(vault.get("drafts") ?: "{}");mutable.value=mutable.value.copy(drafts=savedDrafts.keys().asSequence().associateWith {savedDrafts.getString(it)})}
        mutable.value=mutable.value.copy(byProject=prefs.getBoolean("byProject",false),prompts=org.json.JSONArray(prefs.getString("prompts","[]")).let {rows->(0 until rows.length()).map(rows::getString)})
        runCatching {SavedComputer.all(vault).forEach {saved[it.id]=it}}
        mutable.value=mutable.value.copy(computers=saved.values.map {if(BridgeCodec.mustPairAgain(it.link)) ComputerProfile(it.id,it.name,"pair_again") else ComputerProfile(it.id,it.name)})
        val initial=(saved[prefs.getString("selectedComputer",null)] ?: saved.values.firstOrNull())?.link ?: vault.get("connection")
        initial?.let {connect(it,true)}
        BridgeNotifications.schedule(application)
    }
    private fun saveProfiles() {
        vault.put("computers",org.json.JSONArray(saved.values.map {it.json()}).toString());vault.put("connection",null)
    }
    fun switchComputer(id: String) {saved[id]?.let {connect(it.link,true)}}
    private fun profileStatus(id:String,status:String) {
        BridgeNotifications.presence(getApplication(),id,mutable.value.computers.find {it.id==id}?.name ?: "Computer",status=="online",status=="pair_again")
        mutable.value=mutable.value.copy(computers=mutable.value.computers.map {if(it.id==id) it.copy(status=status) else it})
    }
    private suspend fun checkComputers() {
        val attempt=epoch
        for((id,value) in saved.toMap()) {
            if(id==mutable.value.selectedComputer) continue
            val status=if(BridgeCodec.mustPairAgain(value.link)) "pair_again" else try {loadInbox(id);"online"}
                catch(cancel:CancellationException) {throw cancel} catch(e:Exception) {if(e !is BridgeHttpError) "offline" else if(e.status==401) "pair_again" else "online"}
            if(attempt==epoch) profileStatus(id,status)
        }
    }

    fun foreground(value: Boolean) { foreground = value;if(!value) heartbeats?.cancel();restartPolling() }
    private fun restartPolling() {
        poll?.cancel()
        if (foreground && connection != null) poll = viewModelScope.launch {
            var tick = 0
            while (isActive) {
                if (tick++ % 6 == 0 || !mutable.value.online) { refresh(); refreshHealth(); refreshUsage();if(heartbeats?.isActive!=true) heartbeats=viewModelScope.launch {checkComputers()} }
                refreshHistory();refreshInbox(mutable.value.selectedComputer)
                connection?.let {runCatching {BridgeNotifications.poll(getApplication(),it,mutable.value.selectedComputer.orEmpty(),deviceId)}}
                delay(if (mutable.value.online) 3000 else 6000)
            }
        }
    }
    fun pair(address:String,code:String,fingerprint:String) {
        val base=try {BridgeCodec.pairingAddress(address)} catch(error:Exception) {mutable.value=mutable.value.copy(error=error.message);return}
        mutable.value=mutable.value.copy(connecting=true,error=null)
        viewModelScope.launch {
            try {
                val body=org.json.JSONObject().put("code",code).put("name",android.os.Build.MODEL).toString()
                // A scanned code brings the Mac's fingerprint. A typed one trusts what this address shows now, and only that from here on.
                val pin=fingerprint.ifEmpty {withContext(Dispatchers.IO) {PinnedTls.first(base)}}
                val result=org.json.JSONObject(request(BridgeConnection(base,"",pin),"/api/pair",body,deviceId))
                connect(BridgeCodec.link(BridgeConnection(base,result.getString("token"),pin)),true)
            } catch(error:Exception) {mutable.value=mutable.value.copy(connecting=false,error=error.message ?: "Pairing failed. Check the computer address and generate a fresh code.")}
        }
    }
    fun connect(link: String, remember: Boolean) {
        val next = try { BridgeCodec.connection(link) } catch (error: Exception) {
            val old = saved.values.find { it.link == link }
            if (old == null) mutable.value = mutable.value.copy(error = error.message) else { // Paired before connections were encrypted.
                poll?.cancel(); epoch++; activeEpoch++; connection = null
                mutable.value = mutable.value.copy(selectedComputer = old.id, keyRejected = true, online = false, connecting = false, snapshot = null, activeKey = null, error = "Connections to your Mac are encrypted now. Pair once more to continue.")
            }
            return
        }
        pendingRemember=remember;pendingLink=link.trim()
        poll?.cancel(); epoch++; activeEpoch++; connection = next
        mutable.value = mutable.value.copy(connecting = true, online = false, error = null, keyRejected = false,
            snapshot = null, activeKey = null, history = null, messages = emptyList(), sending = false,
            activeSession = null, details = null, usage = null, usageHistory = null, selectedComputer=saved.values.find {it.link==link.trim()}?.id, health = null, devices = emptyList(), alerts = null)
        val attempt = epoch
        viewModelScope.launch {
            if (refresh() && attempt == epoch) {
                configurePush()
                runCatching { if(remember) saveProfiles() }.onFailure {
                    mutable.value = mutable.value.copy(error = "Connected for this launch. Secure storage is unavailable.")
                }
            }
            if (attempt == epoch) restartPolling()
        }
    }
    fun disconnect() {
        poll?.cancel(); epoch++; activeEpoch++; connection = null
        saved.remove(mutable.value.selectedComputer);runCatching {saveProfiles()}
        mutable.value = BridgeUiState(inboxes=mutable.value.inboxes.filterKeys {it in saved},computers=saved.values.map {ComputerProfile(it.id,it.name)},byProject=mutable.value.byProject,prompts=mutable.value.prompts,hidden = mutable.value.hidden, uncertainKeys = mutable.value.uncertainKeys,drafts=mutable.value.drafts,files=mutable.value.files)
        saved.keys.firstOrNull()?.let {switchComputer(it)}
    }
    fun retry() { viewModelScope.launch { refresh(); refreshHistory() } }
    fun search(query: String, provider: String) {
        searchQuery = query.take(500); searchProvider = provider; searchEpoch++
        mutable.value=mutable.value.copy(snapshot=mutable.value.snapshot?.copy(sessions=emptyList(),nextCursor=null),hits=emptyList())
        searchJob?.cancel(); searchJob = viewModelScope.launch {
            delay(250); refresh()
            val current=connection ?: return@launch;val asked=searchEpoch
            val hits=if(searchQuery.isBlank()) emptyList() else try {BridgeCodec.hits(call(current,"/api/search?query="+URLEncoder.encode(searchQuery,"UTF-8")))}
                catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {emptyList()}
            if(asked==searchEpoch) mutable.value=mutable.value.copy(hits=hits.filter {provider=="All" || it.provider==provider.lowercase()})
        }
    }
    fun moreChats() {
        val cursor = mutable.value.snapshot?.nextCursor ?: return
        val current = connection ?: return; val attempt = epoch; val filter = searchEpoch
        if (mutable.value.loadingMoreChats) return
        mutable.value = mutable.value.copy(loadingMoreChats = true)
        viewModelScope.launch {
            try {
                val page = BridgeCodec.snapshot(call(current, listPath(cursor)))
                if (attempt == epoch && filter == searchEpoch) {
                    val old = mutable.value.snapshot
                    mutable.value = mutable.value.copy(snapshot = page.copy(sessions = (old?.sessions.orEmpty() + page.sessions).distinctBy { it.key }), loadingMoreChats = false)
                }
            } catch (_: Exception) { if (attempt == epoch) mutable.value = mutable.value.copy(loadingMoreChats = false) }
        }
    }
    private suspend fun configurePush() {
        mutable.value=mutable.value.copy(pushStatus=BridgePush.register(getApplication(),connection ?: return,deviceId))
    }
    private fun link(computer:String):BridgeConnection? = if(computer==mutable.value.selectedComputer) connection else saved[computer]?.let {runCatching {BridgeCodec.connection(it.link)}.getOrNull()}
    private suspend fun loadInbox(computer:String) {
        val next=BridgeCodec.inbox(call(link(computer) ?: return,"/api/inbox"))
        if(next.computer.id==computer) {
            mutable.value=mutable.value.copy(inboxes=mutable.value.inboxes+(computer to next));HomeWidget.inbox(getApplication(),next)
        }
    }
    private suspend fun refreshInbox(computer:String?) {
        try {loadInbox(computer ?: return)} catch(cancel:CancellationException) {throw cancel} catch(_:Exception) { /* Connection state is reported by refresh. */ }
    }
    /** Answers a question or approval on any paired Mac. The Mac accepts one answer per request, so asking again is safe. */
    fun respond(computer:String,key:String,id:String,answers:Map<String,List<String>>,text:Map<String,String>) {
        val target=link(computer) ?: return
        if(id in mutable.value.answering) return
        mutable.value=mutable.value.copy(answering=mutable.value.answering+id,inboxNote=null)
        viewModelScope.launch {
            val note=try {BridgeCodec.receipt(call(target,"/api/sessions/$key/questions/$id/answer",BridgeCodec.answer(answers,text))).displayText}
                catch(cancel:CancellationException) {throw cancel}
                catch(error:Exception) {if(error is BridgeHttpError && error.status<500) error.message ?: "This was already answered." else "Couldn’t confirm your answer. If it still shows here, try again."}
            mutable.value=mutable.value.copy(answering=mutable.value.answering-id,inboxNote=note,delivery=if(mutable.value.activeKey==key) note else mutable.value.delivery)
            refreshInbox(computer);if(mutable.value.activeKey==key) refreshHistory()
        }
    }
    private fun change(computer:String,path:String,body:org.json.JSONObject) {
        val target=link(computer) ?: return
        viewModelScope.launch {
            try {call(target,path,body.toString())} catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {mutable.value=mutable.value.copy(inboxNote="Couldn’t save that. Check the connection and try again.")}
            refreshInbox(computer)
        }
    }
    fun askOn(computer:String,mode:String)=change(computer,"/api/presence",org.json.JSONObject().put("mode",mode))
    fun clearRecent() {mutable.value.inboxes.forEach {(id,inbox)->if(inbox.recent.isNotEmpty()) change(id,"/api/inbox/dismiss",org.json.JSONObject().put("sequences",org.json.JSONArray(inbox.recent.map {it.sequence})))}}
    /** Also remembers every address this Mac currently has, for when the present one stops working. */
    private suspend fun refreshHealth(details:Boolean=false) {
        val current=connection ?: return;val attempt=epoch
        val next=try {BridgeCodec.health(call(current,"/api/health"+if(details) "?details=1" else ""))} catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {return}
        if(attempt!=epoch) return
        saved[next.computer.id]?.let {old->if(next.addresses.isNotEmpty() && old.addresses!=next.addresses) {saved[old.id]=old.copy(addresses=next.addresses);runCatching {saveProfiles()}}}
        val old=mutable.value.health
        mutable.value=mutable.value.copy(health=if(details || old==null) next else next.copy(providers=old.providers,hooks=old.hooks,androidBuild=old.androidBuild))
    }
    fun loadComputer() {
        val current=connection ?: return;val attempt=epoch
        viewModelScope.launch {
            refreshHealth(true)
            runCatching {BridgeCodec.devices(call(current,"/api/pairing/devices"))}.onSuccess {if(attempt==epoch) mutable.value=mutable.value.copy(devices=it)}
            runCatching {BridgeCodec.alerts(call(current,"/api/alerts"))}.onSuccess {if(attempt==epoch) mutable.value=mutable.value.copy(alerts=it)}
        }
    }
    fun setAlert(name:String,value:Any) {
        val current=connection ?: return
        viewModelScope.launch {
            try {
                val body=org.json.JSONObject().put(name,value).put("timezone",java.util.TimeZone.getDefault().id)
                mutable.value=mutable.value.copy(alerts=BridgeCodec.alerts(call(current,"/api/alerts",body.toString())))
            } catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {mutable.value=mutable.value.copy(error="Couldn’t save that alert setting. Check the connection and try again.")}
        }
    }
    /** Pin, mute or rename, for all of the user's devices. */
    fun setChat(key:String,name:String,value:Any) {
        val current=connection ?: return
        viewModelScope.launch {
            try {call(current,"/api/sessions/$key/prefs",org.json.JSONObject().put(name,value).toString());refresh()}
            catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {mutable.value=mutable.value.copy(inboxNote="Couldn’t save that. Check the connection and try again.")}
        }
    }
    fun revoke(device:PairedDevice) {
        val current=connection ?: return
        viewModelScope.launch {
            try {call(current,"/api/pairing/revoke",org.json.JSONObject().put("deviceId",device.id).toString());loadComputer()}
            catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {mutable.value=mutable.value.copy(error="Could not remove ${device.name}. Check the connection and try again.")}
        }
    }
    suspend fun refreshUsage() {
        val current = connection ?: return; val attempt = epoch
        try { val usage = BridgeCodec.usage(call(current, "/api/usage")); if (attempt == epoch) {mutable.value = mutable.value.copy(usage = usage);BridgeNotifications.initialUsage(getApplication(),mutable.value.selectedComputer.orEmpty(),usage)};HomeWidget.usage(getApplication(),usage) }
        catch (cancel: CancellationException) { throw cancel } catch (_: Exception) { /* Keep source timestamps on last-known data. */ }
    }
    fun update() {
        val current=connection ?: return;if(mutable.value.updating) return
        mutable.value=mutable.value.copy(updating=true,error=null)
        viewModelScope.launch {
            val app=getApplication<Application>()
            val problem=try {
                val file=downloadUpdate(app,current,deviceId)
                app.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW).setDataAndType(androidx.core.content.FileProvider.getUriForFile(app,app.packageName+".files",file),"application/vnd.android.package-archive")
                    .addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION or android.content.Intent.FLAG_ACTIVITY_NEW_TASK));null
            } catch(cancel:CancellationException) {throw cancel} catch(error:Exception) {(error as? BridgeHttpError)?.message ?: "Couldn’t get the update. Check the connection and try again."}
            mutable.value=mutable.value.copy(updating=false,error=problem)
        }
    }
    fun loadUsageHistory() {
        val current=connection ?: return;val attempt=epoch
        viewModelScope.launch {
            refreshUsage()
            try {val next=BridgeCodec.usageHistory(call(current,"/api/usage/history"));if(attempt==epoch) mutable.value=mutable.value.copy(usageHistory=next)}
            catch(cancel:CancellationException) {throw cancel} catch(_:Exception) { /* Keep what is shown; connection state is reported by refresh. */ }
        }
    }
    fun redeemReset(binding:String) {
        val current=connection ?: return
        val attempt=epoch
        // Retain this key after uncertain transport failures; retrying is the same logical operation.
        val identity="resetCommand:"+mutable.value.selectedComputer+":"+binding
        val command=prefs.getString(identity,null) ?: UUID.randomUUID().toString().also {prefs.edit().putString(identity,it).commit()}
        viewModelScope.launch {
            try {
                val result=org.json.JSONObject(call(current,"/api/usage/codex/redeem-reset",org.json.JSONObject().put("confirmed",true).put("commandId",command).put("accountBinding",binding).toString()))
                if(attempt==epoch) {
                    mutable.value=mutable.value.copy(delivery=when(result.optString("outcome")) {
                        "reset","alreadyRedeemed"->"Banked reset applied. Waiting for updated provider usage."
                        "nothingToReset"->"No usage window needs a reset."
                        "noCredit"->"No banked reset is available."
                        else->"Reset outcome unknown. Retry this same request after checking Usage."
                    })
                    if(result.optString("outcome") in listOf("reset","alreadyRedeemed","nothingToReset","noCredit")) prefs.edit().remove(identity).apply()
                    refreshUsage()
                }
            } catch(_:Exception) {if(attempt==epoch) mutable.value=mutable.value.copy(delivery="Reset could not be confirmed. Retrying uses the same request ID.")}
        }
    }
    fun loadDetails() {
        val current = connection ?: return; val key = mutable.value.activeKey ?: return; val attempt = epoch
        viewModelScope.launch {
            try { val details = BridgeCodec.details(call(current, "/api/sessions/$key/details")); if (attempt == epoch && mutable.value.activeKey == key) mutable.value = mutable.value.copy(details = details) }
            catch (_: Exception) { }
        }
    }
    private suspend fun refresh(): Boolean {
        val current = connection ?: return false
        val attempt = epoch
        val filter = searchEpoch
        return try {
            val page = BridgeCodec.snapshot(call(current, listPath()))
            val previous=mutable.value.snapshot
            val snapshot=if(previous!=null && previous.sessions.size>50) page.copy(sessions=(page.sessions+previous.sessions).distinctBy {it.key},nextCursor=previous.nextCursor) else page
            if (attempt != epoch || filter != searchEpoch) return false
            BridgeNotifications.presence(getApplication(),snapshot.computer.id,snapshot.computer.name,true)
            if(pendingRemember) {
                saved[snapshot.computer.id]=SavedComputer(snapshot.computer.id,snapshot.computer.name,pendingLink,saved[snapshot.computer.id]?.addresses.orEmpty())
                prefs.edit().putString("selectedComputer",snapshot.computer.id).apply()
            }
            val profiles=mutable.value.computers.filterNot {it.id==snapshot.computer.id}+ComputerProfile(snapshot.computer.id,snapshot.computer.name,"online")
            mutable.value = mutable.value.copy(computers=profiles,selectedComputer=snapshot.computer.id,snapshot = snapshot, online = true, connecting = false, error = null, keyRejected = false,
                activeSession = snapshot.sessions.find { it.key == mutable.value.activeKey } ?: mutable.value.activeSession)
            true
        } catch (cancel: CancellationException) { throw cancel }
        catch (error: Exception) {
            if(error !is BridgeHttpError && attempt==epoch) mutable.value.selectedComputer?.let(saved::get)?.let {old->
                val link=relocate(old.id,old.link,old.addresses,deviceId)
                if(link!=null && attempt==epoch) {
                    connection=BridgeCodec.connection(link);pendingLink=link;saved[old.id]=old.copy(link=link);runCatching {saveProfiles()}
                    return refresh()
                }
            }
            if(attempt==epoch) mutable.value.selectedComputer?.let {profileStatus(it,if(error is BridgeHttpError && error.status==401) "pair_again" else "offline")}
            if (attempt == epoch) mutable.value = mutable.value.copy(online = false, connecting = false,
                keyRejected = error is BridgeHttpError && error.status == 401,
                error = if (error is BridgeHttpError) error.message else "Can’t reach this Mac. Check that it is awake and on the same Wi-Fi, or that Tailscale is on.")
            false
        }
    }
    /** `at` opens the chat at that message instead of the newest one. */
    fun select(key: String?, at:Long?=null) {
        activeEpoch++
        mutable.value = mutable.value.copy(activeKey = key, history = null, messages = emptyList(), steps = emptyList(), focus = at, changes = null, nextBefore = null,
            historyError = null, delivery = null, loadingHistory = key != null, details = null, viewingEarlier = false, hasNewer = false,
            activeSession = mutable.value.snapshot?.sessions?.find { it.key == key })
        if (key != null) viewModelScope.launch {
            // A chat opened from search, the inbox or an alert may not be in the loaded list.
            if(mutable.value.activeSession==null) {
                val current=connection;val found=try {BridgeCodec.session(call(current!!,"/api/sessions/$key"))} catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {null}
                if(mutable.value.activeKey==key) {if(found==null) {select(null);mutable.value=mutable.value.copy(inboxNote="That chat could not be opened.");return@launch};mutable.value=mutable.value.copy(activeSession=found)}
            }
            refreshHistory()
        }
        mutable.value.share?.takeIf {key!=null}?.let {shared->
            mutable.value=mutable.value.copy(share=null)
            if(shared.text.isNotBlank()) draft(listOf(draftFor(key!!),shared.text).filter(String::isNotBlank).joinToString("\n"))
            attach(shared.files)
        }
    }
    private suspend fun refreshHistory(before: Long? = null) {
        val current = connection ?: return
        val key = mutable.value.activeKey ?: return
        if (!mutable.value.online) return
        val attempt = epoch; val selection = activeEpoch
        try {
            val jump=mutable.value.focus?.takeIf {mutable.value.history==null}
            val suffix = if(jump!=null) "?limit=50&around=$jump" else if (before == null) "?limit=50" else "?limit=50&before=$before"
            val history = BridgeCodec.history(call(current, "/api/sessions/$key/messages$suffix"))
            if (attempt != epoch || selection != activeEpoch) return
            val old = mutable.value
            val reset = old.history != null && old.history.streamId != history.streamId
            val base = if (reset) emptyList() else old.messages
            val combined = (base + history.messages).associateBy { it.id }.values.sortedBy { it.sequence }
            val steps=((if(before!=null) history.steps+old.steps else old.steps+history.steps).takeUnless {reset} ?: history.steps).associateBy {it.id}+history.steps.associateBy {it.id}
            val merged = when { before != null -> BridgeCodec.window(combined,true)
                old.viewingEarlier && !reset -> base.map { message -> history.messages.find { it.id == message.id } ?: message }
                else -> BridgeCodec.window(combined,false) }
            mutable.value = old.copy(messages = merged, steps = steps.values.toList(), viewingEarlier = old.viewingEarlier || jump!=null, history = if (before == null || reset) history else old.history,
                nextBefore = when { reset || before != null || old.messages.isEmpty() -> history.nextBefore; !old.viewingEarlier && combined.size>merged.size -> merged.firstOrNull()?.sequence; else -> old.nextBefore },
                hasNewer = (old.viewingEarlier || jump!=null) && (history.messages.lastOrNull()?.sequence ?: 0) > (merged.lastOrNull()?.sequence ?: 0),
                historyError = null, loadingHistory = false)
        } catch (cancel: CancellationException) { throw cancel }
        catch (error: Exception) {
            if (attempt == epoch && selection == activeEpoch) mutable.value = mutable.value.copy(loadingHistory = false,
                historyError = if (error is BridgeHttpError) error.message else "Connection interrupted. Reconnecting…",
                online = if (error is BridgeHttpError && error.status != 401) mutable.value.online else false)
        }
    }
    fun older() { mutable.value.nextBefore?.let { before -> mutable.value = mutable.value.copy(viewingEarlier = true); viewModelScope.launch { refreshHistory(before) } } }
    fun latest() { mutable.value = mutable.value.copy(focus = null, messages = emptyList(), nextBefore = null, viewingEarlier = false, hasNewer = false); viewModelScope.launch { refreshHistory() } }
    fun markRead(sequence: Long) {
        val key = mutable.value.activeKey ?: return; val current = connection ?: return
        viewModelScope.launch { try { call(current, "/api/sessions/$key/read", BridgeCodec.read(sequence)) } catch (_: Exception) { } }
    }
    private fun saveFiles() {
        val scopes=org.json.JSONObject()
        mutable.value.files.forEach {(scope,files)->val rows=org.json.JSONArray();files.forEach {file->rows.put(org.json.JSONObject().put("id",file.id).put("name",file.name).put("size",file.size).put("status",file.status))};scopes.put(scope,rows)}
        runCatching {vault.put("files",scopes.toString())}
    }
    fun filesFor(key:String):List<DraftFile> = mutable.value.files["${mutable.value.selectedComputer}:$key"].orEmpty()
    /** One after another, and always into the chat that was open when they were picked. */
    fun attach(uris:List<android.net.Uri>) {
        val current=connection ?: return;val key=mutable.value.activeKey ?: return;val host=mutable.value.selectedComputer ?: return
        val scope="$host:$key";val attempt=epoch
        viewModelScope.launch {for(uri in uris) {
            if(attempt!=epoch) return@launch
            if(mutable.value.files[scope].orEmpty().size>=10) {mutable.value=mutable.value.copy(delivery="You can attach up to 10 files.");return@launch}
            try {
                val file=withContext(Dispatchers.IO) {
                    val resolver=getApplication<Application>().contentResolver
                    val name=resolver.query(uri,arrayOf(android.provider.OpenableColumns.DISPLAY_NAME),null,null,null)?.use {if(it.moveToFirst()) it.getString(0) else null} ?: "Attachment"
                    val id=UUID.randomUUID().toString();val cache=java.io.File(getApplication<Application>().cacheDir,"upload-$id")
                    try {
                        resolver.openInputStream(uri)!!.use {input->cache.outputStream().use {output->
                            val buffer=ByteArray(65536);var size=0L
                            while(true) {val count=input.read(buffer);if(count<0) break;size+=count;require(size<=100*1024*1024) {"Files must be 100 MB or smaller."};output.write(buffer,0,count)}
                        }}
                        DraftFile(id,name,cache.absolutePath,cache.length())
                    } catch(error:Exception) {cache.delete();throw error}
                }
                if(attempt!=epoch) {java.io.File(file.path).delete();return@launch}
                mutable.value=mutable.value.copy(files=mutable.value.files+(scope to (mutable.value.files[scope].orEmpty()+file)))
                saveFiles()
                uploadFile(current,key,scope,file,attempt)
            } catch(error:Exception) {if(attempt==epoch) mutable.value=mutable.value.copy(delivery=error.message ?: "Could not open this file.")}
        }}
    }
    fun notice(text:String) {mutable.value=mutable.value.copy(delivery=text)}
    /** An empty file for the camera app to fill. Photos already copied for upload are cleared first. */
    suspend fun cameraFile(name:String):android.net.Uri=withContext(Dispatchers.IO) {
        val app=getApplication<Application>();val folder=java.io.File(app.cacheDir,"camera");folder.deleteRecursively();folder.mkdirs()
        androidx.core.content.FileProvider.getUriForFile(app,app.packageName+".files",java.io.File(folder,name))
    }
    private suspend fun uploadFile(current:BridgeConnection,key:String,scope:String,file:DraftFile,attempt:Int) {
        fun update(status:String,progress:Float) {
            val rows=mutable.value.files[scope].orEmpty()
            if(rows.none {it.id==file.id}) return
            mutable.value=mutable.value.copy(files=mutable.value.files+(scope to rows.map {if(it.id==file.id) it.copy(status=status,progress=progress) else it}))
            if(status!="uploading") saveFiles()
        }
        fun retained() {check(mutable.value.computers.any {it.id==scope.substringBefore(":")}) {"Computer removed"}}
        update("uploading",file.progress)
        try {
            retained()
            val digest=withContext(Dispatchers.IO) {
                val sha=java.security.MessageDigest.getInstance("SHA-256");java.io.File(file.path).inputStream().use {input->val buffer=ByteArray(65536);while(true) {val count=input.read(buffer);if(count<0) break;sha.update(buffer,0,count)}}
                sha.digest().joinToString("") {"%02x".format(it)}
            }
            val base="/api/sessions/$key/attachments"
            val create=org.json.JSONObject().put("id",file.id).put("name",file.name.take(255)).put("size",file.size).put("sha256",digest)
            retained()
            var offset=org.json.JSONObject(call(current,base,create.toString())).getLong("offset")
            val input=withContext(Dispatchers.IO) {java.io.RandomAccessFile(file.path,"r")}
            try {
                while(offset<file.size) {
                    retained()
                    val bytes=withContext(Dispatchers.IO) {input.seek(offset);ByteArray(minOf(256*1024L,file.size-offset).toInt()).also {input.readFully(it)}}
                    val body=org.json.JSONObject().put("offset",offset).put("data",Base64.encodeToString(bytes,Base64.NO_WRAP)).toString()
                    offset=org.json.JSONObject(call(current,"$base/${file.id}/chunk",body)).getLong("offset")
                    update("uploading",if(file.size==0L) 1f else offset.toFloat()/file.size)
                }
            } finally {withContext(Dispatchers.IO) {input.close()}}
            retained()
            call(current,"$base/${file.id}/finish","{}")
            update("ready",1f)
        } catch(cancel:CancellationException) {throw cancel}
        catch(_:Exception) {update("failed",0f)}
    }
    fun retryFile(id:String) {
        val current=connection ?: return;val key=mutable.value.activeKey ?: return;val scope="${mutable.value.selectedComputer}:$key";val file=mutable.value.files[scope]?.find {it.id==id} ?: return;if(file.status!="failed") return;val attempt=epoch
        viewModelScope.launch {uploadFile(current,key,scope,file,attempt)}
    }
    fun removeFile(id:String) {
        val key=mutable.value.activeKey ?: return;val scope="${mutable.value.selectedComputer}:$key";val file=mutable.value.files[scope]?.find {it.id==id} ?: return
        mutable.value=mutable.value.copy(files=mutable.value.files+(scope to mutable.value.files[scope].orEmpty().filterNot {it.id==id}))
        java.io.File(file.path).delete();saveFiles()
        connection?.let {current->viewModelScope.launch {runCatching {call(current,"/api/sessions/$key/attachments/$id/remove","{}")}}}
    }
    fun draftFor(key:String):String = mutable.value.drafts["${mutable.value.selectedComputer}:$key"].orEmpty()
    private fun saveDrafts() {draftJob?.cancel();draftJob=viewModelScope.launch {delay(300);withContext(Dispatchers.IO) {runCatching {vault.put("drafts",org.json.JSONObject(mutable.value.drafts).toString())}}}}
    fun draft(text:String) {
        val key=mutable.value.activeKey ?: return;val scope="${mutable.value.selectedComputer}:$key"
        mutable.value=mutable.value.copy(drafts=mutable.value.drafts+(scope to text.take(8000)));saveDrafts()
    }
    private val images=object:android.util.LruCache<String,android.graphics.Bitmap>(32*1024*1024) {override fun sizeOf(key:String,value:android.graphics.Bitmap)=value.byteCount}
    suspend fun image(path:String):android.graphics.Bitmap? {
        val key=mutable.value.activeKey ?: return null;val current=connection ?: return null
        return images.get(key+path) ?: try {requestImage(current,"/api/sessions/$key/image?path="+URLEncoder.encode(path,"UTF-8"),deviceId)?.also {images.put(key+path,it)}}
            catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {null}
    }
    fun loadChanges() {
        val current=connection ?: return;val key=mutable.value.activeKey ?: return
        viewModelScope.launch {
            val next=try {BridgeCodec.changes(call(current,"/api/sessions/$key/changes"))} catch(cancel:CancellationException) {throw cancel}
                catch(error:Exception) {ProjectChanges(false,(error as? BridgeHttpError)?.message ?: "Couldn’t load the changed files. Check the connection.")}
            if(mutable.value.activeKey==key) mutable.value=mutable.value.copy(changes=next)
        }
    }
    fun choose(key:String,choice:ModelChoice) {mutable.value=mutable.value.copy(choices=mutable.value.choices+(key to choice))}
    fun loadLaunch() {
        val current=connection ?: return
        mutable.value=mutable.value.copy(launch=null,startNote=null)
        viewModelScope.launch {
            try {mutable.value=mutable.value.copy(launch=BridgeCodec.launchOptions(call(current,"/api/launch")))}
            catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {mutable.value=mutable.value.copy(startNote="Couldn’t ask the Mac what it can start. Check the connection.")}
        }
    }
    /** Asking again with the same choices reuses the same ID, so the Mac never starts the chat twice. */
    private var launchCommand=Pair(emptyList<String>(),"")
    fun start(provider:String,project:String,text:String,model:String,effort:String,done:()->Unit) {
        val current=connection ?: return;if(mutable.value.starting) return
        val asked=listOf(provider,project,text.trim(),model,effort)
        if(launchCommand.first!=asked) launchCommand=asked to UUID.randomUUID().toString()
        mutable.value=mutable.value.copy(starting=true,startNote=null)
        viewModelScope.launch {
            val note=try {
                val receipt=BridgeCodec.receipt(call(current,"/api/launch",BridgeCodec.launch(provider,project,text,model,effort,launchCommand.second)))
                if(receipt.status!="unknown") launchCommand=Pair(emptyList(),"")
                if(receipt.status=="started") {refresh();receipt.sessionKey?.let(::select);done();null} else receipt.message ?: receipt.displayText
            } catch(cancel:CancellationException) {throw cancel}
            catch(error:Exception) {(error as? BridgeHttpError)?.message ?: "No answer from the Mac. Press Start again; it will not start twice."}
            mutable.value=mutable.value.copy(starting=false,startNote=note)
        }
    }
    fun stop(key:String) {
        val current=connection ?: return
        viewModelScope.launch {
            val note=try {call(current,"/api/sessions/$key/stop","{}");"Stopped."} catch(cancel:CancellationException) {throw cancel}
                catch(error:Exception) {(error as? BridgeHttpError)?.message ?: "Couldn’t confirm that it stopped. Check the connection."}
            if(mutable.value.activeKey==key) mutable.value=mutable.value.copy(delivery=note)
            refresh();refreshHistory()
        }
    }
    fun groupByProject(on:Boolean) {prefs.edit().putBoolean("byProject",on).apply();mutable.value=mutable.value.copy(byProject=on)}
    /** shortcut: saved prompts live on this device; move them to the Mac if they should follow the user to an iPad. */
    fun setPrompts(prompts:List<String>) {prefs.edit().putString("prompts",org.json.JSONArray(prompts).toString()).apply();mutable.value=mutable.value.copy(prompts=prompts)}
    fun share(draft:SharedDraft?) {mutable.value=mutable.value.copy(share=draft)}
    fun hide(key: String) {
        val hidden = mutable.value.hidden + "${mutable.value.snapshot?.computer?.id}:$key"
        prefs.edit().putStringSet("hidden", hidden).apply(); mutable.value = mutable.value.copy(hidden = hidden)
        connection?.let { current -> viewModelScope.launch { try { call(current, "/api/sessions/$key/visibility", BridgeCodec.visibility(true)) } catch (_: Exception) { } } }
    }
    fun restore() {
        val current = connection ?: return
        viewModelScope.launch {
            try { call(current, "/api/visibility/restore", "{}"); prefs.edit().remove("hidden").apply(); mutable.value = mutable.value.copy(hidden = emptySet()); refresh() }
            catch (_: Exception) { mutable.value = mutable.value.copy(error = "Could not restore hidden conversations. Check the connection.") }
        }
    }
    fun acknowledgeUncertain() {
        val key = "${mutable.value.snapshot?.computer?.id}:${mutable.value.activeKey}"
        val next = mutable.value.uncertainKeys - key
        prefs.edit().putStringSet("uncertain", next).apply()
        mutable.value = mutable.value.copy(uncertainKeys = next, delivery = null)
    }
    fun send() {
        val current = connection ?: return
        val key = mutable.value.activeKey ?: return
        val files=filesFor(key)
        if(files.any {it.status!="ready"}) return
        val text = draftFor(key).ifBlank {if(files.isNotEmpty()) "Please review the attached files." else ""}
        if (text.isBlank() || text.length > 8000 || mutable.value.sending || !mutable.value.online || "${mutable.value.snapshot?.computer?.id}:$key" in mutable.value.uncertainKeys) return
        submit(current, key, "/api/sessions/$key/messages", BridgeCodec.attachmentCommand(text, UUID.randomUUID().toString(),files.map {it.id},mutable.value.choices[key]))
    }
    private fun submit(current: BridgeConnection, key: String, path: String, body: String) {
        val attempt = epoch
        val identity = "${mutable.value.snapshot?.computer?.id}:$key"
        mutable.value = mutable.value.copy(sending = true, delivery = "Submitting…")
        viewModelScope.launch {
            var outcome = "unknown"
            val delivery = try { val receipt = BridgeCodec.receipt(call(current, path, body)); outcome = receipt.status; receipt.displayText }
                catch (error: Exception) { if (error is BridgeHttpError && error.status < 500) { outcome = "rejected"; error.message ?: "Request rejected." }
                    else "Delivery is uncertain. Check this chat on your Mac before sending again." }
            if (attempt != epoch) return@launch
            val uncertain = if (outcome == "unknown") mutable.value.uncertainKeys + identity else mutable.value.uncertainKeys
            prefs.edit().putStringSet("uncertain", uncertain).apply()
            mutable.value = mutable.value.copy(sending = false,
                delivery = if (mutable.value.activeKey == key) delivery else mutable.value.delivery,
                drafts = if (outcome in setOf("queued", "sent_to_inbox")) mutable.value.drafts - identity else mutable.value.drafts,
                uncertainKeys = uncertain)
            if(outcome in setOf("queued","sent_to_inbox")) {
                mutable.value.files[identity]?.forEach {java.io.File(it.path).delete()}
                mutable.value=mutable.value.copy(files=mutable.value.files-identity)
                saveFiles();saveDrafts()
            }
            refreshHistory()
        }
    }
}
