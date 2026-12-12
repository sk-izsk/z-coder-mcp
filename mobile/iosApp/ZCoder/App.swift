import SwiftUI
import Shared
import VisionKit
import AVFoundation
import UniformTypeIdentifiers

@main struct ZCoderApp: App {
    @UIApplicationDelegateAdaptor(BridgeAppDelegate.self) private var appDelegate
    var body: some Scene {WindowGroup {RootView().tint(.blue)}}
}

private struct GlassSurface: ViewModifier {
    @Environment(\.accessibilityReduceTransparency) private var reduceTransparency
    @Environment(\.colorScheme) private var scheme
    func body(content:Content) -> some View {
        let shape=RoundedRectangle(cornerRadius:26,style:.continuous)
        content.background {
            if reduceTransparency {shape.fill(scheme == .dark ? Color(white:0.07):.white)}
            else if #available(iOS 26, *) {Color.clear.glassEffect(.regular,in:shape).allowsHitTesting(false)}
            else {shape.fill(.thinMaterial)}
        }.overlay {shape.strokeBorder(.white.opacity(scheme == .dark ? 0.13:0.55),lineWidth:0.5).allowsHitTesting(false)}
    }
}
private extension View {
    func glassPanel() -> some View {modifier(GlassSurface())}
    @ViewBuilder func glassAction() -> some View {
        if #available(iOS 26, *) {buttonStyle(.glassProminent)} else {buttonStyle(.borderedProminent)}
    }
}
private struct GlassGroup<Content:View>: View {
    let content:Content
    init(@ViewBuilder content:()->Content) {self.content=content()}
    var body:some View {
        if #available(iOS 26, *) {GlassEffectContainer(spacing:16) {content}} else {content}
    }
}
private struct PageBackground: View {
    @Environment(\.colorScheme) private var scheme
    var body:some View {
        (scheme == .dark ? Color.black:Color(red:0.96,green:0.97,blue:0.99)).ignoresSafeArea()
    }
}

struct RootView: View {
    @State private var store=BridgeStore()
    @State private var selectedTab="Computers"
    @State private var selection:String?
    @State private var compactColumn:NavigationSplitViewColumn = .sidebar
    @State private var setup=false
    @Environment(\.scenePhase) private var phase
    var body:some View {
        TabView(selection:$selectedTab) {
            NavigationSplitView(preferredCompactColumn:$compactColumn) {
                ZStack {
                    PageBackground()
                    List {
                        Section {
                            VStack(alignment:.leading,spacing:8) {
                                Text("Your work,\nwithin reach.").font(.largeTitle.bold())
                                Text("Keep coding on your desktop. Pick up the conversation here.").foregroundStyle(.secondary)
                            }.padding(.vertical,16)
                        }.listRowBackground(Color.clear)
                        ForEach(store.computers.sorted {$0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending}) {computer in
                            Section {
                                Button {Task {await store.switchComputer(computer.id);if store.online {selection=computer.id}}} label: {
                                    VStack(alignment:.leading,spacing:8) {
                                        Label(computer.name,systemImage:computer.status=="pair_again" ? "key.fill":"desktopcomputer").font(.headline).accessibilityIdentifier("connectedComputer")
                                        HStack {Circle().fill(computer.status=="online" ? .green:computer.status=="pair_again" ? .orange:.gray).frame(width:8,height:8);Text(computer.status=="online" ? "Online":computer.status=="pair_again" ? "Pair again · key rejected":computer.status=="offline" ? "Offline · waiting for computer":"Checking connection…")}.font(.subheadline)
                                    }.padding(.vertical,10)
                                }
                                if store.selectedComputer==computer.id {Button("Remove computer",role:.destructive) {store.disconnect();selection=nil}}
                            }
                        }
                        Section {
                            Button("Add computer",systemImage:"plus.circle.fill") {setup=true}.accessibilityIdentifier("addComputer")
                            Button("Enable notifications",systemImage:"bell") {Task {await store.allowNotifications()}}
                            Text(store.pushStatus).font(.caption).foregroundStyle(.secondary)
                            if store.connecting {ProgressView("Connecting…")}
                            if let error=store.error {Text(error).font(.footnote).foregroundStyle(.secondary)}
                            Text("Private companion\nKeep the computer awake and its companion running.").font(.footnote).foregroundStyle(.secondary)
                        }.listRowBackground(Color.clear)
                    }.scrollContentBackground(.hidden).navigationTitle("Computers")
                }
            } detail: {
                NavigationStack {
                    if selection != nil, store.snapshot != nil {
                        if store.online {ChatsView(store:store)} else {OfflineView(store:store,reconnect:{setup=true})}
                    } else {
                        ZStack {PageBackground();ContentUnavailableView("Your desktop, connected",systemImage:"bubble.left.and.bubble.right",description:Text("Add your Mac to follow its conversations here."))}
                    }
                }
            }.tabItem {Label("Computers",systemImage:"desktopcomputer")}.tag("Computers")
            NavigationStack {UsageView(store:store)}.tabItem {Label("Usage",systemImage:"chart.bar")}.tag("Usage")
        }
        .onAppear {store.setForeground(phase == .active)}
        .task {
            #if DEBUG
            // UI-test process environment only; never bundled credentials or a production bypass.
            if let link=ProcessInfo.processInfo.environment["ZCODER_UI_TEST_CONNECTION"] {await store.connect(link,remember:false);if let key=ProcessInfo.processInfo.environment["ZCODER_UI_TEST_SESSION"] {store.notificationChat=key}}
            #endif
        }
        .onChange(of:phase) {_,value in store.setForeground(value == .active)}
        .onChange(of:store.snapshot?.computer.id) {_,value in if value==nil {selection=nil}}
        .onChange(of:store.notificationUsage) {_,_ in selectedTab="Usage"}
        .onChange(of:store.notificationChat) {_,key in if key != nil {selection=store.selectedComputer}}
        .onChange(of:selection) {_,value in compactColumn = value == nil ? .sidebar:.detail}
        .onOpenURL {url in
            guard url.scheme=="zcoder",url.host=="connect",let link=URLComponents(url:url,resolvingAgainstBaseURL:false)?.queryItems?.first(where:{$0.name=="link"})?.value else {return}
            Task {await store.connect(link,remember:true)}
        }
        .sheet(isPresented:$setup) {ConnectionSheet(store:store)}
    }
    private func computerRow(_ snapshot:BridgeSnapshot) -> some View {
        VStack(alignment:.leading,spacing:8) {
            Label(snapshot.computer.name,systemImage:store.keyRejected ? "key.fill":"desktopcomputer").font(.headline).accessibilityIdentifier("connectedComputer")
            HStack(spacing:6) {
                Circle().fill(store.online ? .green:store.keyRejected ? .orange:.gray).frame(width:8,height:8).accessibilityHidden(true)
                Text(store.online ? "Online · \(snapshot.sessions.count) conversations":store.keyRejected ? "Pair again":"Offline · reconnecting")
            }.font(.subheadline)
        }.padding(.vertical,10)
    }
}

