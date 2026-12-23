package com.izsk.zcoder

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import android.widget.RemoteViews
import com.izsk.zcoder.shared.*
import kotlinx.coroutines.*
import org.json.JSONObject

/** What needs you and how much is left. Refreshed by the open app, by each background check and by each push. */
class HomeWidget:AppWidgetProvider() {
    override fun onUpdate(context:Context,manager:AppWidgetManager,ids:IntArray)=draw(context)
    companion object {
        private fun prefs(context:Context)=context.getSharedPreferences("bridge_widget",Context.MODE_PRIVATE)
        private fun ids(context:Context)=AppWidgetManager.getInstance(context).getAppWidgetIds(ComponentName(context,HomeWidget::class.java))
        internal fun inbox(context:Context,inbox:BridgeInbox) {
            prefs(context).edit().putInt("waiting:"+inbox.computer.id,inbox.waiting.size).putString("first:"+inbox.computer.id,inbox.waiting.firstOrNull()?.title).apply();draw(context)
        }
        /** shortcut: with two Macs on different accounts this shows whichever reported last, split it when someone has that. */
        internal fun usage(context:Context,usage:UsageSnapshot) {
            val lines=usage.accounts.mapNotNull {account->account.windows.mapNotNull {it.remainingPercent}.minOrNull()?.let {(if(account.provider=="claude") "Claude" else "Codex")+": ${metric(it)}% left"}}
            prefs(context).edit().putString("usage",lines.joinToString("\n")).apply();draw(context)
        }
        internal suspend fun fetch(context:Context,connection:BridgeConnection,device:String) {
            if(ids(context).isEmpty()) return
            inbox(context,BridgeCodec.inbox(request(connection,"/api/inbox",deviceId=device)));usage(context,BridgeCodec.usage(request(connection,"/api/usage",deviceId=device)))
        }
        private fun draw(context:Context) {
            val ids=ids(context);if(ids.isEmpty()) return
            // Reads only Macs that are still paired, so a removed one disappears.
            val computers=SavedComputer.all(ConnectionVault(context)).map {it.id};val saved=prefs(context)
            val busiest=computers.firstOrNull {saved.getInt("waiting:$it",0)>0};val waiting=computers.sumOf {saved.getInt("waiting:$it",0)}
            val open=Intent(context,MainActivity::class.java).putExtra("computer",busiest ?: computers.firstOrNull()).putExtra("session","@inbox")
            val views=RemoteViews(context.packageName,R.layout.home_widget)
            views.setTextViewText(R.id.widget_title,when {computers.isEmpty()->"Connect your Mac";waiting==0->"Nothing needs you";waiting==1->"1 thing needs you";else->"$waiting things need you"})
            views.setTextViewText(R.id.widget_detail,busiest?.let {saved.getString("first:$it",null)}.orEmpty())
            views.setViewVisibility(R.id.widget_detail,if(waiting>0) android.view.View.VISIBLE else android.view.View.GONE)
            views.setViewVisibility(R.id.widget_dot,if(waiting>0) android.view.View.VISIBLE else android.view.View.GONE)
            views.setTextViewText(R.id.widget_usage,saved.getString("usage","").orEmpty())
            views.setOnClickPendingIntent(android.R.id.background,PendingIntent.getActivity(context,9822,open,PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
            AppWidgetManager.getInstance(context).updateAppWidget(ids,views)
        }
    }
}

/** Quick settings: send every question to this phone, or let the Mac decide. */
class AskHereTile:TileService() {
    private val scope=CoroutineScope(SupervisorJob()+Dispatchers.Main)
    private suspend fun each(change:String?):List<String> {
        val device=getSharedPreferences("bridge_ui",MODE_PRIVATE).getString("device","default")!!
        return withContext(Dispatchers.IO) {SavedComputer.all(ConnectionVault(this@AskHereTile)).map {computer->async {runCatching {
            suspend fun ask(link:String):String {
                val connection=BridgeCodec.connection(link)
                return if(change==null) BridgeCodec.inbox(request(connection,"/api/inbox",deviceId=device,connectMillis=3000)).presence.mode
                    else JSONObject(request(connection,"/api/presence",JSONObject().put("mode",change).toString(),device,3000)).getString("mode")
            }
            try {ask(computer.link)} catch(cancel:CancellationException) {throw cancel} catch(error:Exception) {ask(relocate(computer.id,computer.link,computer.addresses,device) ?: throw error)}
        }.getOrNull()}}.awaitAll().filterNotNull()}
    }
    private fun show(modes:List<String>) {
        val tile=qsTile ?: return
        tile.state=when {modes.isEmpty()->Tile.STATE_UNAVAILABLE;modes.all {it=="phone"}->Tile.STATE_ACTIVE;else->Tile.STATE_INACTIVE}
        if(android.os.Build.VERSION.SDK_INT>=29) tile.subtitle=when {modes.isEmpty()->"Mac not reachable";modes.all {it=="phone"}->"Always";modes.all {it=="desk"}->"Off";else->"Automatic"}
        tile.updateTile()
    }
    override fun onStartListening() {scope.launch {show(each(null))}}
    override fun onClick() {val next=if(qsTile?.state==Tile.STATE_ACTIVE) "auto" else "phone";scope.launch {show(each(next))}}
    override fun onDestroy() {scope.cancel();super.onDestroy()}
}
