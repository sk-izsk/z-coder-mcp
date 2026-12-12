package com.izsk.zcoder.shared

import kotlin.test.*

class BridgeWireTest {
    private val secret = "a".repeat(43)
    @Test fun privateConnectionOnlyAndNoTokenInDescription() {
        val connection = BridgeCodec.connection("http://192.168.2.28:47931/#key=$secret")
        assertEquals("http://192.168.2.28:47931", connection.baseUrl)
        assertFalse(connection.toString().contains(secret))
        for (host in listOf("8.8.8.8", "172.32.0.1", "192.169.1.1", "192.168.999.1", "user@192.168.1.1")) {
            assertFails { BridgeCodec.connection("http://$host:47931/#key=$secret") }
        }
        assertFails { BridgeCodec.connection("http://192.168.1.1:0/#key=$secret") }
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
}