private struct ConnectionSheet: View {
    @Bindable var store:BridgeStore
    @State private var link=""
    @State private var remember=true
    @State private var validation:String?
    @State private var scanning=false
    @State private var codeMode=false
    @State private var address=""
    @State private var code=""
    @Environment(\.colorScheme) private var scheme
    @Environment(\.dismiss) private var dismiss
    var body:some View {
        NavigationStack {
            ZStack {
                PageBackground()
                ScrollView {VStack(alignment:.leading,spacing:20) {
                    Image(systemName:"desktopcomputer.and.arrow.down").font(.largeTitle).foregroundStyle(.tint)
                    Text("Bring your chats along.").font(.title.bold())
                    Text("Scan the QR displayed on your computer, or paste its private connection link. Use the same trusted local network.").foregroundStyle(.secondary)
                    Button("Scan QR code",systemImage:"qrcode.viewfinder") {
                        Task {
                            guard DataScannerViewController.isSupported else {validation="Camera scanning is unavailable on this device. Paste the connection link instead.";return}
                            let status=AVCaptureDevice.authorizationStatus(for:.video)
                            var allowed=status == .authorized
                            if status == .notDetermined {allowed=await AVCaptureDevice.requestAccess(for:.video)}
                            if allowed && DataScannerViewController.isAvailable {scanning=true}
                            else {validation="Allow camera access in Settings, or paste the connection link instead."}
                        }
                    }.buttonStyle(.bordered)
                    Toggle("Use connection code",isOn:$codeMode)
                    if codeMode {
                        VStack(alignment:.leading,spacing:6) {
                            Text("Computer address").font(.caption).foregroundStyle(.secondary)
                            TextField("Computer address",text:$address,prompt:Text("http://192.168.1.10:47931").foregroundColor(.secondary)).accessibilityLabel("Computer address").accessibilityIdentifier("pairAddress").textInputAutocapitalization(.never).autocorrectionDisabled().textFieldStyle(.roundedBorder)
                        }
                        VStack(alignment:.leading,spacing:6) {
                            Text("6-character code").font(.caption).foregroundStyle(.secondary)
                            TextField("6-character code",text:$code,prompt:Text("AB2CD3").foregroundColor(.secondary)).accessibilityLabel("6-character code").accessibilityIdentifier("pairCode").textInputAutocapitalization(.characters).autocorrectionDisabled().textFieldStyle(.roundedBorder).onChange(of:code) {_,value in code=String(value.uppercased().filter {$0.isLetter || $0.isNumber}.prefix(6))}
                        }
                        Text("Enter the address below your computer's QR. The code expires after five minutes.").font(.caption).foregroundStyle(.secondary)
                    } else {
                        SecureField("Connection link",text:$link).textInputAutocapitalization(.never).autocorrectionDisabled().textFieldStyle(.roundedBorder).accessibilityIdentifier("connectionLink")
                        Toggle("Remember securely on this device",isOn:$remember)
                    }
                    if let validation {Text(validation).font(.footnote).foregroundStyle(.red)}
                    Button("Connect") {
                        if codeMode {Task {if await store.pair(address:address,code:code) {dismiss()} else {validation=store.error}}}
                        else {do {_=try BridgeCodec.shared.connection(link:link);Task {await store.connect(link,remember:remember)};dismiss()}
                        catch {validation="Paste the complete private connection link from your Mac."}}
                    }.glassAction().disabled(codeMode ? code.count != 6 || address.isEmpty:link.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty).accessibilityIdentifier("confirmConnection")
                }.padding(24).background(scheme == .dark ? Color(white:0.07):.white,in:.rect(cornerRadius:26)).overlay {RoundedRectangle(cornerRadius:26).strokeBorder(.primary.opacity(0.12),lineWidth:0.5)}.padding(24).frame(maxWidth:560)}
            }.navigationTitle("Connect your Mac").toolbar {Button("Cancel") {dismiss()}}
        }.presentationDetents([.large])
        .fullScreenCover(isPresented:$scanning) {
            NavigationStack {
                CameraQRScanner {value in
                    do {if value.hasPrefix("zcoder-pair:") {let scanned=try BridgeCodec.shared.pairingScan(value:value);address=scanned.address;code=scanned.code;codeMode=true} else {link=try BridgeCodec.shared.scannedConnection(value:value);codeMode=false};validation=nil}
                    catch {validation="This is not a valid Z Coder connection QR."}
                    scanning=false
                } failed:{validation="Camera scanning is unavailable. Paste the connection link instead.";scanning=false}
                .ignoresSafeArea(edges:.bottom).navigationTitle("Scan your Mac's QR")
                .toolbar {Button("Cancel") {scanning=false}}
            }
        }
    }
}

