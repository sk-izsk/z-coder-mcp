package com.izsk.zcoder.shared

import kotlin.test.*

class BridgeWireTest {
    private val secret = "a".repeat(43)
    private val pin = "p".repeat(43)
    @Test fun nothingLeavesTheMacWithoutEncryption() {
        for(old in listOf("http://192.168.1.10:47931/#key=$secret","https://192.168.1.10:47932/#key=$secret")) {assertFails {BridgeCodec.connection(old)};assertTrue(BridgeCodec.mustPairAgain(old))}
        assertFails {BridgeCodec.pairingAddress("http://192.168.1.10:47931")};assertFails {BridgeCodec.pairingScan("zcoder-pair:https://192.168.1.10:47932#code=AB2CD3")}
        assertEquals("http://127.0.0.1:47931",BridgeCodec.connection("http://127.0.0.1:47931/#key=$secret").baseUrl) // a simulator on the Mac
    }
    @Test fun privateConnectionOnlyAndNoTokenInDescription() {
        val connection = BridgeCodec.connection("https://192.168.1.10:47932/#key=$secret&fp=$pin")
        assertEquals("https://192.168.1.10:47932", connection.baseUrl);assertEquals(pin,connection.fingerprint)
        assertFalse(connection.toString().contains(secret))
        for (host in listOf("8.8.8.8", "172.32.0.1", "192.169.1.1", "192.168.999.1", "user@192.168.1.1")) {
            assertFails { BridgeCodec.connection("https://$host:47932/#key=$secret&fp=$pin") }
        }
        assertFails { BridgeCodec.connection("https://192.168.1.1:0/#key=$secret&fp=$pin") }
    }
    @Test fun wireContractAcceptsAdditionalFieldsAndNullTimestamp() {
        val history = BridgeCodec.history("""{"messages":[{"id":"m:7","role":"assistant","text":"Hello 📱","timestamp":null,"sequence":7}],"questions":[],"nextBefore":3,"futureField":true}""")
        assertEquals("Hello 📱", history.messages.single().text)
        assertEquals(3L, history.nextBefore)
        assertNull(history.messages.single().timestamp)
    }
    @Test fun sendEscapesTextAndDoesNotClaimProviderCompletion() {
        val command = BridgeCodec.command("line 1\n\"hello\"", "test-id")
        assertTrue(command.contains("\\n"))
        assertTrue(BridgeCodec.receipt("""{"status":"queued"}""").displayText.contains("Queued"))
        assertTrue(BridgeCodec.receipt("""{"status":"unknown"}""").displayText.contains("uncertain"))
    }
    @Test fun questionsPreserveMultiSelectAndUnresolvedNativeForms() {
        val history = BridgeCodec.history("""{"messages":[],"questions":[{"id":"q","state":"pending","canResolve":true,"questions":[{"text":"Theme?","multiSelect":true,"options":["Dark","Light"]}]}]}""")
        assertTrue(history.questions.single().questions.single().multiSelect)
        assertEquals("{\"answers\":{\"Theme?\":[\"Dark\"]}}", BridgeCodec.answer(mapOf("Theme?" to listOf("Dark"))))
    }
    @Test fun setupQrNormalizesAndRejectsUnrelatedCodes() {
        assertEquals("https://192.168.1.10:47932/#key=$secret&fp=$pin", BridgeCodec.scannedConnection("https://192.168.1.10:47932/mobile#key=$secret&fp=$pin"))
        assertFails { BridgeCodec.scannedConnection("https://example.com") }
    }
    @Test fun diagnosticsRetainUnknownCountersAndReportedZero() {
        val details=BridgeCodec.details("""{"model":"test","tokens":{"input":0,"output":12},"context":{"measurement":"estimated","usedTokens":200}}""")
        assertEquals(0.0,details.tokens.input);assertNull(details.tokens.cacheWrite)
        val usage=BridgeCodec.usage("""{"accounts":[{"provider":"claude","label":"Claude","stale":false,"windows":[{"id":"session","label":"5h","usedPercent":0}]}],"stale":false}""")
        assertEquals(0.0,usage.accounts.single().windows.single().usedPercent)
    }
    @Test fun pairingQrAndManualFallbackValidateTheSamePrivateAddress() {
        val invitation=BridgeCodec.pairingScan("zcoder-pair:https://192.168.1.10:47932#code=AB2CD3&fp=$pin")
        assertEquals("AB2CD3",invitation.code);assertEquals(pin,invitation.fingerprint)
        listOf("https://192.168.1.10:47932/","192.168.1.10:47932"," 192.168.1.10 ").forEach {assertEquals(invitation.address,BridgeCodec.pairingAddress(it))}
        assertFails {BridgeCodec.pairingScan("zcoder-pair:https://8.8.8.8:47932#code=AB2CD3&fp=$pin")}
        assertEquals("https://100.80.1.2:47932",BridgeCodec.connection("https://100.80.1.2:47932/#key=$secret&fp=$pin").baseUrl)
        assertFails {BridgeCodec.connection("https://100.128.1.2:47932/#key=$secret&fp=$pin")}
    }

