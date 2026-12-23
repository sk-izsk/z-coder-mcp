package com.izsk.zcoder.shared

import java.net.HttpURLConnection
import java.net.InetSocketAddress
import java.net.Socket
import java.net.URL
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.Base64
import java.util.concurrent.ConcurrentHashMap
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory
import javax.net.ssl.X509TrustManager

/** Trusts exactly one certificate: the one whose fingerprint came with pairing. Names and expiry add nothing to that. */
object PinnedTls {
    private class Pin(private val expected:String?):X509TrustManager {
        var seen="";private set
        override fun getAcceptedIssuers()=emptyArray<X509Certificate>()
        override fun checkClientTrusted(chain:Array<X509Certificate>,type:String):Unit=throw CertificateException()
        override fun checkServerTrusted(chain:Array<X509Certificate>,type:String) {
            seen=Base64.getUrlEncoder().withoutPadding().encodeToString(MessageDigest.getInstance("SHA-256").digest(chain[0].encoded))
            if(expected!=null && seen!=expected) throw CertificateException("This is not the Mac that was paired.")
        }
    }
    private fun factory(pin:Pin)=SSLContext.getInstance("TLS").apply {init(null,arrayOf(pin),null)}.socketFactory
    // One factory for each Mac lets the platform reuse its connections and sessions.
    private val factories=ConcurrentHashMap<String,SSLSocketFactory>()

    fun open(url:String,fingerprint:String):HttpURLConnection = (URL(url).openConnection() as HttpURLConnection).also {
        if(it is HttpsURLConnection) {
            require(fingerprint.isNotEmpty()) {"Pair again with a new QR code."}
            it.sslSocketFactory=factories.getOrPut(fingerprint) {factory(Pin(fingerprint))};it.setHostnameVerifier {_,_->true}
        }
    }
    /** For a typed code: the certificate this address shows on first contact. Nothing is sent. */
    fun first(base:String,timeout:Int=8000):String {
        val address=URL(base);if(address.protocol!="https") return ""
        val pin=Pin(null)
        Socket().use {plain->
            plain.connect(InetSocketAddress(address.host,address.port),timeout);plain.soTimeout=timeout
            (factory(pin).createSocket(plain,address.host,address.port,true) as SSLSocket).use {it.startHandshake()}
        }
        return pin.seen
    }
}
