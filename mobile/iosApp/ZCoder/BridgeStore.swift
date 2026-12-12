import Foundation
import Observation
import Security
import Shared

private struct BridgeHTTPError: Error { let status: Int; let message: String }
private final class RefuseRedirects: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
}
private enum ConnectionKeychain {
    private static var query: [String: Any] { [kSecClass as String:kSecClassGenericPassword, kSecAttrService as String:"com.izsk.zcoder.bridge", kSecAttrAccount as String:"connection"] }
    static func read() -> String? {
        var q=query; q[kSecReturnData as String]=true; q[kSecMatchLimit as String]=kSecMatchLimitOne
        var item: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &item)==errSecSuccess, let data=item as? Data else {return nil}
        return String(data:data,encoding:.utf8)
    }
    static func save(_ value:String?) throws {
        if value==nil {SecItemDelete(query as CFDictionary); return}
        let data=Data(value!.utf8)
        var status=SecItemUpdate(query as CFDictionary,[kSecValueData as String:data] as CFDictionary)
        if status==errSecItemNotFound {
            var q=query; q[kSecValueData as String]=data; q[kSecAttrAccessible as String]=kSecAttrAccessibleWhenUnlockedThisDeviceOnly
            status=SecItemAdd(q as CFDictionary,nil)
        }
        guard status==errSecSuccess else {throw CocoaError(.fileWriteNoPermission)}
    }
}

@MainActor @Observable final class BridgeStore {
    var snapshot: BridgeSnapshot?
    var online=false
    var connecting=false
    var keyRejected=false
    var error:String?
    var historyError:String?
    var activeKey:String?
    var history:BridgeHistory?
    var messages:[BridgeMessage]=[]
    var nextBefore:Int64?
    var loadingHistory=false
    var sending=false
    var delivery:String?
    var drafts:[String:String]=[:]
    var hidden:Set<String>
    var uncertainKeys:Set<String>
    @ObservationIgnored private var connection:BridgeConnection?
    @ObservationIgnored private var epoch=0
    @ObservationIgnored private var selectionEpoch=0
    @ObservationIgnored private var foreground=false
    @ObservationIgnored private var polling:Task<Void,Never>?
    @ObservationIgnored private let redirects=RefuseRedirects()
    @ObservationIgnored private let session:URLSession