private struct OfflineView: View {
    let store:BridgeStore
    let reconnect:()->Void
    var body:some View {
        ZStack {PageBackground();VStack(spacing:18) {
            Image(systemName:store.keyRejected ? "key.fill":"desktopcomputer.trianglebadge.exclamationmark").font(.largeTitle)
            Text(store.keyRejected ? "Pair again":"Mac offline").font(.title.bold())
            Text(store.error ?? "Reconnecting. Your draft is preserved; sending is paused.").multilineTextAlignment(.center).foregroundStyle(.secondary)
            Button(store.keyRejected ? "Paste connection link":"Retry connection") {if store.keyRejected {reconnect()} else {Task {await store.retry()}}}.glassAction()
        }.padding(28).glassPanel().padding(24).frame(maxWidth:560)}
    }
}

struct ChatsView: View {
    let store:BridgeStore
    @State private var query=""
    @State private var provider="All"
    @State private var removing:BridgeSession?
    private var chats:[BridgeSession] {
        BridgeCodec.shared.search(sessions:store.snapshot?.sessions ?? [],query:query,provider:provider).filter {!store.hidden.contains("\($0.computerId):\($0.key)")}
    }
    var body:some View {
        ZStack {
            PageBackground()
            List {
                Section {Picker("Provider",selection:$provider) {ForEach(["All","Claude","Codex"],id:\.self) {Text($0)}}.pickerStyle(.segmented)}.listRowBackground(Color.clear)
                ForEach(chats,id:\.key) {chat in
                    NavigationLink {ChatView(store:store,chat:chat)} label: {
                        HStack(alignment:.top,spacing:14) {
                            ProviderBadge(name:chat.providerName)
                            VStack(alignment:.leading,spacing:6) {
                                HStack {Text(chat.title).font(.headline).lineLimit(2).accessibilityIdentifier("chat-\(chat.key)");if chat.unread {Circle().fill(.blue).frame(width:8,height:8).accessibilityLabel("Unread")}}
                                Text("\(chat.providerName) · \(chat.project)").font(.caption).foregroundStyle(.secondary)
                                Text(Date(timeIntervalSince1970:chat.updatedAt),style:.relative).font(.caption2).foregroundStyle(.secondary)
                                Text(chat.preview.isEmpty ? "Open conversation":chat.preview).font(.subheadline).foregroundStyle(.secondary).lineLimit(2)
                                if !chat.capabilities.sendMessage {Text(chat.statusDetail).font(.caption2).lineLimit(2)}
                            }
                        }.padding(.vertical,8)
                    }.listRowBackground(Color.clear)
                    .swipeActions {Button("Hide",role:.destructive) {removing=chat}}
                    .contextMenu {Button("Hide from this app",role:.destructive) {removing=chat}}
                }
                if chats.isEmpty {Text("No conversations match. History may still be indexing.").foregroundStyle(.secondary).listRowBackground(Color.clear)}
                if store.snapshot?.nextCursor != nil {Button(store.loadingMoreChats ? "Loading…":"Load more conversations") {Task {await store.moreChats()}}.disabled(store.loadingMoreChats).listRowBackground(Color.clear)}
                if !store.hidden.isEmpty {Button("Restore hidden chats") {store.restore()}.listRowBackground(Color.clear)}
            }.listStyle(.plain).scrollContentBackground(.hidden)
        }
        .navigationDestination(isPresented:Binding(get:{store.notificationChat != nil},set:{if !$0 {store.notificationChat=nil}})) {
            if let key=store.notificationChat,let chat=store.snapshot?.sessions.first(where:{$0.key==key}) {ChatView(store:store,chat:chat)}
            else {ContentUnavailableView("Conversation unavailable",systemImage:"bubble.left",description:Text("Search for this conversation after history finishes indexing."))}
        }
        .navigationTitle("Conversations").searchable(text:$query,prompt:"Projects and chats")
        .onChange(of:query) {_,_ in store.search(query,provider:provider)}
        .onChange(of:provider) {_,_ in store.search(query,provider:provider)}
        .confirmationDialog("Hide this chat?",isPresented:Binding(get:{removing != nil},set:{if !$0 {removing=nil}}),titleVisibility:.visible) {
            Button("Hide",role:.destructive) {if let removing {store.hide(removing.key)};removing=nil}
            Button("Cancel",role:.cancel) {removing=nil}
        } message: {Text("It stays on your Mac. You can restore hidden chats here.")}
    }
}

