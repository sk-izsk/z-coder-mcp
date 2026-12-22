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
        listOf("messages" to "Chat messages","questions" to "Questions needing an answer","usage" to "Usage and resets","connection" to "Computer connection").forEach {(id,name)->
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
            .setContentTitle(name).setContentText(if(pairAgain) "Pair again · device trust expired or was revoked" else "Computer offline · waiting to reconnect")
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
                    .setContentTitle(account.label+" · saved resets").setContentText("$count banked resets reported. Review them in Usage.")
                    .setContentIntent(pending(context,computer,"@usage")).setOnlyAlertOnce(true).setAutoCancel(true).build()
                context.getSystemService(NotificationManager::class.java).notify((identity+":initial-resets").hashCode(),note)
            }
            prefs.edit().putBoolean(identity,true).apply()
        }
    }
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
            val channel=when(kind) {"question","approval"->"questions";"message","finished","failed"->"messages";else->"usage"}
            val builder=NotificationCompat.Builder(context,channel).setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(event.optString("title","Z Coder")).setContentText(event.optString("body"))
                .setContentIntent(pending(context,computer,if(channel=="usage") "@usage" else key)).setAutoCancel(true).setOnlyAlertOnce(true)
            if(channel=="messages" && key!=null) {
                builder.addAction(NotificationCompat.Action.Builder(android.R.drawable.ic_menu_send,"Reply",pending(context,computer,key,reply=true))
                    .addRemoteInput(RemoteInput.Builder("text").setLabel("Reply to this chat").build()).setAuthenticationRequired(true).build())
            }
            if(kind=="question" && key!=null) {
                runCatching {
                    val history=BridgeCodec.history(request(connection,"/api/sessions/$key/messages?limit=1",deviceId=device))
                    val question=history.questions.firstOrNull {it.id==event.optString("requestId") && it.canResolve && it.state=="pending"}
                    if(question!=null && question.kind!="approval" && question.questions.size==1 && !question.questions[0].multiSelect) {
                        question.questions[0].options.take(3).forEach {choice->builder.addAction(NotificationCompat.Action.Builder(0,choice,pending(context,computer,key,question.id,choice)).setAuthenticationRequired(true).build())}
                    }
                }
            }
            context.getSystemService(NotificationManager::class.java).notify(if(channel=="messages" && key!=null) (computer+":message:"+key).hashCode() else (computer+":"+event.getLong("sequence")).hashCode(),builder.build())
        }
        prefs.edit().putLong(cursorKey,data.getLong("cursor")).apply()
    }
}

class BridgeCheckWorker(context:Context,params:WorkerParameters):CoroutineWorker(context,params) {
    override suspend fun doWork():Result {
        val context=applicationContext
        val computers=runCatching {SavedComputer.all(ConnectionVault(context))}.getOrElse {return Result.failure()}
        val device=context.getSharedPreferences("bridge_ui",Context.MODE_PRIVATE).getString("device","default")!!
        for(computer in computers) {
            suspend fun check(link:String) {BridgeNotifications.poll(context,BridgeCodec.connection(link),computer.id,device);BridgeNotifications.presence(context,computer.id,computer.name,true)}
            try {
                try {check(computer.link)} catch(cancel:CancellationException) {throw cancel}
                catch(error:Exception) {check(relocate(computer.id,computer.link,computer.addresses,device) ?: throw error)}
            } catch(cancel:CancellationException) {throw cancel} catch(_:Exception) {BridgeNotifications.presence(context,computer.id,computer.name,false)}
        }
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
                    if(question.questions.size!=1 || question.questions[0].multiSelect || choice !in question.questions[0].options) return@launch
                    path="/api/sessions/$key/questions/$requestId/answer";body=BridgeCodec.answer(mapOf(question.questions[0].text to listOf(choice)))
                } else {
                    val text=RemoteInput.getResultsFromIntent(intent)?.getCharSequence("text")?.toString() ?: return@launch
                    if(text.isBlank() || text.length>8000) return@launch
                    path="/api/sessions/$key/messages";body=BridgeCodec.command(text,UUID.randomUUID().toString())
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


class BridgePushService:com.google.firebase.messaging.FirebaseMessagingService() {
    override fun onNewToken(token:String) {
        getSharedPreferences("bridge_push",Context.MODE_PRIVATE).edit().putString("token",token).apply()
    }
    override fun onMessageReceived(message:com.google.firebase.messaging.RemoteMessage) {
        val computer=message.data["computer"] ?: return
        if(!BridgeNotifications.allowed(this)) return
        // Show immediately even when the VPN/computer cannot currently be reached; opening refreshes authenticated history.
        val intent=Intent(this,MainActivity::class.java).putExtra("computer",computer).putExtra("session",if(message.data["kind"]?.startsWith("usage")==true || message.data["kind"]=="reset_available") "@usage" else message.data["session"])
        val note=NotificationCompat.Builder(this,if(message.data["kind"]?.startsWith("usage")==true || message.data["kind"]=="reset_available") "usage" else "messages")
            .setSmallIcon(R.drawable.ic_notification).setContentTitle("Z Coder").setContentText("New activity on your computer").setOnlyAlertOnce(true)
            .setContentIntent(PendingIntent.getActivity(this,(computer+message.data["sequence"]).hashCode(),intent,PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)).setAutoCancel(true).build()
        getSystemService(NotificationManager::class.java).notify(if(message.data["kind"]=="message") (computer+":message:"+message.data["session"]).hashCode() else (computer+":"+message.data["sequence"]).hashCode(),note)
        WorkManager.getInstance(this).enqueue(OneTimeWorkRequestBuilder<BridgeCheckWorker>().setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build())
    }
}
