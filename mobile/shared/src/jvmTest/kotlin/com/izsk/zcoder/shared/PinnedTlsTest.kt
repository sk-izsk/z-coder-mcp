package com.izsk.zcoder.shared

import com.sun.net.httpserver.HttpsConfigurator
import com.sun.net.httpserver.HttpsServer
import java.io.File
import java.net.InetSocketAddress
import java.security.KeyStore
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLException
import kotlin.test.*

class PinnedTlsTest {
    private fun serve(block:(String)->Unit) {
        val file=File.createTempFile("pin",".p12").apply {delete()};val secret="testing"
        ProcessBuilder(System.getProperty("java.home")+"/bin/keytool","-genkeypair","-alias","a","-keyalg","EC","-dname","CN=x","-keystore",file.path,"-storepass",secret,"-storetype","PKCS12").start().waitFor()
        val keys=KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).apply {init(KeyStore.getInstance("PKCS12").apply {file.inputStream().use {load(it,secret.toCharArray())}},secret.toCharArray())}
        val server=HttpsServer.create(InetSocketAddress("127.0.0.1",0),0)
        server.httpsConfigurator=HttpsConfigurator(SSLContext.getInstance("TLS").apply {init(keys.keyManagers,null,null)})
        server.createContext("/") {it.sendResponseHeaders(200,2);it.responseBody.use {out->out.write("ok".toByteArray())}}
        server.start();try {block("https://127.0.0.1:${server.address.port}")} finally {server.stop(0);file.delete()}
    }
    @Test fun onlyThePairedCertificateIsAccepted()=serve {first->
        val pin=PinnedTls.first(first);assertEquals(43,pin.length)
        assertEquals("ok",PinnedTls.open("$first/",pin).inputStream.reader().readText())
        serve {other->
            assertNotEquals(pin,PinnedTls.first(other))
            assertFailsWith<SSLException> {PinnedTls.open("$other/",pin).inputStream}
        }
        assertFails {PinnedTls.open("$first/","")}
    }
}