private struct ProviderBadge: View {
    let name:String
    var body:some View {Text(name=="Claude" ? "Cl":"Cx").font(.headline).foregroundStyle(.blue).frame(width:46,height:46).background(.blue.opacity(0.12),in:.rect(cornerRadius:16))}
}

struct ChatView: View {
    @Bindable var store:BridgeStore
    let chat:BridgeSession
    @State private var followLatest=true
    @State private var pickingFile=false
    @State private var showingDetails=false
    @State private var reconnect=false
    @State private var scrollRevision=0
    @FocusState private var composerFocused:Bool
    @Environment(\.colorScheme) private var scheme
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    private var pendingQuestion:Bool {store.history?.questions.contains {$0.state=="pending"} ?? false}
    private var working:Bool {store.online && store.historyError==nil && !store.viewingEarlier && !store.hasNewer && store.history?.activity=="working" && !pendingQuestion}
    var body:some View {
        let chat=store.activeSession?.key==self.chat.key ? store.activeSession! : self.chat
        ZStack {
            PageBackground()
            if !store.online {OfflineView(store:store,reconnect:{reconnect=true})}
            else {
                ChatScroller(target:ChatScrollTarget(chat:chat.key,message:store.messages.last?.id,text:store.messages.last?.text,question:store.history?.questions.last?.id,working:working,loading:store.loadingHistory,follow:followLatest && !store.viewingEarlier && !store.hasNewer,revision:scrollRevision),following:{followLatest=$0}) {
                    LazyVStack(alignment:.leading,spacing:14) {
                        if store.nextBefore != nil {Button("Load earlier messages") {followLatest=false;Task {await store.older()}}.frame(maxWidth:.infinity)}
                        if store.loadingHistory {ProgressView().frame(maxWidth:.infinity)}
                        if store.history?.partial==true {Text("Some transcript data is incomplete or still syncing.").font(.caption).foregroundStyle(.secondary)}
                        ForEach(store.messages,id:\.id) {message in MessageBubble(message:message,provider:chat.providerName).id(message.id).onAppear {store.markRead(message.sequence)}}
                        ForEach(store.history?.questions ?? [],id:\.id) {request in QuestionPanel(request:request,busy:store.sending) {answers in Task {await store.answer(request,answers:answers)}}}
                        if working {TypingBubble(provider:chat.providerName).id("typing")}
                        if let error=store.historyError {Text(error).foregroundStyle(.red).font(.footnote)}
                        Color.clear.frame(height:1).id("conversationBottom")
                    }.scrollTargetLayout().padding(18).frame(maxWidth:820).frame(maxWidth:.infinity)
                }
                .onChange(of:composerFocused) {_,focused in if focused && followLatest {scrollRevision += 1}}
                .overlay(alignment:.bottomTrailing) {
                    if !followLatest || store.viewingEarlier || store.hasNewer {
                        Button("Latest",systemImage:"arrow.down") {followLatest=true;Task {await store.latest();scrollRevision += 1}}.buttonStyle(.bordered).padding()
                    }
                }
            }
        }
        .navigationTitle(chat.title).navigationBarTitleDisplayMode(.inline)
        .toolbar {Button("Details") {showingDetails=true}}
        .navigationDestination(isPresented:$showingDetails) {ChatDetails(store:store,chat:chat,computer:store.snapshot?.computer.name ?? "Mac")}
        .safeAreaInset(edge:.bottom) {
            if store.online {VStack(spacing:8) {
                ForEach(store.filesFor(chat.key)) {file in
                    HStack {
                        Text(file.name+" · "+(file.status=="uploading" ? "\(Int(file.progress*100))%":file.status)).font(.caption).lineLimit(1)
                        Spacer()
                        if file.status=="failed" {Button("Retry") {Task {await store.retryFile(file.id)}}}
                        Button("Remove") {store.removeFile(file.id)}.disabled(file.status=="uploading")
                    }.padding(.horizontal)
                }
                if let delivery=store.delivery {Text(delivery).font(.caption).foregroundStyle(.secondary).padding(.horizontal)}
                if store.isUncertain(chat) {
                    Text("Delivery is uncertain. Check the Mac conversation before sending again.").font(.caption).padding(.horizontal)
                    Button("I checked the chat") {store.acknowledgeUncertain(chat)}.font(.caption)
                }
                if !chat.capabilities.sendMessage || pendingQuestion {
                    Text(pendingQuestion ? "Answer the pending question before sending another message.":chat.statusDetail).font(.footnote).foregroundStyle(.secondary).padding()
                } else {
                    HStack(alignment:.bottom,spacing:12) {
                        Button {pickingFile=true} label: {Image(systemName:"paperclip").frame(width:44,height:44)}.accessibilityLabel("Attach a file").disabled(store.sending)
                        TextField("Message \(chat.providerName)",text:Binding(get:{store.draftFor(chat.key)},set:{store.setDraft(chat.key,$0)}),axis:.vertical)
                            .lineLimit(1...5).frame(minHeight:44).focused($composerFocused)
                            .contentShape(.rect).onTapGesture {composerFocused=true}.accessibilityIdentifier("messageComposer")
                        Button {Task {await store.send()}} label: {Image(systemName:store.sending ? "ellipsis":"arrow.up").font(.headline).frame(width:44,height:44)}.buttonStyle(.borderedProminent).clipShape(.circle)
                            .accessibilityLabel("Send message").accessibilityIdentifier("sendMessage")
                            .disabled(store.sending || store.isUncertain(chat) || store.historyError != nil || (store.draftFor(chat.key).trimmingCharacters(in:.whitespacesAndNewlines).isEmpty && store.filesFor(chat.key).isEmpty) || store.filesFor(chat.key).contains {$0.status != "ready"} || store.draftFor(chat.key).count>8000)
                    }.padding(.horizontal,16).padding(.vertical,8).glassPanel().padding(.horizontal,14).padding(.bottom,8)
                }
            }}
        }
        .fileImporter(isPresented:$pickingFile,allowedContentTypes:[.item],allowsMultipleSelection:false) {result in
            if case .success(let urls)=result,let url=urls.first {Task {await store.attach(url)}}
        }
        .task(id:chat.key) {if store.activeKey != chat.key {store.select(chat.key)}}
        .onDisappear {if !showingDetails && store.activeKey==chat.key {store.select(nil)}}
        .sheet(isPresented:$reconnect) {ConnectionSheet(store:store)}
    }
}