    init() {
        hidden=Set(UserDefaults.standard.stringArray(forKey:"hiddenChats") ?? [])
        uncertainKeys=Set(UserDefaults.standard.stringArray(forKey:"uncertainCommands") ?? [])
        let configuration=URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest=10; configuration.timeoutIntervalForResource=50
        session=URLSession(configuration:configuration)
        if let saved=ConnectionKeychain.read() {Task {await connect(saved,remember:true)}}
    }
    var activeSession:BridgeSession? {snapshot?.sessions.first {$0.key==activeKey}}
    func setForeground(_ value:Bool) {foreground=value; restartPolling()}
    private func restartPolling() {
        polling?.cancel()
        guard foreground, connection != nil else {return}
        polling=Task {
            var tick=0
            while !Task.isCancelled {
                if tick % 6==0 || !online {_=await refresh()}
                await refreshHistory(); tick += 1
                do {try await Task.sleep(for:.seconds(online ? 3:6))} catch {return}
            }
        }
    }
    func connect(_ link:String,remember:Bool) async {
        do {
            let next=try BridgeCodec.shared.connection(link:link)
            polling?.cancel(); epoch += 1; selectionEpoch += 1; connection=next
            let attempt=epoch
            snapshot=nil; online=false; connecting=true; error=nil; keyRejected=false
            activeKey=nil; history=nil; messages=[]; sending=false
            if await refresh(), attempt==epoch {
                do {try ConnectionKeychain.save(remember ? link.trimmingCharacters(in:.whitespacesAndNewlines):nil)}
                catch {self.error="Connected for this launch. Secure storage is unavailable; paste the link again after closing the app."}
            }
            if attempt==epoch {restartPolling()}
        } catch {self.error="Paste the complete private connection link from your Mac."}
    }
    func disconnect() {
        polling?.cancel(); epoch += 1; selectionEpoch += 1; connection=nil
        try? ConnectionKeychain.save(nil)
        snapshot=nil; online=false; activeKey=nil; history=nil; messages=[]; error=nil; delivery=nil; sending=false
    }
    private func request(_ connection:BridgeConnection,_ path:String,body:String?=nil) async throws -> String {
        guard let url=URL(string:connection.baseUrl+path) else {throw URLError(.badURL)}
        var request=URLRequest(url:url,cachePolicy:.reloadIgnoringLocalCacheData,timeoutInterval:body==nil ? 10:45)
        request.setValue("Bearer \(connection.token)",forHTTPHeaderField:"Authorization")
        request.setValue("application/json",forHTTPHeaderField:"Accept")
        if let body {request.httpMethod="POST"; request.httpBody=Data(body.utf8); request.setValue("application/json",forHTTPHeaderField:"Content-Type")}
        let (data,response)=try await session.data(for:request,delegate:redirects)
        guard data.count <= 10*1024*1024, let text=String(data:data,encoding:.utf8), let response=response as? HTTPURLResponse else {throw URLError(.cannotDecodeContentData)}
        guard (200...299).contains(response.statusCode) else {throw BridgeHTTPError(status:response.statusCode,message:BridgeCodec.shared.error(value:text,status:Int32(response.statusCode)))}
        return text
    }
    @discardableResult func refresh() async -> Bool {
        guard let connection else {return false}
        let attempt=epoch
        do {
            let text=try await request(connection,"/api/sessions")
            let next=try BridgeCodec.shared.snapshot(value:text)
            guard attempt==epoch, !Task.isCancelled else {return false}
            snapshot=next; online=true; connecting=false; error=nil; keyRejected=false
            return true
        } catch {
            guard attempt==epoch, !Task.isCancelled else {return false}
            online=false; connecting=false
            keyRejected=(error as? BridgeHTTPError)?.status==401
            self.error=(error as? BridgeHTTPError)?.message ?? "Mac unreachable. Keep the bridge running, allow local-network access and use the same Wi-Fi."
            return false
        }
    }
    func retry() async {_=await refresh(); await refreshHistory()}
    func select(_ key:String?) {
        selectionEpoch += 1; activeKey=key; history=nil; messages=[]; nextBefore=nil; delivery=nil; historyError=nil; loadingHistory=key != nil
        if key != nil {Task {await refreshHistory()}}
    }
    func refreshHistory(before:Int64?=nil) async {
        guard let connection, let key=activeKey, online else {return}
        let attempt=epoch; let selection=selectionEpoch
        do {
            let suffix=before.map {"?limit=50&before=\($0)"} ?? "?limit=50"
            let text=try await request(connection,"/api/sessions/\(key)/messages\(suffix)")
            let page=try BridgeCodec.shared.history(value:text)
            guard attempt==epoch, selection==selectionEpoch, !Task.isCancelled else {return}
            let wasEmpty=messages.isEmpty
            var map=Dictionary(messages.map {($0.id,$0)},uniquingKeysWith: {_,new in new})
            for message in page.messages {map[message.id]=message}
            messages=Array(map.values.sorted {$0.sequence<$1.sequence}.suffix(600))
            if before==nil {history=page}
            if before != nil || wasEmpty {nextBefore=page.nextBefore?.int64Value}
            historyError=nil; loadingHistory=false
        } catch {
            guard attempt==epoch, selection==selectionEpoch, !Task.isCancelled else {return}
            loadingHistory=false
            historyError=(error as? BridgeHTTPError)?.message ?? "Connection interrupted. Reconnecting…"
            if let http=error as? BridgeHTTPError {if http.status==401 {online=false; keyRejected=true}}
            else {online=false}
        }
    }
    func older() async {if let nextBefore {await refreshHistory(before:nextBefore)}}
    func hide(_ key:String) {hidden.insert("\(snapshot?.computer.id ?? ""):\(key)"); UserDefaults.standard.set(Array(hidden),forKey:"hiddenChats")}
    func restore() {hidden=[]; UserDefaults.standard.removeObject(forKey:"hiddenChats")}
    func isUncertain(_ chat:BridgeSession) -> Bool {uncertainKeys.contains("\(chat.computerId):\(chat.key)")}
    func acknowledgeUncertain(_ chat:BridgeSession) {
        uncertainKeys.remove("\(chat.computerId):\(chat.key)");delivery=nil
        UserDefaults.standard.set(Array(uncertainKeys),forKey:"uncertainCommands")
    }
    func send() async {
        guard let connection, let key=activeKey, online, !sending, let text=drafts[key], !text.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty, text.count<=8000,
              !uncertainKeys.contains("\(snapshot?.computer.id ?? ""):\(key)") else {return}
        await submit(connection,key:key,path:"/api/sessions/\(key)/messages",body:BridgeCodec.shared.command(text:text,commandId:UUID().uuidString),clearDraft:true)
    }
    func answer(_ request:BridgeRequest,answers:[String:[String]]) async {
        guard let connection, let key=activeKey, online, !sending else {return}
        await submit(connection,key:key,path:"/api/sessions/\(key)/questions/\(request.id)/answer",body:BridgeCodec.shared.answer(answers:answers),clearDraft:false)
    }
    private func submit(_ connection:BridgeConnection,key:String,path:String,body:String,clearDraft:Bool) async {
        let attempt=epoch; sending=true; delivery="Submitting…"
        let identity="\(snapshot?.computer.id ?? ""):\(key)"
        var outcome="unknown"
        let result:String
        do {let text=try await request(connection,path,body:body);let receipt=try BridgeCodec.shared.receipt(value:text);outcome=receipt.status;result=receipt.displayText}
        catch {
            if let http=error as? BridgeHTTPError,http.status<500 {outcome="rejected";result=http.message}
            else {result="Delivery is uncertain. Check this chat on your Mac before sending again."}
        }
        guard attempt==epoch else {return}
        sending=false
        if activeKey==key {delivery=result}
        if outcome=="unknown" {uncertainKeys.insert(identity);UserDefaults.standard.set(Array(uncertainKeys),forKey:"uncertainCommands")}
        if clearDraft && ["queued","sent_to_inbox"].contains(outcome) {drafts.removeValue(forKey:key)}
        await refreshHistory()
    }
}
