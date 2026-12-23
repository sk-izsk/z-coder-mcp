package com.izsk.zcoder

import android.Manifest
import android.app.*
import android.content.*
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.RemoteInput
import androidx.core.content.ContextCompat
import androidx.work.*
import com.izsk.zcoder.shared.*
import java.util.UUID
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.*
import org.json.JSONObject

/** Opportunistic LAN notifications. WorkManager is deferred by Android; push has a separate adapter. */
internal object BridgeNotifications {
    fun schedule(context:Context) {
        val manager=context.getSystemService(NotificationManager::class.java)
        manager.deleteNotificationChannel("questions") // Before 0.4. A channel cannot be made louder once it exists.
        manager.createNotificationChannel(NotificationChannel("needs_you","Questions and permissions",NotificationManager.IMPORTANCE_HIGH))
        listOf("messages" to "Chats","usage" to "Usage and resets","connection" to "Computer connection").forEach {(id,name)->
            manager.createNotificationChannel(NotificationChannel(id,name,NotificationManager.IMPORTANCE_DEFAULT))
        }
        WorkManager.getInstance(context).enqueueUniquePeriodicWork("bridge-check",ExistingPeriodicWorkPolicy.KEEP,
            PeriodicWorkRequestBuilder<BridgeCheckWorker>(15,TimeUnit.MINUTES).setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build())
    }
    private fun pending(context:Context,computer:String,key:String?,request:String?=null,choice:String?=null,reply:Boolean=false):PendingIntent {
        val intent=Intent(context,if(choice!=null || reply) BridgeReplyReceiver::class.java else MainActivity::class.java)
            .putExtra("computer",computer).putExtra("session",key).putExtra("request",request).putExtra("choice",choice)
        val flags=PendingIntent.FLAG_UPDATE_CURRENT or if(reply) PendingIntent.FLAG_MUTABLE else PendingIntent.FLAG_IMMUTABLE
        val code=(computer+key+request+choice+reply).hashCode()
        return if(choice!=null || reply) PendingIntent.getBroadcast(context,code,intent,flags) else PendingIntent.getActivity(context,code,intent,flags)
    }
    @Synchronized fun allowed(context:Context):Boolean = Build.VERSION.SDK_INT<33 || ContextCompat.checkSelfPermission(context,Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED
    fun presence(context:Context,computer:String,name:String,online:Boolean,pairAgain:Boolean=false) {
        if(computer.isEmpty()) return
        val prefs=context.getSharedPreferences("bridge_presence",Context.MODE_PRIVATE)
        val now=System.currentTimeMillis();val previous=prefs.getString(computer,null)
        if(online) {prefs.edit().putString(computer,"online").putLong("last:$computer",now).putInt("miss:$computer",0).apply();return}
        val misses=prefs.getInt("miss:$computer",0)+1
        prefs.edit().putInt("miss:$computer",misses).apply()
        val state=if(pairAgain) "pair_again" else "offline"
        if(previous==state || previous==null || (!pairAgain && (misses<3 || now-prefs.getLong("last:$computer",now)<45000))) return
        if(!allowed(context)) return
        val note=NotificationCompat.Builder(context,"connection").setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(name).setContentText(if(pairAgain) "Pair again. This phone is no longer trusted." else "Offline. Waiting to reconnect.")
            .setContentIntent(pending(context,computer,null)).setAutoCancel(true).build()
        context.getSystemService(NotificationManager::class.java).notify((computer+":connection").hashCode(),note)
        prefs.edit().putString(computer,state).apply()
    }
    fun initialUsage(context:Context,computer:String,usage:UsageSnapshot) {
        if(computer.isEmpty() || !allowed(context)) return
        val prefs=context.getSharedPreferences("bridge_usage_announcements",Context.MODE_PRIVATE)
        for(account in usage.accounts) {
            if(account.stale) continue
            val count=account.resets?.availableCount ?: continue
            val identity=computer+":"+(account.accountBinding ?: account.provider+account.label)
            if(prefs.getBoolean(identity,false)) continue
            if(count>0) {
                val note=NotificationCompat.Builder(context,"usage").setSmallIcon(R.drawable.ic_notification)
                    .setContentTitle(account.label+": saved resets").setContentText("$count saved resets available. See Usage.")
                    .setContentIntent(pending(context,computer,"@usage")).setOnlyAlertOnce(true).setAutoCancel(true).build()
                context.getSystemService(NotificationManager::class.java).notify((identity+":initial-resets").hashCode(),note)
            }
            prefs.edit().putBoolean(identity,true).apply()
        }
    }
    private fun channel(kind:String)=when(kind) {"question","approval"->"needs_you";"message","finished","failed"->"messages";else->"usage"}
    private fun reply(context:Context,label:String,target:PendingIntent)=NotificationCompat.Action.Builder(R.drawable.ic_send,label,target)
        .addRemoteInput(RemoteInput.Builder("text").setLabel(label).build()).setAuthenticationRequired(true).build()
    /** The lock screen shows only the generic line unless the user lets Android show private content. */
    private fun note(context:Context,computer:String,kind:String,key:String?):NotificationCompat.Builder {
        fun base()=NotificationCompat.Builder(context,channel(kind)).setSmallIcon(R.drawable.ic_notification).setContentTitle("Z Coder").setContentText(BridgeCodec.alertText(kind))
        return base().setVisibility(NotificationCompat.VISIBILITY_PRIVATE).setPublicVersion(base().build())
            .setContentIntent(pending(context,computer,if(channel(kind)=="usage") "@usage" else key)).setAutoCancel(true).setOnlyAlertOnce(true)
    }
    private fun show(context:Context,computer:String,kind:String,key:String?,sequence:Long,builder:NotificationCompat.Builder)=
        context.getSystemService(NotificationManager::class.java).notify(if(channel(kind)=="messages" && key!=null) (computer+":message:"+key).hashCode() else (computer+":"+sequence).hashCode(),builder.build())
    /** For a push that arrived while the Mac itself cannot be reached. */
    fun generic(context:Context,computer:String,kind:String,key:String?,sequence:Long)=show(context,computer,kind,key,sequence,note(context,computer,kind,key))
    suspend fun poll(context:Context,connection:BridgeConnection,computer:String,device:String) {
        if(computer.isEmpty()) return
        val prefs=context.getSharedPreferences("bridge_events",Context.MODE_PRIVATE)
        val cursorKey="cursor:$computer"
        val suffix=if(prefs.contains(cursorKey)) "?after=${prefs.getLong(cursorKey,0)}" else ""
        val data=JSONObject(request(connection,"/api/events$suffix",deviceId=device))
        val events=data.getJSONArray("events")
        if(events.length()>0 && !allowed(context)) return // Preserve pending events until permission exists.
        for(i in 0 until events.length()) {
            val event=events.getJSONObject(i);val kind=event.getString("kind");val key=event.optString("sessionKey").takeIf {it.isNotEmpty()}
            val builder=note(context,computer,kind,key).setContentTitle(event.optString("title","Z Coder")).setContentText(event.optString("body"))
            if(channel(kind)=="messages" && key!=null) builder.addAction(reply(context,"Reply",pending(context,computer,key,reply=true)))
            if(channel(kind)=="needs_you" && key!=null) runCatching {
                val open=BridgeCodec.inbox(request(connection,"/api/inbox",deviceId=device)).waiting.firstOrNull {it.id==event.optString("requestId") && it.canResolve}
                val question=open?.questions?.singleOrNull()
                if(open!=null && question!=null && !question.multiSelect) {
                    val approval=open.approval;val text=approval?.let {listOf(it.note,it.command,it.riskLabel).filter(String::isNotBlank).joinToString("\n")} ?: question.text
                    builder.setContentText(text).setStyle(NotificationCompat.BigTextStyle().bigText(text))
                    // A high-risk permission is only given after opening it and reading the whole request.
                    val choices=question.options.filter {approval?.risk!="high" || it!="Allow once"}.take(if(open.allowText) 2 else 3)
                    choices.forEach {choice->builder.addAction(NotificationCompat.Action.Builder(0,choice,pending(context,computer,key,open.id,choice)).setAuthenticationRequired(true).build())}
                    if(open.allowText) builder.addAction(reply(context,"Answer",pending(context,computer,key,open.id,reply=true)))
                }
            }
            show(context,computer,kind,key,event.getLong("sequence"),builder)
        }
        prefs.edit().putLong(cursorKey,data.getLong("cursor")).apply()
    }
}

/** Fetches events from every paired Mac, or one. Returns the Macs that could not be reached. */
internal suspend fun checkEvents(context:Context,only:String?=null):List<SavedComputer> {
    val device=context.getSharedPreferences("bridge_ui",Context.MODE_PRIVATE).getString("device","default")!!
    return SavedComputer.all(ConnectionVault(context)).filter {only==null || it.id==only}.filterNot {computer->
        suspend fun check(link:String) {
            val connection=BridgeCodec.connection(link)
            BridgeNotifications.poll(context,connection,computer.id,device);BridgePush.register(context,connection,device);HomeWidget.fetch(context,connection,device)
        }
        try {
            try {check(computer.link)} catch(cancel:CancellationException) {throw cancel}
            catch(error:Exception) {check(relocate(computer.id,computer.link,computer.addresses,device) ?: throw error)}
            true
        } catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {false}
    }
}

class BridgeCheckWorker(context:Context,params:WorkerParameters):CoroutineWorker(context,params) {
    override suspend fun doWork():Result {
        val missing=runCatching {checkEvents(applicationContext)}.getOrElse {if(it is CancellationException) throw it;return Result.failure()}.map {it.id}
        SavedComputer.all(ConnectionVault(applicationContext)).forEach {BridgeNotifications.presence(applicationContext,it.id,it.name,it.id !in missing)}
        return Result.success()
    }
}

class BridgeReplyReceiver:BroadcastReceiver() {
    override fun onReceive(context:Context,intent:Intent) {
        val pending=goAsync()
        CoroutineScope(SupervisorJob()+Dispatchers.IO).launch {
            try {
                val computer=intent.getStringExtra("computer") ?: return@launch
                val key=intent.getStringExtra("session") ?: return@launch
                val saved=SavedComputer.all(ConnectionVault(context)).firstOrNull {it.id==computer} ?: return@launch
                val device=context.getSharedPreferences("bridge_ui",Context.MODE_PRIVATE).getString("device","default")!!
                // Settle the address with a read first, so the reply itself is sent exactly once.
                val here=runCatching {request(BridgeCodec.connection(saved.link),"/api/health",deviceId=device,connectMillis=3000)}.isSuccess
                val connection=BridgeCodec.connection(if(here) saved.link else relocate(saved.id,saved.link,saved.addresses,device) ?: saved.link)
                val choice=intent.getStringExtra("choice")
                val requestId=intent.getStringExtra("request")
                val path:String;val body:String
                if(choice!=null && requestId!=null) {
                    val history=BridgeCodec.history(request(connection,"/api/sessions/$key/messages?limit=1",deviceId=device))
                    val question=history.questions.firstOrNull {it.id==requestId && it.canResolve && it.state=="pending"} ?: return@launch
                    if(question.questions.size!=1 || question.questions[0].multiSelect || choice !in question.questions[0].options || question.approval?.risk=="high" && choice!="Deny") return@launch
                    path="/api/sessions/$key/questions/$requestId/answer";body=BridgeCodec.answer(mapOf(question.questions[0].text to listOf(choice)))
                } else {
                    val text=RemoteInput.getResultsFromIntent(intent)?.getCharSequence("text")?.toString() ?: return@launch
                    if(text.isBlank() || text.length>8000) return@launch
                    if(requestId!=null) {
                        val question=BridgeCodec.history(request(connection,"/api/sessions/$key/messages?limit=1",deviceId=device)).questions.firstOrNull {it.id==requestId && it.allowText}?.questions?.singleOrNull() ?: return@launch
                        path="/api/sessions/$key/questions/$requestId/answer";body=BridgeCodec.answer(emptyMap(),mapOf(question.text to text.take(4000)))
                    } else {path="/api/sessions/$key/messages";body=BridgeCodec.command(text,UUID.randomUUID().toString())}
                }
                val receipt=BridgeCodec.receipt(request(connection,path,body,device))
                val note=NotificationCompat.Builder(context,"messages").setSmallIcon(R.drawable.ic_notification)
                    .setContentTitle("Z Coder").setContentText(receipt.displayText).setAutoCancel(true).build()
                if(BridgeNotifications.allowed(context)) context.getSystemService(NotificationManager::class.java).notify((computer+key+"receipt").hashCode(),note)
            } catch(_:Exception) {
                // Never retry an uncertain send, and never silently replace it with a second command.
                if(BridgeNotifications.allowed(context)) context.getSystemService(NotificationManager::class.java).notify(9821,
                    NotificationCompat.Builder(context,"messages").setSmallIcon(android.R.drawable.ic_dialog_alert).setContentTitle("Check your reply")
                        .setContentText("Delivery is uncertain. Open the chat before sending again.").setContentIntent(PendingIntent.getActivity(context,9821,Intent(context,MainActivity::class.java),PendingIntent.FLAG_IMMUTABLE)).build())
            } finally {pending.finish()}
        }
    }
}

/** Firebase is set up from the user's own project, whose public settings come from their Mac. */
internal object BridgePush {
    fun start(context:Context):Boolean {
        if(com.google.firebase.FirebaseApp.getApps(context).isNotEmpty()) return true
        val saved=context.getSharedPreferences("bridge_push",Context.MODE_PRIVATE).getString("firebase",null) ?: return false
        val options=runCatching {JSONObject(saved).let {com.google.firebase.FirebaseOptions.Builder().setProjectId(it.getString("projectId")).setApplicationId(it.getString("applicationId"))
            .setApiKey(it.getString("apiKey")).setGcmSenderId(it.getString("senderId")).build()}}.getOrNull() ?: return false
        com.google.firebase.FirebaseApp.initializeApp(context,options);return true
    }
    /** Returns what to tell the user about background alerts from this Mac. */
    suspend fun register(context:Context,connection:BridgeConnection,device:String):String = try {
        val android=JSONObject(request(connection,"/api/push/config",deviceId=device)).getJSONObject("android")
        if(!android.optBoolean("configured")) "In the background, Android checks for alerts about every 15 minutes. For instant alerts, set up push on the Mac."
        else {
            context.getSharedPreferences("bridge_push",Context.MODE_PRIVATE).edit().putString("firebase",android.getJSONObject("firebase").toString()).apply()
            start(context)
            val token=suspendCancellableCoroutine<String> {next->
                com.google.firebase.messaging.FirebaseMessaging.getInstance().token.addOnSuccessListener {if(next.isActive) next.resumeWith(Result.success(it))}.addOnFailureListener {if(next.isActive) next.resumeWith(Result.failure(it))}
            }
            request(connection,"/api/push/register",JSONObject().put("platform","android").put("token",token).toString(),device);"Instant alerts are on."
        }
    } catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {"Instant alerts could not be set up. Z Coder tries again the next time it connects."}
}

/** A push can start the app without its screens, so Firebase has to be ready here. */
class ZCoderApplication:Application() {override fun onCreate() {super.onCreate();BridgePush.start(this)}}

class BridgePushService:com.google.firebase.messaging.FirebaseMessagingService() {
    override fun onMessageReceived(message:com.google.firebase.messaging.RemoteMessage) {
        val computer=message.data["computer"] ?: return
        if(!BridgeNotifications.allowed(this)) return
        // The push says only what kind of thing happened. Fetch the rest from the Mac; without it, show the generic line.
        val reached=runBlocking {withTimeoutOrNull(8000) {runCatching {checkEvents(this@BridgePushService,computer).isEmpty()}.getOrDefault(false)}}
        if(reached!=true) BridgeNotifications.generic(this,computer,message.data["kind"].orEmpty(),message.data["session"]?.takeIf {it.isNotEmpty()},message.data["sequence"]?.toLongOrNull() ?: 0)
    }
}