private struct ChatScrollTarget: Equatable {
    let chat:String
    let message:String?
    let text:String?
    let question:String?
    let working:Bool
    let loading:Bool
    let follow:Bool
    let revision:Int
}

private struct ChatScroller<Content:View>: View {
    let target:ChatScrollTarget
    let following:(Bool)->Void
    @ViewBuilder let content:()->Content
    var body:some View {
        if #available(iOS 18, *) {ModernChatScroller(target:target,following:following,content:content)}
        else {
            ScrollViewReader {proxy in
                ScrollView {content()}.defaultScrollAnchor(.bottom)
                    .modifier(ChatScrollTracking(following:following))
                    .task(id:target) {
                        guard target.follow,!target.loading else {return}
                        await Task.yield()
                        proxy.scrollTo(target.question ?? target.message ?? "conversationBottom",anchor:.bottom)
                        try? await Task.sleep(for:.milliseconds(80))
                        guard !Task.isCancelled else {return}
                        proxy.scrollTo(target.question ?? target.message ?? "conversationBottom",anchor:.bottom)
                    }
            }
        }
    }
}

@available(iOS 18, *)
private struct ModernChatScroller<Content:View>: View {
    let target:ChatScrollTarget
    let following:(Bool)->Void
    @ViewBuilder let content:()->Content
    @State private var position=ScrollPosition(edge:.bottom)
    var body:some View {
        ScrollView {content()}
            .scrollPosition($position)
            .defaultScrollAnchor(.bottom,for:.initialOffset)
            .defaultScrollAnchor(target.follow ? .bottom:nil,for:.sizeChanges)
            .modifier(ChatScrollTracking(following:following))
            .onScrollGeometryChange(for:CGSize.self) {$0.contentSize} action: {_,size in
                guard target.follow,!target.loading,size.height>0 else {return}
                let anchor=target.working ? "typing":target.question ?? target.message ?? "conversationBottom"
                position.scrollTo(id:anchor,anchor:.bottom)
            }
            .task(id:target) {
                guard target.follow,!target.loading else {return}
                await Task.yield()
                let anchor=target.working ? "typing":target.question ?? target.message ?? "conversationBottom"
                position.scrollTo(id:anchor,anchor:.bottom)
                try? await Task.sleep(for:.milliseconds(80))
                guard !Task.isCancelled else {return}
                position.scrollTo(id:anchor,anchor:.bottom)
            }
    }
}

