import SwiftUI
import PhotosUI
import Foundation
import Observation
import Security
import Shared
import UserNotifications
import CryptoKit
import UIKit

private struct BridgeHTTPError: Error { let status: Int; let message: String }
/// Refuses redirects, and any certificate but the paired Mac's. Names and expiry add nothing to that.
private final class PinnedMac: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    private let expected:String?
    /// The certificate shown on first contact, for a typed code.
    private(set) var seen=""
    init(_ expected:String?) {self.expected=expected}
    func urlSession(_ session:URLSession,task:URLSessionTask,didReceive challenge:URLAuthenticationChallenge,completionHandler:@escaping (URLSession.AuthChallengeDisposition,URLCredential?)->Void) {
        guard challenge.protectionSpace.authenticationMethod==NSURLAuthenticationMethodServerTrust,let trust=challenge.protectionSpace.serverTrust,
              let certificate=(SecTrustCopyCertificateChain(trust) as? [SecCertificate])?.first else {completionHandler(.performDefaultHandling,nil);return}
        seen=Data(SHA256.hash(data:SecCertificateCopyData(certificate) as Data)).base64EncodedString().replacingOccurrences(of:"+",with:"-").replacingOccurrences(of:"/",with:"_").replacingOccurrences(of:"=",with:"")
        if expected==nil || seen==expected {completionHandler(.useCredential,URLCredential(trust:trust))} else {completionHandler(.cancelAuthenticationChallenge,nil)}
    }
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
}
private enum ConnectionKeychain {
    private static var query: [String: Any] { [kSecClass as String:kSecClassGenericPassword, kSecAttrService as String:"com.izsk.zcoder.bridge", kSecAttrAccount as String:"connection"] }
    static func read(_ account:String="connection") -> String? {
        var q=query;q[kSecAttrAccount as String]=account; q[kSecReturnData as String]=true; q[kSecMatchLimit as String]=kSecMatchLimitOne
        var item: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &item)==errSecSuccess, let data=item as? Data else {return nil}
        return String(data:data,encoding:.utf8)
    }
    static func save(_ value:String?,account:String="connection") throws {
        var query=self.query;query[kSecAttrAccount as String]=account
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

struct DraftFile:Identifiable,Sendable,Codable {let id:String;let name:String;let path:String;let size:Int64;var status:String="uploading";var progress:Double=0}

struct ComputerProfile:Identifiable {let id:String;let name:String;var status:String="reconnecting"}
private struct SavedComputer:Codable {let id:String;let name:String;var link:String;var addresses:[String]?}
@MainActor @Observable final class BridgeStore {
    var files:[String:[DraftFile]]=[:]
    var computers:[ComputerProfile]=[]
    var selectedComputer:String?
    var notificationChat:String?
    var notificationUsage=false
    var resetMessage:String?
    var pushStatus=""
    @ObservationIgnored private var saved:[String:SavedComputer]=[:]
    @ObservationIgnored private var pendingRemember=false
    @ObservationIgnored private var pendingLink=""
    @ObservationIgnored private var draftTask:Task<Void,Never>?
    @ObservationIgnored private var readTask:Task<Void,Never>?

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
    var details:ChatTelemetry?
    var usage:UsageSnapshot?
    var loadingMoreChats=false
    var viewingEarlier=false
    var hasNewer=false
    var selectedSession:BridgeSession?
    var inboxes:[String:BridgeInbox]=[:]
    var answering:Set<String>=[]
    var inboxNote:String?
    var waitingCount:Int {inboxes.values.reduce(0) {$0+$1.waiting.count}}
    var health:BridgeHealth?
    var devices:[PairedDevice]=[]
    var alerts:AlertSettings?
    var steps:[BridgeStep]=[]
    /// The message a search hit pointed at.
    var focus:Int64?
    var hits:[MessageHit]=[]
    var changes:ProjectChanges?
    var launch:LaunchOptions?
    /// The model and effort picked for a chat, sent with its next message.
    var choices:[String:ModelChoice]=[:]
    var usageHistory:UsageHistory?
    var starting=false
    var startNote:String?
    @ObservationIgnored private var launchCommand=(asked:[String](),id:"")
    var byProject=UserDefaults.standard.bool(forKey:"byProject") {didSet {UserDefaults.standard.set(byProject,forKey:"byProject")}}
    /// shortcut: saved prompts live on this device; move them to the Mac if they should follow the user.
    var prompts=UserDefaults.standard.stringArray(forKey:"prompts") ?? [] {didSet {UserDefaults.standard.set(prompts,forKey:"prompts")}}
    @ObservationIgnored private let images=NSCache<NSString,UIImage>()
    var hidden:Set<String>
    var uncertainKeys:Set<String>
    @ObservationIgnored private var connection:BridgeConnection?
    @ObservationIgnored private var epoch=0
    @ObservationIgnored private var selectionEpoch=0
    @ObservationIgnored private var foreground=false
    @ObservationIgnored private var polling:Task<Void,Never>?
    @ObservationIgnored private var heartbeats:Task<Void,Never>?
    @ObservationIgnored private let deviceID:String
    @ObservationIgnored private var searchQuery=""
    @ObservationIgnored private var searchProvider="All"
    @ObservationIgnored private var searchEpoch=0
    @ObservationIgnored private var searchTask:Task<Void,Never>?
    @ObservationIgnored private var pageCache:[String:(tag:String,body:String)]=[:]
    @ObservationIgnored private let session:URLSession

    init() {
        deviceID=UserDefaults.standard.string(forKey:"deviceIdentity") ?? UUID().uuidString
        UserDefaults.standard.set(deviceID,forKey:"deviceIdentity")
        hidden=Set(UserDefaults.standard.stringArray(forKey:"hiddenChats") ?? [])
        uncertainKeys=Set(UserDefaults.standard.stringArray(forKey:"uncertainCommands") ?? [])
        let configuration=URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest=10; configuration.timeoutIntervalForResource=50
        session=URLSession(configuration:configuration)
        if let secret=ConnectionKeychain.read() {
            if let data=secret.data(using:.utf8),let rows=try? JSONDecoder().decode([SavedComputer].self,from:data) {
                saved=Dictionary(rows.map {($0.id,$0)},uniquingKeysWith: {_,new in new})
                computers=rows.map {ComputerProfile(id:$0.id,name:$0.name,status:BridgeCodec.shared.mustPairAgain(link:$0.link) ? "pair_again":"reconnecting")}
                let selected=UserDefaults.standard.string(forKey:"selectedComputer") ?? ""
                if let initial=saved[selected] ?? rows.first {Task {await connect(initial.link,remember:true)}}
            } else {Task {await connect(secret,remember:true)}}
        }
        if let text=ConnectionKeychain.read("drafts"),let data=text.data(using:.utf8),let restored=try? JSONDecoder().decode([String:String].self,from:data) {drafts=restored}
        if let text=ConnectionKeychain.read("files"),let data=text.data(using:.utf8),let restored=try? JSONDecoder().decode([String:[DraftFile]].self,from:data) {
            files=restored.mapValues {rows in rows.compactMap {row in
                let path=FileManager.default.urls(for:.cachesDirectory,in:.userDomainMask)[0].appendingPathComponent("upload-"+row.id).path
                guard row.status=="ready" || FileManager.default.fileExists(atPath:path) else {return nil}
                return DraftFile(id:row.id,name:row.name,path:path,size:row.size,status:row.status=="ready" ? "ready":"failed",progress:row.status=="ready" ? 1:0)
            }}
        }
        let reply=UNTextInputNotificationAction(identifier:"reply",title:"Reply",options:[.authenticationRequired],textInputButtonTitle:"Send",textInputPlaceholder:"Reply to this chat")
        UNUserNotificationCenter.current().setNotificationCategories([UNNotificationCategory(identifier:"chat",actions:[reply],intentIdentifiers:[])])
        BridgeNotificationRouter.shared.store=self

    }
    var activeSession:BridgeSession? {selectedSession ?? snapshot?.sessions.first {$0.key==activeKey}}
    func setForeground(_ value:Bool) {foreground=value;if !value {heartbeats?.cancel();heartbeats=nil};restartPolling()}
    private func restartPolling() {
        polling?.cancel()
        guard foreground, connection != nil else {return}
        polling=Task {
            var tick=0
            while !Task.isCancelled {
                if tick % 6==0 || !online {_=await refresh();await refreshHealth();await refreshUsage();if heartbeats==nil {heartbeats=Task {await checkComputers();heartbeats=nil}}}
                await refreshHistory();await refreshInbox(selectedComputer);await pollEvents(); tick += 1
                do {try await Task.sleep(for:.seconds(online ? 3:6))} catch {return}
            }
        }
    }
    func pair(address:String,code:String,fingerprint:String) async -> Bool {
        do {
            let base=try BridgeCodec.shared.pairingAddress(value:address)
            let body=String(data:try JSONSerialization.data(withJSONObject:["code":code,"name":"iPhone or iPad"]),encoding:.utf8)!
            // A scanned code brings the Mac's fingerprint. A typed one trusts what this address shows now, and only that from here on.
            var pin=fingerprint
            if pin.isEmpty,base.hasPrefix("https:") {
                // Its own session, so later requests cannot reuse this unchecked connection.
                let first=PinnedMac(nil),once=URLSession(configuration:.ephemeral);defer {once.finishTasksAndInvalidate()}
                _=try await once.data(for:URLRequest(url:URL(string:base+"/api/health")!,timeoutInterval:8),delegate:first);pin=first.seen
            }
            let text=try await request(BridgeConnection(baseUrl:base,token:"",fingerprint:pin),"/api/pair",body:body)
            guard let result=try JSONSerialization.jsonObject(with:Data(text.utf8)) as? [String:Any],let token=result["token"] as? String else {return false}
            await connect(BridgeCodec.shared.link(connection:BridgeConnection(baseUrl:base,token:token,fingerprint:pin)),remember:true);return online
        } catch {self.error=(error as? BridgeHTTPError)?.message ?? "Check the computer address and generate a fresh code.";return false}
    }
    func connect(_ link:String,remember:Bool) async {
        do {
            let next=try BridgeCodec.shared.connection(link:link)
            pendingRemember=remember;pendingLink=link.trimmingCharacters(in:.whitespacesAndNewlines)
            selectedComputer=saved.values.first {$0.link==pendingLink}?.id
            polling?.cancel(); epoch += 1; selectionEpoch += 1; connection=next
            let attempt=epoch
            snapshot=nil; online=false; connecting=true; error=nil; keyRejected=false
            activeKey=nil; history=nil; messages=[]; sending=false;selectedSession=nil;details=nil;usage=nil;usageHistory=nil;notificationChat=nil;health=nil;devices=[];alerts=nil
            if await refresh(), attempt==epoch {
                await configurePush()
                do {if remember {try saveProfiles()}}
                catch {self.error="Connected for this launch. Secure storage is unavailable; paste the link again after closing the app."}
            }
            if attempt==epoch {restartPolling()}
        } catch {
            guard let old=saved.values.first(where:{$0.link==link}) else {self.error="Paste the complete private connection link from your Mac.";return}
            // Paired before connections were encrypted.
            polling?.cancel();epoch += 1;selectionEpoch += 1;connection=nil;snapshot=nil;online=false;connecting=false;activeKey=nil
            selectedComputer=old.id;keyRejected=true;self.error="Connections to your Mac are encrypted now. Pair once more to continue."
        }
    }
    func disconnect() {
        polling?.cancel(); epoch += 1; selectionEpoch += 1; connection=nil
        if let selectedComputer {saved.removeValue(forKey:selectedComputer);inboxes.removeValue(forKey:selectedComputer)}
        try? saveProfiles();computers=saved.values.map {ComputerProfile(id:$0.id,name:$0.name)}
        snapshot=nil; online=false; activeKey=nil; history=nil; messages=[]; error=nil; delivery=nil; sending=false;selectedSession=nil;details=nil;usage=nil;selectedComputer=nil
        if let first=saved.keys.sorted().first {Task {await switchComputer(first)}}
    }
    private func request(_ connection:BridgeConnection,_ path:String,body:String?=nil,timeout:TimeInterval?=nil) async throws -> String {
        guard let url=URL(string:connection.baseUrl+path) else {throw URLError(.badURL)}
        let cacheKey=connection.baseUrl+path+deviceID+SHA256.hash(data:Data(connection.token.utf8)).description
        let cached=body==nil ? pageCache[cacheKey]:nil
        var request=URLRequest(url:url,cachePolicy:.reloadIgnoringLocalCacheData,timeoutInterval:timeout ?? (body==nil ? 10:45))
        request.setValue("Bearer \(connection.token)",forHTTPHeaderField:"Authorization")
        request.setValue("application/json",forHTTPHeaderField:"Accept")
        request.setValue(deviceID,forHTTPHeaderField:"X-ZCoder-Device")
        if let cached {request.setValue(cached.tag,forHTTPHeaderField:"If-None-Match")}
        if let body {request.httpMethod="POST"; request.httpBody=Data(body.utf8); request.setValue("application/json",forHTTPHeaderField:"Content-Type")}
        let (data,response)=try await session.data(for:request,delegate:PinnedMac(connection.fingerprint))
        if (response as? HTTPURLResponse)?.statusCode==304,let cached {return cached.body}
        guard data.count <= 10*1024*1024, let text=String(data:data,encoding:.utf8), let response=response as? HTTPURLResponse else {throw URLError(.cannotDecodeContentData)}
        guard (200...299).contains(response.statusCode) else {throw BridgeHTTPError(status:response.statusCode,message:BridgeCodec.shared.error(value:text,status:Int32(response.statusCode)))}
        if body==nil,let tag=response.value(forHTTPHeaderField:"ETag"),text.utf16.count<=2*1024*1024 {
            if pageCache.count>=16 || pageCache.values.reduce(0,{$0+$1.body.utf16.count*2})+text.utf16.count*2>8*1024*1024 {pageCache.removeAll(keepingCapacity:true)}
            pageCache[cacheKey]=(tag,text)
        }
        return text
    }
    @discardableResult func refresh() async -> Bool {
        guard let connection else {return false}
        let attempt=epoch;let filter=searchEpoch
        do {
            let text=try await request(connection,listPath())
            let page=try BridgeCodec.shared.snapshot(value:text)
            let next:BridgeSnapshot
            if let previous=snapshot,previous.sessions.count>50 {
                var seen=Set<String>();let merged=(page.sessions+previous.sessions).filter {seen.insert($0.key).inserted}
                next=BridgeSnapshot(computer:page.computer,sessions:merged,nextCursor:previous.nextCursor)
            } else {next=page}
            guard attempt==epoch,filter==searchEpoch, !Task.isCancelled else {return false}
            selectedSession=next.sessions.first {$0.key==activeKey} ?? selectedSession
            if pendingRemember {saved[next.computer.id]=SavedComputer(id:next.computer.id,name:next.computer.name,link:pendingLink,addresses:saved[next.computer.id]?.addresses);UserDefaults.standard.set(next.computer.id,forKey:"selectedComputer")}
            computers.removeAll {$0.id==next.computer.id};computers.append(ComputerProfile(id:next.computer.id,name:next.computer.name,status:"online"));selectedComputer=next.computer.id
            presence(next.computer.id,next.computer.name,"online")
            snapshot=next; online=true; connecting=false; error=nil; keyRejected=false
            return true
        } catch {
            guard attempt==epoch, !Task.isCancelled else {return false}
            if !(error is BridgeHTTPError),let id=selectedComputer,let link=await relocate(id),attempt==epoch {
                self.connection=try? BridgeCodec.shared.connection(link:link);pendingLink=link;saved[id]?.link=link;try? saveProfiles()
                return await refresh()
            }
            guard attempt==epoch, !Task.isCancelled else {return false}
            online=false; connecting=false
            keyRejected=(error as? BridgeHTTPError)?.status==401
            if let selectedComputer,let index=computers.firstIndex(where:{$0.id==selectedComputer}) {computers[index].status=keyRejected ? "pair_again":"offline";presence(selectedComputer,computers[index].name,computers[index].status)}
            self.error=(error as? BridgeHTTPError)?.message ?? "Can’t reach this Mac. Check that it is awake and on the same Wi-Fi, or that Tailscale is on."
            return false
        }
    }
    /// A Mac changes address with its network. Ask each one it has reported; its identity must match.
    private func relocate(_ id:String) async -> String? {
        guard let old=saved[id] else {return nil}
        for address in old.addresses ?? [] {
            guard let link=try? BridgeCodec.shared.moved(link:old.link,address:address),link != old.link,let candidate=try? BridgeCodec.shared.connection(link:link),
                  let text=try? await request(candidate,"/api/health",timeout:2.5),let found=try? BridgeCodec.shared.health(value:text),found.computer.id==id else {continue}
            return link
        }
        return nil
    }
    private func refreshHealth(details:Bool=false) async {
        guard let connection else {return};let attempt=epoch
        guard let text=try? await request(connection,"/api/health"+(details ? "?details=1":"")),let next=try? BridgeCodec.shared.health(value:text),attempt==epoch else {return}
        if !next.addresses.isEmpty,saved[next.computer.id] != nil,saved[next.computer.id]?.addresses != next.addresses {saved[next.computer.id]?.addresses=next.addresses;try? saveProfiles()}
        if details || health==nil {health=next}
        else if let old=health {health=BridgeHealth(computer:next.computer,version:next.version,startedAt:next.startedAt,lastScan:next.lastScan,issues:next.issues,addresses:next.addresses,providers:old.providers,hooks:old.hooks,androidBuild:nil)}
    }
    func loadComputer() async {
        await refreshHealth(details:true)
        guard let connection else {return};let attempt=epoch
        if let text=try? await request(connection,"/api/pairing/devices"),let next=try? BridgeCodec.shared.devices(value:text),attempt==epoch {devices=next}
        if let text=try? await request(connection,"/api/alerts"),let next=try? BridgeCodec.shared.alerts(value:text),attempt==epoch {alerts=next}
    }
    func setAlert(_ name:String,_ value:Any) async {
        guard let connection else {return}
        do {alerts=try BridgeCodec.shared.alerts(value:try await request(connection,"/api/alerts",body:json([name:value,"timezone":TimeZone.current.identifier])))}
        catch {self.error="Couldn’t save that alert setting. Check the connection and try again."}
    }
    /// Pin, mute or rename, for all of the user's devices.
    func setChat(_ key:String,_ name:String,_ value:Any) async {
        guard let connection else {return}
        do {_=try await request(connection,"/api/sessions/\(key)/prefs",body:json([name:value]));_=await refresh()}
        catch {inboxNote="Couldn’t save that. Check the connection and try again."}
    }
    func revoke(_ device:PairedDevice) async {
        guard let connection else {return}
        do {_=try await request(connection,"/api/pairing/revoke",body:json(["deviceId":device.id]));await loadComputer()}
        catch {self.error="Could not remove \(device.name). Check the connection and try again."}
    }
    private func link(_ computer:String) -> BridgeConnection? {computer==selectedComputer ? connection:saved[computer].flatMap {try? BridgeCodec.shared.connection(link:$0.link)}}
    private func loadInbox(_ computer:String) async throws {
        guard let target=link(computer) else {return}
        let next=try BridgeCodec.shared.inbox(value:try await request(target,"/api/inbox"))
        if next.computer.id==computer {inboxes[computer]=next}
    }
    private func refreshInbox(_ computer:String?) async {if let computer {try? await loadInbox(computer)}}
    /// Answers a question or approval on any paired Mac. The Mac accepts one answer per request, so asking again is safe.
    func respond(_ computer:String,_ key:String,_ id:String,_ answers:[String:[String]],_ text:[String:String]) async {
        guard let target=link(computer),!answering.contains(id) else {return}
        answering.insert(id);inboxNote=nil
        let note:String
        do {note=try BridgeCodec.shared.receipt(value:try await request(target,"/api/sessions/\(key)/questions/\(id)/answer",body:BridgeCodec.shared.answer(answers:answers,text:text))).displayText}
        catch let error as BridgeHTTPError where error.status<500 {note=error.message}
        catch {note="Couldn’t confirm your answer. If it still shows here, try again."}
        answering.remove(id);inboxNote=note
        if activeKey==key {delivery=note}
        await refreshInbox(computer);if activeKey==key {await refreshHistory()}
    }
    private func change(_ computer:String,_ path:String,_ body:[String:Any]) async {
        guard let target=link(computer) else {return}
        do {_=try await request(target,path,body:json(body))} catch {inboxNote="Couldn’t save that. Check the connection and try again."}
        await refreshInbox(computer)
    }
    func askOn(_ computer:String,_ mode:String) async {await change(computer,"/api/presence",["mode":mode])}
    func clearRecent() async {for (id,inbox) in inboxes where !inbox.recent.isEmpty {await change(id,"/api/inbox/dismiss",["sequences":inbox.recent.map {$0.sequence}])}}
    private func json(_ value:[String:Any]) throws -> String {String(data:try JSONSerialization.data(withJSONObject:value),encoding:.utf8)!}
    func retry() async {_=await refresh(); await refreshHistory()}
    /// `at` opens the chat at that message instead of the newest one.
    func select(_ key:String?,at:Int64?=nil) {
        selectionEpoch += 1; activeKey=key; focus=at; steps=[]; changes=nil; selectedSession=snapshot?.sessions.first {$0.key==key}; history=nil; messages=[]; nextBefore=nil; delivery=nil; historyError=nil; loadingHistory=key != nil;viewingEarlier=false;hasNewer=false;details=nil
        guard let key else {return}
        Task {
            // A chat opened from search, the inbox or an alert may not be in the loaded list.
            if selectedSession==nil,let connection,let found=(try? await request(connection,"/api/sessions/\(key)")).flatMap({try? BridgeCodec.shared.session(value:$0)}),activeKey==key {selectedSession=found}
            await refreshHistory()
        }
    }
    func refreshHistory(before:Int64?=nil) async {
        guard let connection, let key=activeKey, online else {return}
        let attempt=epoch; let selection=selectionEpoch
        do {
            let jump=history==nil ? focus:nil
            let suffix=jump.map {"?limit=50&around=\($0)"} ?? before.map {"?limit=50&before=\($0)"} ?? "?limit=50"
            let text=try await request(connection,"/api/sessions/\(key)/messages\(suffix)")
            let page=try BridgeCodec.shared.history(value:text)
            guard attempt==epoch, selection==selectionEpoch, !Task.isCancelled else {return}
            let wasEmpty=messages.isEmpty
            let reset=history != nil && history?.streamId != page.streamId
            let base=reset ? []:messages
            var map=Dictionary(base.map {($0.id,$0)},uniquingKeysWith: {_,new in new})
            for message in page.messages {map[message.id]=message}
            let combined=map.values.sorted {$0.sequence<$1.sequence}
            if before != nil {messages=BridgeCodec.shared.window(messages:combined,keepOldest:true)}
            else if viewingEarlier && !reset {messages=base.map {old in page.messages.first {$0.id==old.id} ?? old}}
            else {messages=BridgeCodec.shared.window(messages:combined,keepOldest:false)}
            if reset {steps=page.steps}
            else {
                let fresh=Dictionary(page.steps.map {($0.id,$0)},uniquingKeysWith:{_,new in new});let known=Set(steps.map(\.id))
                let kept=steps.map {fresh[$0.id] ?? $0},added=page.steps.filter {!known.contains($0.id)}
                steps=before==nil ? kept+added:added+kept
            }
            if before==nil || reset {history=page}
            if jump != nil {viewingEarlier=true}
            if before != nil || wasEmpty || reset {nextBefore=page.nextBefore?.int64Value}
            else if !viewingEarlier && combined.count>messages.count {nextBefore=messages.first?.sequence}
            hasNewer=viewingEarlier && (page.messages.last?.sequence ?? 0)>(messages.last?.sequence ?? 0)
            historyError=nil; loadingHistory=false
        } catch {
            guard attempt==epoch, selection==selectionEpoch, !Task.isCancelled else {return}
            loadingHistory=false
            historyError=(error as? BridgeHTTPError)?.message ?? "Connection interrupted. Reconnecting…"
            if let http=error as? BridgeHTTPError {if http.status==401 {online=false; keyRejected=true}}
            else {online=false}
        }
    }
    func older() async {if let nextBefore {viewingEarlier=true;await refreshHistory(before:nextBefore)}}
    func latest() async {focus=nil;messages=[];nextBefore=nil;viewingEarlier=false;hasNewer=false;await refreshHistory()}
    func image(_ path:String) async -> UIImage? {
        guard let connection,let key=activeKey,let encoded=path.addingPercentEncoding(withAllowedCharacters:.alphanumerics) else {return nil}
        if let known=images.object(forKey:(key+path) as NSString) {return known}
        var request=URLRequest(url:URL(string:connection.baseUrl+"/api/sessions/\(key)/image?path="+encoded)!,cachePolicy:.reloadIgnoringLocalCacheData,timeoutInterval:20)
        request.setValue("Bearer \(connection.token)",forHTTPHeaderField:"Authorization");request.setValue(deviceID,forHTTPHeaderField:"X-ZCoder-Device")
        guard let (data,response)=try? await session.data(for:request,delegate:PinnedMac(connection.fingerprint)),(response as? HTTPURLResponse)?.statusCode==200,data.count<=10*1024*1024,
              let image=await UIImage(data:data)?.byPreparingThumbnail(ofSize:CGSize(width:1600,height:1600)) else {return nil}
        images.setObject(image,forKey:(key+path) as NSString,cost:Int(image.size.width*image.size.height*4));return image
    }
    func loadLaunch() async {
        guard let connection else {return};launch=nil;startNote=nil
        do {launch=try BridgeCodec.shared.launchOptions(value:try await request(connection,"/api/launch"))} catch {startNote="Couldn’t ask the Mac what it can start. Check the connection."}
    }
    /// The new chat's key. Asking again with the same choices reuses the same ID, so the Mac never starts the chat twice.
    func start(_ provider:String,_ project:String,_ text:String,_ model:String,_ effort:String) async -> String? {
        guard let connection,!starting else {return nil}
        let asked=[provider,project,text,model,effort];if launchCommand.asked != asked {launchCommand=(asked,UUID().uuidString)}
        starting=true;startNote=nil;defer {starting=false}
        do {
            let receipt=try BridgeCodec.shared.receipt(value:try await request(connection,"/api/launch",body:BridgeCodec.shared.launch(provider:provider,project:project,text:text,model:model,effort:effort,commandId:launchCommand.id)))
            if receipt.status != "unknown" {launchCommand=([],"")}
            if receipt.status=="started",let key=receipt.sessionKey {_=await refresh();return key}
            startNote=receipt.message ?? receipt.displayText
        } catch {startNote=(error as? BridgeHTTPError)?.message ?? "No answer from the Mac. Press Start again; it will not start twice."}
        return nil
    }
    func stop(_ key:String) async {
        guard let connection else {return}
        let note:String
        do {_=try await request(connection,"/api/sessions/\(key)/stop",body:"{}");note="Stopped."} catch {note=(error as? BridgeHTTPError)?.message ?? "Couldn’t confirm that it stopped. Check the connection."}
        if activeKey==key {delivery=note};_=await refresh();await refreshHistory()
    }
    func loadChanges(_ key:String) async {
        guard let connection else {return}
        let next:ProjectChanges
        do {next=try BridgeCodec.shared.changes(value:try await request(connection,"/api/sessions/\(key)/changes"))}
        catch {next=ProjectChanges(available:false,reason:(error as? BridgeHTTPError)?.message ?? "Couldn’t load the changed files. Check the connection.",branch:"",files:[],truncated:false)}
        if activeKey==key {changes=next}
    }
    func hide(_ key:String) {
        hidden.insert("\(snapshot?.computer.id ?? ""):\(key)");UserDefaults.standard.set(Array(hidden),forKey:"hiddenChats")
        if let connection {Task {_=try? await request(connection,"/api/sessions/\(key)/visibility",body:BridgeCodec.shared.visibility(hidden:true))}}
    }
    func restore() {
        guard let connection else {return}
        Task {do {_=try await request(connection,"/api/visibility/restore",body:"{}");hidden=[];UserDefaults.standard.removeObject(forKey:"hiddenChats");_=await refresh()}
            catch {self.error="Could not restore hidden conversations. Check the connection."}}
    }
    func isUncertain(_ chat:BridgeSession) -> Bool {uncertainKeys.contains("\(chat.computerId):\(chat.key)")}
    func acknowledgeUncertain(_ chat:BridgeSession) {
        uncertainKeys.remove("\(chat.computerId):\(chat.key)");delivery=nil
        UserDefaults.standard.set(Array(uncertainKeys),forKey:"uncertainCommands")
    }
    private func saveProfiles() throws {
        let data=try JSONEncoder().encode(saved.values.sorted {$0.id<$1.id})
        try ConnectionKeychain.save(String(data:data,encoding:.utf8))
    }
    func switchComputer(_ id:String) async {if let value=saved[id] {await connect(value.link,remember:true)}}
    private func checkComputers() async {
        let attempt=epoch
        for value in Array(saved.values) where value.id != selectedComputer {
            let status:String
            if BridgeCodec.shared.mustPairAgain(link:value.link) {status="pair_again"} else {do {try await loadInbox(value.id);status="online"}
            catch let error as BridgeHTTPError {status=error.status==401 ? "pair_again":"online"}
            catch {status="offline"}}
            if attempt==epoch,let index=computers.firstIndex(where:{$0.id==value.id}) {computers[index].status=status;presence(value.id,value.name,status)}
        }
    }
    private func presence(_ computer:String,_ name:String,_ status:String) {
        let defaults=UserDefaults.standard;let previous=defaults.string(forKey:"presence:"+computer)
        if status=="online" {defaults.set(status,forKey:"presence:"+computer);defaults.set(Date().timeIntervalSince1970,forKey:"seen:"+computer);defaults.set(0,forKey:"miss:"+computer);return}
        let misses=defaults.integer(forKey:"miss:"+computer)+1;defaults.set(misses,forKey:"miss:"+computer)
        guard previous != nil,previous != status,status=="pair_again" || (misses>=3 && Date().timeIntervalSince1970-defaults.double(forKey:"seen:"+computer)>45) else {return}
        let content=UNMutableNotificationContent();content.title=name;content.body=status=="pair_again" ? "Pair again. This device is no longer trusted.":"Offline. Waiting to reconnect.";content.sound = .default;content.userInfo=["computer":computer,"session":""]
        Task {do {try await UNUserNotificationCenter.current().add(UNNotificationRequest(identifier:computer+":connection",content:content,trigger:nil));defaults.set(status,forKey:"presence:"+computer)} catch {}}
    }
    private func configurePush() async {
        guard let connection else {return}
        do {
            let text=try await request(connection,"/api/push/config")
            let data=try JSONSerialization.jsonObject(with:Data(text.utf8)) as? [String:Any]
            let configured=(data?["ios"] as? [String:Any])?["configured"] as? Bool ?? false
            if configured && Bundle.main.object(forInfoDictionaryKey:"ZCoderRemotePushEnabled") as? Bool == true {
                pushStatus="Waiting for Apple to confirm background alerts."
                UIApplication.shared.registerForRemoteNotifications()
                if let token=BridgeNotificationRouter.shared.apnsToken {await registerAPNS(token)}
            } else {pushStatus="Alerts show while Z Coder is open. Alerts in the background need a signed app from an Apple developer account."}
        } catch {pushStatus="Notification configuration unavailable."}
    }
    func registerAPNS(_ token:String) async {
        guard let connection else {return}
        do {
            let body=String(data:try JSONSerialization.data(withJSONObject:["platform":"ios","token":token]),encoding:.utf8)!
            _=try await request(connection,"/api/push/register",body:body);pushStatus="Background alerts are on."
        } catch {pushStatus="Apple push registration could not reach this computer."}
    }
    func allowNotifications() async {
        _=try? await UNUserNotificationCenter.current().requestAuthorization(options:[.alert,.badge,.sound])
        await refreshUsage()
    }
    private func pollEvents() async {
        guard let connection,let computer=selectedComputer else {return}
        let cursorKey="eventCursor:"+computer
        let suffix=UserDefaults.standard.object(forKey:cursorKey) == nil ? "":"?after=\(UserDefaults.standard.integer(forKey:cursorKey))"
        do {
            let text=try await request(connection,"/api/events"+suffix)
            guard let data=text.data(using:.utf8),let page=try JSONSerialization.jsonObject(with:data) as? [String:Any],let events=page["events"] as? [[String:Any]],let cursor=page["cursor"] as? Int else {return}
            let settings=await UNUserNotificationCenter.current().notificationSettings()
            if !events.isEmpty && settings.authorizationStatus != .authorized && settings.authorizationStatus != .provisional {return}
            for event in events {
                let content=UNMutableNotificationContent();content.title=event["title"] as? String ?? "Z Coder";content.body=event["body"] as? String ?? "New activity";content.sound = .default
                let key=event["sessionKey"] as? String ?? ""
                content.threadIdentifier=computer+":"+key
                content.userInfo=["computer":computer,"session":key,"kind":event["kind"] as? String ?? ""]
                let aboutChat=["message","finished","failed"].contains(event["kind"] as? String ?? "")
                if aboutChat {content.categoryIdentifier="chat"}
                if event["kind"] as? String=="question",let requestID=event["requestId"] as? String {
                    let text=try await request(connection,"/api/sessions/"+key+"/messages?limit=1")
                    let history=try BridgeCodec.shared.history(value:text)
                    if let question=history.questions.first(where:{$0.id==requestID && $0.canResolve && $0.state=="pending"}),question.kind != "approval",question.questions.count==1,!question.questions[0].multiSelect {
                        content.body=question.questions[0].text
                        let choices=Array(question.questions[0].options.prefix(3))
                        let actions=choices.enumerated().map {index,choice in UNNotificationAction(identifier:"choice-\(index)",title:choice,options:[.authenticationRequired])}
                        let category="question-"+requestID
                        var categories=await UNUserNotificationCenter.current().notificationCategories()
                        if categories.count>=60 {categories=Set(categories.filter {$0.identifier=="chat"})}
                        categories.insert(UNNotificationCategory(identifier:category,actions:actions,intentIdentifiers:[]))
                        UNUserNotificationCenter.current().setNotificationCategories(categories)
                        content.categoryIdentifier=category;content.userInfo["request"]=requestID;content.userInfo["choices"]=choices
                    }
                }
                try await UNUserNotificationCenter.current().add(UNNotificationRequest(identifier:aboutChat ? computer+":message:"+key:computer+":"+String(describing:event["sequence"] ?? ""),content:content,trigger:nil))
            }
            UserDefaults.standard.set(cursor,forKey:cursorKey)
        } catch { }
    }
    func openNotification(computer:String,key:String) async {
        if selectedComputer != computer || !online {await switchComputer(computer)}
        if online {if key=="@usage" {notificationUsage.toggle()} else if !key.isEmpty {notificationChat=key}}
    }
    func notificationAction(computer:String,key:String,requestID:String?,choice:String?,text:String?) async {
        await openNotification(computer:computer,key:key)
        if let text,!text.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty,text.count<=8000 {drafts[computer+":"+key]=text;saveDrafts()}
        guard online,selectedComputer==computer,let connection else {delivery="Computer unavailable. Your text reply is saved as a draft.";return}
        do {
            if let requestID,let choice {
                let historyText=try await request(connection,"/api/sessions/"+key+"/messages?limit=1")
                let history=try BridgeCodec.shared.history(value:historyText)
                guard let question=history.questions.first(where:{$0.id==requestID && $0.canResolve && $0.state=="pending"}),question.kind != "approval",question.questions.count==1,!question.questions[0].multiSelect,question.questions[0].options.contains(choice) else {delivery="This question is no longer available. Open the chat to review.";return}
                await submit(connection,key:key,path:"/api/sessions/"+key+"/questions/"+requestID+"/answer",body:BridgeCodec.shared.answer(answers:[question.questions[0].text:[choice]],text:[:]),clearDraft:false)
            } else if let text,!text.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty,text.count<=8000 {
                guard !uncertainKeys.contains(computer+":"+key) else {delivery="Check the previous uncertain reply before sending again.";return}
                await submit(connection,key:key,path:"/api/sessions/"+key+"/messages",body:BridgeCodec.shared.command(text:text,commandId:UUID().uuidString),clearDraft:true)
            }
        } catch {delivery="Action could not be confirmed. Open the chat before trying again."}
    }
    func redeemReset(_ binding:String) async {
        guard let connection,let computer=selectedComputer else {return}
        let name="resetCommand:"+computer+":"+binding
        let command=UserDefaults.standard.string(forKey:name) ?? UUID().uuidString
        UserDefaults.standard.set(command,forKey:name)
        do {
            let body=String(data:try JSONSerialization.data(withJSONObject:["confirmed":true,"commandId":command,"accountBinding":binding]),encoding:.utf8)!
            let text=try await request(connection,"/api/usage/codex/redeem-reset",body:body)
            let data=try JSONSerialization.jsonObject(with:Data(text.utf8)) as? [String:Any]
            let outcome=data?["outcome"] as? String ?? "unknown"
            switch outcome {
            case "reset","alreadyRedeemed":resetMessage="Banked reset applied. Waiting for updated usage."
            case "nothingToReset":resetMessage="No usage window needs a reset."
            case "noCredit":resetMessage="No banked reset available."
            default:resetMessage="Reset outcome uncertain. A retry uses the same request ID."
            }
            if outcome != "unknown" {UserDefaults.standard.removeObject(forKey:name)}
            await refreshUsage()
        } catch {resetMessage="Reset could not be confirmed. A retry uses the same request ID."}
    }
    private func listPath(cursor:String?=nil) -> String {
        var components=URLComponents();var items=[URLQueryItem(name:"limit",value:"50")]
        if !searchQuery.isEmpty {items.append(URLQueryItem(name:"query",value:String(searchQuery.prefix(500))))}
        if searchProvider != "All" {items.append(URLQueryItem(name:"provider",value:searchProvider.lowercased()))}
        if let cursor {items.append(URLQueryItem(name:"before",value:cursor))}
        components.queryItems=items
        return "/api/sessions?"+(components.percentEncodedQuery ?? "")
    }
    func search(_ query:String,provider:String) {
        searchQuery=String(query.prefix(500));searchProvider=provider;searchEpoch += 1;searchTask?.cancel()
        hits=[]
        if let old=snapshot {snapshot=BridgeSnapshot(computer:old.computer,sessions:[],nextCursor:nil)}
        searchTask=Task {do {try await Task.sleep(for:.milliseconds(250))} catch {return}
            _=await refresh();let asked=searchEpoch
            guard let connection,!searchQuery.trimmingCharacters(in:.whitespaces).isEmpty,let words=searchQuery.addingPercentEncoding(withAllowedCharacters:.alphanumerics) else {return}
            let found=(try? await request(connection,"/api/search?query="+words)).flatMap {try? BridgeCodec.shared.hits(value:$0)} ?? []
            if asked==searchEpoch {hits=found.filter {searchProvider=="All" || $0.provider==searchProvider.lowercased()}}
        }
    }
    func moreChats() async {
        guard let connection,let cursor=snapshot?.nextCursor,!loadingMoreChats else {return}
        let attempt=epoch;let filter=searchEpoch;loadingMoreChats=true
        defer {loadingMoreChats=false}
        do {
            let text=try await request(connection,listPath(cursor:cursor));let page=try BridgeCodec.shared.snapshot(value:text)
            guard attempt==epoch,filter==searchEpoch else {return}
            var seen=Set<String>();let merged=((snapshot?.sessions ?? [])+page.sessions).filter {seen.insert($0.key).inserted}
            snapshot=BridgeSnapshot(computer:page.computer,sessions:merged,nextCursor:page.nextCursor)
        } catch { }
    }
    private func initialUsage(_ usage:UsageSnapshot) async {
        guard let computer=selectedComputer else {return}
        let center=UNUserNotificationCenter.current();let settings=await center.notificationSettings()
        guard settings.authorizationStatus == .authorized || settings.authorizationStatus == .provisional else {return}
        for account in usage.accounts where !account.stale {
            guard let count=account.resets?.availableCount?.intValue else {continue}
            let identity="initialResets:"+computer+":"+(account.accountBinding ?? account.provider+account.label)
            if UserDefaults.standard.bool(forKey:identity) {continue}
            if count>0 {
                let content=UNMutableNotificationContent();content.title=account.label+": saved resets";content.body="\(count) saved resets available. See Usage.";content.sound = .default;content.userInfo=["computer":computer,"session":"@usage","kind":"reset_available"]
                do {try await center.add(UNNotificationRequest(identifier:identity,content:content,trigger:nil))} catch {continue}
            }
            UserDefaults.standard.set(true,forKey:identity)
        }
    }
    func refreshUsage() async {
        guard let connection else {return};let attempt=epoch
        do {let text=try await request(connection,"/api/usage");let next=try BridgeCodec.shared.usage(value:text);if attempt==epoch {usage=next;await initialUsage(next)}}
        catch { }
    }
    func loadUsageHistory() async {
        await refreshUsage()
        guard let connection else {return};let attempt=epoch
        if let next=try? BridgeCodec.shared.usageHistory(value:try await request(connection,"/api/usage/history")),attempt==epoch {usageHistory=next}
    }
    func loadDetails(_ key:String) async {
        guard let connection else {return};let attempt=epoch
        do {let text=try await request(connection,"/api/sessions/\(key)/details");let next=try BridgeCodec.shared.details(value:text);if attempt==epoch && activeKey==key {details=next}}
        catch { }
    }
    func markRead(_ sequence:Int64) {
        guard let connection,let key=activeKey,online else {return}
        readTask?.cancel();readTask=Task {do {try await Task.sleep(for:.milliseconds(250));_=try await request(connection,"/api/sessions/\(key)/read",body:BridgeCodec.shared.read(sequence:sequence))} catch {}}

    }
    func draftFor(_ key:String) -> String {drafts["\(selectedComputer ?? ""):\(key)"] ?? ""}
    func setDraft(_ key:String,_ value:String) {drafts["\(selectedComputer ?? ""):\(key)"]=String(value.prefix(8000));saveDrafts()}
    private func saveDrafts() {
        draftTask?.cancel();draftTask=Task {do {try await Task.sleep(for:.milliseconds(300));let data=try JSONEncoder().encode(drafts);try ConnectionKeychain.save(String(data:data,encoding:.utf8),account:"drafts")} catch {}}
    }
    private func saveFiles() {if let data=try? JSONEncoder().encode(files) {try? ConnectionKeychain.save(String(data:data,encoding:.utf8),account:"files")}}
    func filesFor(_ key:String) -> [DraftFile] {files["\(selectedComputer ?? ""):\(key)"] ?? []}
    func attach(_ items:[PhotosPickerItem],to key:String) async {
        let attempt=epoch
        delivery="Preparing…"
        for item in items {
            let url=try? await item.loadTransferable(type:PickedMedia.self)?.url
            guard attempt==epoch else {return}
            delivery=nil
            if let url {await attach([url],to:key);try? FileManager.default.removeItem(at:url.deletingLastPathComponent())}
            else {delivery="Could not open one of these. It may still be downloading from iCloud."}
        }
    }
    /// The chat is fixed when the files are picked, so moving to another chat cannot redirect them.
    func attach(_ urls:[URL],to key:String) async {
        let attempt=epoch
        for url in urls where attempt==epoch {await attach(url,to:key)}
    }
    private func attach(_ url:URL,to key:String) async {
        guard let connection,let computer=selectedComputer else {return}
        let scope=computer+":"+key;let attempt=epoch
        guard files[scope,default:[]].count<10 else {delivery="You can attach up to 10 files.";return}
        let access=url.startAccessingSecurityScopedResource();defer {if access {url.stopAccessingSecurityScopedResource()}}
        do {
            let file=try await Task.detached(priority:.utility) {
                let size=try url.resourceValues(forKeys:[.fileSizeKey]).fileSize ?? 0
                guard size<=100*1024*1024 else {throw CocoaError(.fileWriteOutOfSpace)}
                let id=UUID().uuidString
                let path=FileManager.default.urls(for:.cachesDirectory,in:.userDomainMask)[0].appendingPathComponent("upload-"+id)
                try FileManager.default.copyItem(at:url,to:path)
                return DraftFile(id:id,name:url.lastPathComponent,path:path.path,size:Int64(size))
            }.value
            guard attempt==epoch else {try? FileManager.default.removeItem(atPath:file.path);return}
            files[scope,default:[]].append(file);saveFiles()
            await uploadFile(connection,key:key,scope:scope,file:file,attempt:attempt)
        } catch {delivery="Could not open this file. Files must be 100 MB or smaller."}
    }
    private func uploadFile(_ connection:BridgeConnection,key:String,scope:String,file:DraftFile,attempt:Int) async {
        func update(_ status:String,_ progress:Double) {if let index=files[scope]?.firstIndex(where:{$0.id==file.id}) {files[scope]![index].status=status;files[scope]![index].progress=progress;if status != "uploading" {saveFiles()}}}
        func retained() throws {guard computers.contains(where:{$0.id==String(scope.split(separator:":")[0])}) else {throw URLError(.cancelled)}}
        update("uploading",file.progress)
        do {
            try retained()
            let digest=try await Task.detached(priority:.utility) {
                let handle=try FileHandle(forReadingFrom:URL(fileURLWithPath:file.path));defer {try? handle.close()}
                var hash=SHA256()
                while let data=try handle.read(upToCount:65536),!data.isEmpty {hash.update(data:data)}
                return hash.finalize().map {String(format:"%02x",$0)}.joined()
            }.value
            let base="/api/sessions/"+key+"/attachments"
            try retained()
            let text=try await request(connection,base,body:json(["id":file.id,"name":String(file.name.prefix(255)),"size":file.size,"sha256":digest]))
            let result=try JSONSerialization.jsonObject(with:Data(text.utf8)) as? [String:Any]
            var offset=(result?["offset"] as? NSNumber)?.int64Value ?? 0
            while offset<file.size {
                try retained()
                let position=offset
                let data=try await Task.detached(priority:.utility) {
                    let handle=try FileHandle(forReadingFrom:URL(fileURLWithPath:file.path));defer {try? handle.close()}
                    try handle.seek(toOffset:UInt64(position))
                    return try handle.read(upToCount:256*1024) ?? Data()
                }.value
                guard !data.isEmpty else {throw CocoaError(.fileReadCorruptFile)}
                let text=try await request(connection,base+"/"+file.id+"/chunk",body:json(["offset":offset,"data":data.base64EncodedString()]))
                let result=try JSONSerialization.jsonObject(with:Data(text.utf8)) as? [String:Any]
                guard let next=(result?["offset"] as? NSNumber)?.int64Value,next>offset else {throw CocoaError(.fileReadCorruptFile)}
                offset=next;update("uploading",file.size==0 ? 1:Double(offset)/Double(file.size))
            }
            try retained()
            _=try await request(connection,base+"/"+file.id+"/finish",body:"{}")
            update("ready",1)
        } catch {update("failed",0)}
    }
    func retryFile(_ id:String) async {
        guard let connection,let key=activeKey,let computer=selectedComputer else {return}
        let scope=computer+":"+key
        guard let file=files[scope]?.first(where:{$0.id==id}),file.status=="failed" else {return}
        await uploadFile(connection,key:key,scope:scope,file:file,attempt:epoch)
    }
    func removeFile(_ id:String) {
        guard let key=activeKey,let computer=selectedComputer else {return};let scope=computer+":"+key
        guard let file=files[scope]?.first(where:{$0.id==id}) else {return}
        files[scope]?.removeAll {$0.id==id};try? FileManager.default.removeItem(atPath:file.path);saveFiles()
        if let connection {Task {_=try? await request(connection,"/api/sessions/"+key+"/attachments/"+id+"/remove",body:"{}")}}
    }
    func send() async {
        guard let connection, let key=activeKey, online, !sending,
              !uncertainKeys.contains("\(snapshot?.computer.id ?? ""):\(key)") else {return}
        let attachments=filesFor(key)
        guard attachments.allSatisfy({$0.status=="ready"}) else {return}
        let draft=draftFor(key)
        let text=draft.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty && !attachments.isEmpty ? "Please review the attached files.":draft
        guard !text.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty,text.count<=8000 else {return}
        await submit(connection,key:key,path:"/api/sessions/\(key)/messages",body:BridgeCodec.shared.attachmentCommand(text:text,commandId:UUID().uuidString,attachments:attachments.map {$0.id},choice:choices[key]),clearDraft:true)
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
        if clearDraft && ["queued","sent_to_inbox"].contains(outcome) {
            drafts.removeValue(forKey:identity);saveDrafts()
            for file in files[identity] ?? [] {try? FileManager.default.removeItem(atPath:file.path)}
            files.removeValue(forKey:identity);saveFiles()
        }
        await refreshHistory()
    }
}


@MainActor final class BridgeNotificationRouter:NSObject,UNUserNotificationCenterDelegate {
    static let shared=BridgeNotificationRouter()
    weak var store:BridgeStore?
    var apnsToken:String?
    private override init() {super.init();UNUserNotificationCenter.current().delegate=self}
    nonisolated func userNotificationCenter(_ center:UNUserNotificationCenter,didReceive response:UNNotificationResponse,withCompletionHandler completionHandler:@escaping @Sendable ()->Void) {
        let info=response.notification.request.content.userInfo
        let computer=info["computer"] as? String ?? "";let session=info["session"] as? String ?? "";let kind=info["kind"] as? String ?? ""
        let key=session.isEmpty && (kind.hasPrefix("usage") || kind=="reset_available" || kind=="summary") ? "@usage":session
        let requestID=info["request"] as? String
        let choices=info["choices"] as? [String] ?? []
        let index=Int(response.actionIdentifier.replacingOccurrences(of:"choice-",with:""))
        let choice=index.flatMap {choices.indices.contains($0) ? choices[$0]:nil}
        let text=(response as? UNTextInputNotificationResponse)?.userText
        Task {@MainActor in
            if choice != nil || text != nil {await self.store?.notificationAction(computer:computer,key:key,requestID:requestID,choice:choice,text:text)}
            else {await self.store?.openNotification(computer:computer,key:key)}
            completionHandler()
        }
    }
    nonisolated func userNotificationCenter(_ center:UNUserNotificationCenter,willPresent notification:UNNotification,withCompletionHandler completionHandler:@escaping @Sendable (UNNotificationPresentationOptions)->Void) {completionHandler([.banner,.sound])}
}

@MainActor final class BridgeAppDelegate:NSObject,UIApplicationDelegate {
    func application(_ application:UIApplication,didRegisterForRemoteNotificationsWithDeviceToken deviceToken:Data) {
        let token=deviceToken.map {String(format:"%02x",$0)}.joined()
        BridgeNotificationRouter.shared.apnsToken=token
        Task {await BridgeNotificationRouter.shared.store?.registerAPNS(token)}
    }
    func application(_ application:UIApplication,didFailToRegisterForRemoteNotificationsWithError error:Error) {
        BridgeNotificationRouter.shared.store?.pushStatus="Apple push registration unavailable. Foreground alerts still work."
    }
}