    @Test fun movedKeepsKeyAndPortButOnlyToPrivateAddresses() {
        assertEquals("https://100.80.1.2:47932/#key=$secret&fp=$pin",BridgeCodec.moved("https://192.168.1.10:47932/#key=$secret&fp=$pin","100.80.1.2"))
        assertFails {BridgeCodec.moved("https://192.168.1.10:47932/#key=$secret&fp=$pin","8.8.8.8")}
    }
    @Test fun healthAndDevicesIgnoreFutureFieldsAndListThisDeviceFirst() {
        val health=BridgeCodec.health("""{"computer":{"id":"m","name":"Mac"},"version":"0.4.0","new":1,"providers":{"codex":{"version":null,"ok":false,"detail":"Not found"}},"hooks":{"projects":["a"],"missing":["b"]}}""")
        assertFalse(health.providers.getValue("codex").ok);assertEquals(listOf("b"),health.hooks.missing)
        assertEquals("p",BridgeCodec.devices("""{"devices":[{"id":"x","name":"Old"},{"id":"p","name":"Phone","current":true}]}""").first().id)
    }

    @Test fun inboxCarriesApprovalDetailAndAnswersOmitEmptyText() {
        val inbox=BridgeCodec.inbox("""{"computer":{"id":"m","name":"Mac"},"presence":{"mode":"auto","answering":"desk","idleSeconds":3.1},"waiting":[{"id":"q","state":"pending","canResolve":true,"kind":"approval","questions":[{"text":"Run?","options":["Allow once","Deny"]}],"approval":{"tool":"Bash","command":"git push -f","risk":"high","riskReason":"Overwrites a branch"},"sessionKey":"claude:s","provider":"claude","title":"T"}],"recent":[]}""")
        val item=inbox.waiting.single()
        assertEquals("High risk. Overwrites a branch.",item.request.approval!!.riskLabel);assertEquals("Run this command?",item.request.approval!!.title)
        assertEquals("""{"answers":{"Run?":["Deny"]}}""",BridgeCodec.answer(mapOf("Run?" to listOf("Deny")),mapOf("Run?" to " ")))
        assertEquals("""{"answers":{},"text":{"Theme?":"Sepia"}}""",BridgeCodec.answer(emptyMap(),mapOf("Theme?" to " Sepia ")))
    }

    @Test fun renderWindowBoundsRowsAndBytesWithoutReordering() {
        val rows=(0..699).map {BridgeMessage("$it","assistant","x".repeat(10000),sequence=it.toLong())}
        val older=BridgeCodec.window(rows,true);val latest=BridgeCodec.window(rows,false)
        assertEquals("0",older.first().id);assertEquals("699",latest.last().id)
        assertTrue(older.size<600);assertTrue(latest.sumOf {it.text.length.toLong()*2}<=4*1024*1024)
        assertEquals(latest.map {it.sequence}.sorted(),latest.map {it.sequence})
    }

    @Test fun usageNumbersReadWell() {
        assertEquals(listOf("999","1.2K","12.4M","2B"),listOf(999L,1200L,12_400_000L,2_000_000_000L).map(BridgeCodec::tokens))
        assertEquals("The Claude part would cost about $3.05 through the paid API.",BridgeCodec.apiValue(UsageCost(3.049,3.05,"estimated")))
        assertEquals("The Claude part would cost about $1.00 to $2.50 through the paid API, not counting models without a known price.",BridgeCodec.apiValue(UsageCost(1.0,2.5,"partial_estimate")))
        assertEquals(null,BridgeCodec.apiValue(UsageCost()))
        val usage=BridgeCodec.usage("""{"accounts":[{"provider":"claude","label":"Claude","windows":[{"id":"a","label":"A","pace":"runs_out","runsOutAt":"2026-01-01T00:00:00Z"}]}],"suggestion":"x"}""")
        assertEquals("runs_out",usage.accounts[0].windows[0].pace);assertEquals("x",usage.suggestion)
    }
    @Test fun aLaunchLeavesOutDefaults() {
        assertEquals("""{"provider":"claude","project":"/p","text":"Hi","model":null,"effort":"high","commandId":"c"}""",BridgeCodec.launch("claude","/p"," Hi ","","high","c"))
        assertEquals("s",BridgeCodec.receipt("""{"status":"started","sessionKey":"s"}""").sessionKey)
    }
    @Test fun aChatShowsAndSendsItsModel() {
        val options=BridgeCodec.launchOptions("""{"claude":[{"id":"opus","name":"Opus","efforts":["low","max"]},{"id":"haiku","name":"Haiku","efforts":["low"]}],"codex":[{"id":"gpt-5-mini","name":"Mini"},{"id":"gpt-5","name":"GPT-5"}]}""")
        val chat=BridgeSession("claude:1","1","mac","claude","Chat","p",BridgeCapabilities(),model="claude-opus-5-6",effort="max")
        val now=options.current(chat);assertEquals(ModelChoice("opus","max"),now);assertEquals("Opus, Max",options.label(chat,now))
        val next=options.switch("claude",now,"haiku");assertEquals(ModelChoice("haiku",""),next);assertEquals("Haiku",options.label(chat,next))
        assertEquals("gpt-5",options.current(chat.copy(provider="codex",model="gpt-5")).model)
        assertEquals("some-model",options.label(chat.copy(model="some-model",effort=null),ModelChoice("","")))
        assertTrue("\"model\":\"haiku\"" in BridgeCodec.attachmentCommand("hi","id",emptyList(),next));assertFalse("model" in BridgeCodec.attachmentCommand("hi","id",emptyList()))
    }
}