private struct ChatScrollTracking: ViewModifier {
    let following:(Bool)->Void
    @State private var userScrolling=false
    func body(content:Content) -> some View {
        if #available(iOS 18, *) {
            content.onScrollPhaseChange {old,new,context in
                let interacting=new == .tracking || new == .interacting || new == .decelerating
                if interacting || userScrolling && new == .idle {
                    let geometry=context.geometry
                    following(geometry.visibleRect.maxY >= geometry.contentSize.height-56)
                }
                userScrolling=interacting
            }.onScrollGeometryChange(for:Bool.self) {geometry in
                geometry.visibleRect.maxY >= geometry.contentSize.height-56
            } action: {_,atBottom in if userScrolling {following(atBottom)}}
        } else {
            content.simultaneousGesture(DragGesture().onChanged {value in if value.translation.height>0 {following(false)}})
        }
    }
}

private struct TypingBubble: View {
    let provider:String
    @Environment(\.colorScheme) private var scheme
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.scenePhase) private var phase
    var body:some View {
        VStack(alignment:.leading,spacing:5) {
            Text(provider).font(.caption).foregroundStyle(.secondary)
            if reduceMotion || phase != .active {dots(time:nil)}
            else {TimelineView(.animation(minimumInterval:1.0/30)) {context in dots(time:context.date.timeIntervalSinceReferenceDate)}}
        }.accessibilityElement(children:.ignore).accessibilityLabel("\(provider) is working").accessibilityIdentifier("typingBubble")
    }
    private func lift(time:TimeInterval?,index:Int) -> Double {
        guard let time else {return 0}
        let progress=time/1.2-Double(index)*0.15
        return max(0.0,sin(progress*2.0*Double.pi))
    }
    private func dots(time:TimeInterval?) -> some View {
        HStack(spacing:6) {
            ForEach(0..<3) {index in
                let lift=lift(time:time,index:index)
                Circle().fill(.secondary).frame(width:8,height:8).opacity(0.55+0.45*lift).offset(y:-4*lift).frame(height:18)
            }
        }.padding(.horizontal,18).padding(.vertical,12)
            .background(scheme == .dark ? Color(white:0.09):Color(white:0.93),in:.rect(cornerRadius:20))
    }
}

private struct MessageBubble: View {
    @State private var expanded=false
    let message:BridgeMessage
    let provider:String
    @Environment(\.colorScheme) private var scheme
    var body:some View {
        let outgoing=message.role=="user"
        let long=message.text.utf8.count>8000
        let visible=expanded || !long ? message.text:String(message.text.prefix(8000))+"…"
        HStack {
            if outgoing {Spacer(minLength:30)}
            VStack(alignment:.leading,spacing:7) {
                Text(outgoing ? "You":provider).font(.caption2.weight(.semibold)).foregroundStyle(.secondary)
                Text(visible).accessibilityIdentifier("message-"+message.id).font(visible.contains("```") ? .system(.body,design:.monospaced):.body).textSelection(.enabled)
                if long {HStack {Button(expanded ? "Show less":"Expand message") {expanded.toggle()};Button("Copy full text") {UIPasteboard.general.string=message.text}}.font(.caption)}
            }.padding(16).background(outgoing ? (scheme == .dark ? Color(red:0.055,green:0.12,blue:0.23):Color.blue.opacity(0.11)):(scheme == .dark ? Color(white:0.065):Color.white),in:.rect(cornerRadius:22))
            if !outgoing {Spacer(minLength:20)}
        }
    }
}

private struct QuestionPanel: View {
    let request:BridgeRequest
    let busy:Bool
    let submit:([String:[String]])->Void
    @State private var selections:[String:[String]]=[:]
    var body:some View {
        VStack(alignment:.leading,spacing:14) {
            Label(request.kind=="approval" ? "Permission needed · review carefully":request.state=="resolution_unknown" ? "Desktop question · status unknown":"Needs your answer",systemImage:request.kind=="approval" ? "lock.shield":"questionmark.bubble").font(.headline)
            ForEach(request.questions,id:\.text) {question in
                Text(question.text)
                ForEach(question.options,id:\.self) {option in
                    let selected=selections[question.text,default:[]].contains(option)
                    Button {
                        let old=selections[question.text,default:[]]
                        selections[question.text]=question.multiSelect ? (selected ? old.filter {$0 != option}:old+[option]):[option]
                    } label: {HStack {Image(systemName:selected ? "checkmark.circle.fill":"circle");VStack(alignment:.leading,spacing:4) {Text(option);if let detail=question.descriptions[option],!detail.isEmpty {Text(detail).font(.caption).foregroundStyle(.secondary)}}.multilineTextAlignment(.leading);Spacer()}.padding(10)}
                    .buttonStyle(.bordered).disabled(!request.canResolve || busy)
                }
            }
            if request.canResolve {Button("Submit answer") {submit(selections)}.glassAction().disabled(busy || !request.questions.allSatisfy {!selections[$0.text,default:[]].isEmpty})}
            else {Text("Answer this native form in the desktop app.").font(.footnote).foregroundStyle(.secondary)}
        }.padding(20).background(.blue.opacity(0.07),in:.rect(cornerRadius:24))
    }
}

private func metric(_ number:NSNumber?) -> String {number.map {NumberFormatter.localizedString(from:$0,number:.decimal)} ?? "Unavailable"}
private func localTime(_ value:String?) -> String {
    guard let value else {return "Unavailable"}
    let formatter=ISO8601DateFormatter();formatter.formatOptions=[.withInternetDateTime,.withFractionalSeconds]
    let date=formatter.date(from:value) ?? ISO8601DateFormatter().date(from:value)
    return date?.formatted(date:.abbreviated,time:.shortened) ?? value
}
struct ChatDetails: View {
    @Environment(\.scenePhase) private var phase
    let store:BridgeStore
    let chat:BridgeSession
    let computer:String
    var body:some View {
        let data=store.details
        ZStack {PageBackground();Form {
            Section("Conversation") {LabeledContent("Provider",value:chat.providerName);LabeledContent("Project",value:chat.project);LabeledContent("Computer",value:computer);LabeledContent("Model",value:data?.model ?? chat.model ?? "Unavailable");Text(chat.statusDetail).font(.footnote)}
            Section("Context window") {
                LabeledContent("Used tokens",value:metric(data?.context.usedTokens))
                LabeledContent(data?.context.windowSource=="model_specification" ? "Model maximum":"Capacity",value:metric(data?.context.windowTokens))
                Text(data?.context.measurement ?? "Unavailable").font(.caption).foregroundStyle(.secondary)
            }
            Section("Token usage") {
                LabeledContent("Input",value:metric(data?.tokens.input));LabeledContent("Output",value:metric(data?.tokens.output))
                LabeledContent("Cache read",value:metric(data?.tokens.cacheRead));LabeledContent("Cache write",value:metric(data?.tokens.cacheWrite))
                LabeledContent("Reasoning",value:metric(data?.tokens.reasoning));LabeledContent("Provider total",value:metric(data?.tokens.total))
                Text(data?.coverage ?? "Loading provider diagnostics…").font(.caption).foregroundStyle(.secondary)
            }
            Section(data?.cost.label ?? "Estimated cost") {
                Text(data?.cost.amount.map {$0.doubleValue.formatted(.currency(code:data?.cost.currency ?? "USD"))} ?? data?.cost.minimum.map {String(format:"USD %.4f – %.4f",$0.doubleValue,data?.cost.maximum?.doubleValue ?? $0.doubleValue)} ?? "Unavailable")
                Text(data?.cost.coverage.isEmpty == false ? data!.cost.coverage:"Separate from subscription billing.").font(.caption).foregroundStyle(.secondary)
                LabeledContent("Measured",value:localTime(data?.observedAt))
            }
        }.scrollContentBackground(.hidden)}.navigationTitle("Chat details").task {while !Task.isCancelled {if phase == .active {await store.loadDetails(chat.key)};do {try await Task.sleep(for:.seconds(5))} catch {return}}}
    }
}
struct UsageView: View {
    let store:BridgeStore
    @State private var confirm=false
    @State private var resetBinding:String?
    @Environment(\.openURL) private var openURL
    var body:some View {
        ZStack {PageBackground();List {
            if let message=store.resetMessage {Text(message)}
            if (store.usage?.accounts ?? []).isEmpty {Section {Text("Connect a computer with a supported account-usage source.").foregroundStyle(.secondary)}}
            ForEach(Array((store.usage?.accounts ?? []).enumerated()),id:\.offset) {_,account in
                Section(account.label) {
                    if let plan=account.plan {Text(plan).font(.caption).foregroundStyle(.secondary)}
                    if account.stale || !store.online {Text("Stale · showing last-known usage").foregroundStyle(.orange)}
                    ForEach(account.windows,id:\.id) {window in
                        VStack(alignment:.leading,spacing:8) {
                            Text(window.label).font(.headline)
                            if let used=window.usedPercent {Text("\(metric(used))% used · \(metric(window.remainingPercent))% remaining");ProgressView(value:used.doubleValue,total:100)}
                            else {Text("Unavailable").foregroundStyle(.secondary)}
                            Text("Resets: \(localTime(window.resetsAt))").font(.caption).foregroundStyle(.secondary)
                        }.padding(.vertical,6)
                    }
                    if let resets=account.resets {
                        Text(resets.availableCount.map {"\($0) banked resets available"} ?? "Banked reset availability unknown")
                        ForEach(resets.credits.filter {$0.status=="available"},id:\.id) {credit in Text("\(credit.title) · expires \(localTime(credit.expiresAt))").font(.caption)}
                        if (resets.availableCount?.intValue ?? 0)>0 && !account.stale && store.online,let binding=account.accountBinding {Button("Review saved reset") {resetBinding=binding;confirm=true}}
                    }
                    Button("Open official Usage & offers") {if let url=URL(string:account.provider=="claude" ? "https://claude.ai/settings/usage":"https://chatgpt.com/codex/settings/usage") {openURL(url)}}
                    Text("\(account.source) · \(localTime(account.sourceUpdatedAt))").font(.caption2).foregroundStyle(.secondary)
                }
            }
        }.scrollContentBackground(.hidden)}.navigationTitle("Usage").task {await store.refreshUsage()}
        .confirmationDialog("Use one saved Codex reset?",isPresented:$confirm,titleVisibility:.visible) {Button("Use saved reset") {Task {if let resetBinding {await store.redeemReset(resetBinding)}}}} message: {Text("This consumes one banked reset when eligible. It does not buy a reset.")}
    }
}

private struct CameraQRScanner: UIViewControllerRepresentable {
    let found:(String)->Void
    let failed:()->Void
    func makeCoordinator() -> Coordinator {Coordinator(found:found,failed:failed)}
    func makeUIViewController(context:Context) -> DataScannerViewController {
        let controller=DataScannerViewController(recognizedDataTypes:[.barcode(symbologies:[.qr])],qualityLevel:.balanced,recognizesMultipleItems:false,isHighFrameRateTrackingEnabled:false,isPinchToZoomEnabled:true,isGuidanceEnabled:true,isHighlightingEnabled:true)
        controller.delegate=context.coordinator
        DispatchQueue.main.async {do {try controller.startScanning()} catch {failed()}}
        return controller
    }
    func updateUIViewController(_ controller:DataScannerViewController,context:Context) {}
    static func dismantleUIViewController(_ controller:DataScannerViewController,coordinator:Coordinator) {controller.stopScanning()}
    @MainActor final class Coordinator:NSObject,DataScannerViewControllerDelegate {
        let found:(String)->Void;let failed:()->Void;private var handled=false
        init(found:@escaping (String)->Void,failed:@escaping ()->Void) {self.found=found;self.failed=failed}
        func dataScanner(_ dataScanner:DataScannerViewController,didAdd addedItems:[RecognizedItem],allItems:[RecognizedItem]) {
            guard !handled else {return}
            for item in addedItems {if case .barcode(let barcode)=item,let value=barcode.payloadStringValue {handled=true;dataScanner.stopScanning();found(value);return}}
        }
        func dataScanner(_ dataScanner:DataScannerViewController,becameUnavailableWithError error:DataScannerViewController.ScanningUnavailable) {guard !handled else {return};handled=true;failed()}
    }
}
