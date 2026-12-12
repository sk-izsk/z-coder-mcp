import SwiftUI
import Shared

@main struct ZCoderApp: App {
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
    @State private var selection:String?
    @State private var compactColumn:NavigationSplitViewColumn = .sidebar
    @State private var setup=false
    @Environment(\.scenePhase) private var phase
    var body:some View {
        TabView {
            NavigationSplitView(preferredCompactColumn:$compactColumn) {
                ZStack {
                    PageBackground()
                    List(selection:$selection) {
                        Section {
                            VStack(alignment:.leading,spacing:8) {
                                Text("Your work,\nwithin reach.").font(.largeTitle.bold())
                                Text("Keep coding on your desktop. Pick up the conversation here.").foregroundStyle(.secondary)
                            }.padding(.vertical,16)
                        }.listRowBackground(Color.clear)
                        if let snapshot=store.snapshot {
                            Section {
                                if store.online {
                                    NavigationLink(value:snapshot.computer.id) {computerRow(snapshot)}
                                } else {computerRow(snapshot)}
                                Button(store.keyRejected ? "Pair again":"Reconnect") {if store.keyRejected {setup=true} else {Task {await store.retry()}}}
                                Button("Remove computer",role:.destructive) {store.disconnect();selection=nil}
                            }
                        }
                        Section {
                            Button("Add computer",systemImage:"plus.circle.fill") {setup=true}.accessibilityIdentifier("addComputer")
                            if store.connecting {ProgressView("Connecting…")}
                            if let error=store.error {Text(error).font(.footnote).foregroundStyle(.secondary)}
                            Text("Local network test · foreground chat\nKeep your Mac awake and your test chats open.").font(.footnote).foregroundStyle(.secondary)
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
            }.tabItem {Label("Computers",systemImage:"desktopcomputer")}
            NavigationStack {UsageView()}.tabItem {Label("Usage",systemImage:"chart.bar")}
        }
        .onAppear {store.setForeground(phase == .active)}
        .task {
            #if DEBUG
            // UI-test process environment only; never bundled credentials or a production bypass.
            if let link=ProcessInfo.processInfo.environment["ZCODER_UI_TEST_CONNECTION"] {await store.connect(link,remember:false)}
            #endif
        }
        .onChange(of:phase) {_,value in store.setForeground(value == .active)}
        .onChange(of:store.snapshot?.computer.id) {_,value in if value==nil {selection=nil}}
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
    @Environment(\.dismiss) private var dismiss
    var body:some View {
        NavigationStack {
            ZStack {
                PageBackground()
                GlassGroup {VStack(alignment:.leading,spacing:20) {
                    Image(systemName:"desktopcomputer.and.arrow.down").font(.largeTitle).foregroundStyle(.tint)
                    Text("Bring your chats along.").font(.title.bold())
                    Text("Open the private mobile setup page on your Mac and paste its connection link. Use the same trusted local network.").foregroundStyle(.secondary)
                    SecureField("Connection link",text:$link).textInputAutocapitalization(.never).autocorrectionDisabled().textFieldStyle(.roundedBorder).accessibilityIdentifier("connectionLink")
                    Toggle("Remember securely on this device",isOn:$remember)
                    if let validation {Text(validation).font(.footnote).foregroundStyle(.red)}
                    Button("Connect") {
                        do {_=try BridgeCodec.shared.connection(link:link);Task {await store.connect(link,remember:remember)};dismiss()}
                        catch {validation="Paste the complete private connection link from your Mac."}
                    }.glassAction().disabled(link.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty).accessibilityIdentifier("confirmConnection")
                }.padding(24).glassPanel().padding(24).frame(maxWidth:560)}
            }.navigationTitle("Connect your Mac").toolbar {Button("Cancel") {dismiss()}}
        }.presentationDetents([.large])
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
                                Text(chat.title).font(.headline).accessibilityIdentifier("chat-\(chat.provider)")
                                Text("\(chat.providerName) · \(chat.project)").font(.caption).foregroundStyle(.secondary)
                                Text(chat.preview.isEmpty ? "Open conversation":chat.preview).font(.subheadline).foregroundStyle(.secondary).lineLimit(2)
                                if !chat.capabilities.sendMessage {Text("Desktop session closed · history available").font(.caption2)}
                            }
                        }.padding(.vertical,8)
                    }.listRowBackground(Color.clear)
                    .swipeActions {Button("Hide",role:.destructive) {removing=chat}}
                    .contextMenu {Button("Hide from this app",role:.destructive) {removing=chat}}
                }
                if chats.isEmpty {Text("No conversations match. Only enrolled test chats appear in this build.").foregroundStyle(.secondary).listRowBackground(Color.clear)}
                if !store.hidden.isEmpty {Button("Restore hidden chats") {store.restore()}.listRowBackground(Color.clear)}
            }.listStyle(.plain).scrollContentBackground(.hidden)
        }
        .navigationTitle("Conversations").searchable(text:$query,prompt:"Projects and chats")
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
    @State private var reconnect=false
    @FocusState private var composerFocused:Bool
    @Environment(\.colorScheme) private var scheme
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    private var pendingQuestion:Bool {store.history?.questions.contains {$0.state=="pending"} ?? false}
    var body:some View {
        ZStack {
            PageBackground()
            if !store.online {OfflineView(store:store,reconnect:{reconnect=true})}
            else {ScrollViewReader {proxy in
                ScrollView {
                    LazyVStack(alignment:.leading,spacing:14) {
                        if store.nextBefore != nil && store.messages.count<600 {Button("Load earlier messages") {followLatest=false;Task {await store.older()}}.frame(maxWidth:.infinity)}
                        if store.loadingHistory {ProgressView().frame(maxWidth:.infinity)}
                        ForEach(store.messages,id:\.id) {message in MessageBubble(message:message,provider:chat.providerName).id(message.id)}
                        ForEach(store.history?.questions ?? [],id:\.id) {request in QuestionPanel(request:request,busy:store.sending) {answers in Task {await store.answer(request,answers:answers)}}}
                        if let error=store.historyError {Text(error).foregroundStyle(.red).font(.footnote)}
                    }.padding(18).frame(maxWidth:820).frame(maxWidth:.infinity)
                }.defaultScrollAnchor(.bottom)
                .simultaneousGesture(DragGesture().onChanged {_ in followLatest=false})
                .onChange(of:store.messages.last?.id) {_,id in
                    guard followLatest,let id else {return}
                    if reduceMotion {proxy.scrollTo(id,anchor:.bottom)} else {withAnimation(.easeOut(duration:0.18)) {proxy.scrollTo(id,anchor:.bottom)}}
                }
                .onChange(of:composerFocused) {_,focused in
                    guard focused,followLatest else {return}
                    Task { @MainActor in
                        // Keep the latest message above the keyboard after its inset settles.
                        try? await Task.sleep(for:.milliseconds(300))
                        guard composerFocused,followLatest,let id=store.messages.last?.id else {return}
                        if reduceMotion {proxy.scrollTo(id,anchor:.bottom)} else {withAnimation(.easeOut(duration:0.18)) {proxy.scrollTo(id,anchor:.bottom)}}
                    }
                }
                .overlay(alignment:.bottomTrailing) {if !followLatest {Button("Latest",systemImage:"arrow.down") {followLatest=true;if let id=store.messages.last?.id {proxy.scrollTo(id,anchor:.bottom)}}.buttonStyle(.bordered).padding()}}
            }}
        }
        .navigationTitle(chat.title).navigationBarTitleDisplayMode(.inline)
        .toolbar {NavigationLink("Details") {ChatDetails(chat:chat,computer:store.snapshot?.computer.name ?? "Mac")}}
        .safeAreaInset(edge:.bottom) {
            if store.online {VStack(spacing:8) {
                if let delivery=store.delivery {Text(delivery).font(.caption).foregroundStyle(.secondary).padding(.horizontal)}
                if store.isUncertain(chat) {
                    Text("Delivery is uncertain. Check the Mac conversation before sending again.").font(.caption).padding(.horizontal)
                    Button("I checked the chat") {store.acknowledgeUncertain(chat)}.font(.caption)
                }
                if !chat.capabilities.sendMessage || pendingQuestion {
                    Text(pendingQuestion ? "Answer the pending question before sending another message.":chat.statusDetail).font(.footnote).foregroundStyle(.secondary).padding()
                } else {
                    HStack(alignment:.bottom,spacing:12) {
                        TextField("Message \(chat.providerName)",text:Binding(get:{store.drafts[chat.key] ?? ""},set:{store.drafts[chat.key]=$0}),axis:.vertical)
                            .lineLimit(1...5).frame(minHeight:44).focused($composerFocused)
                            .contentShape(.rect).onTapGesture {composerFocused=true}.accessibilityIdentifier("messageComposer")
                        Button {Task {await store.send()}} label: {Image(systemName:store.sending ? "ellipsis":"arrow.up").font(.headline).frame(width:44,height:44)}.buttonStyle(.borderedProminent).clipShape(.circle)
                            .accessibilityLabel("Send message").accessibilityIdentifier("sendMessage")
                            .disabled(store.sending || store.isUncertain(chat) || store.historyError != nil || (store.drafts[chat.key] ?? "").trimmingCharacters(in:.whitespacesAndNewlines).isEmpty || (store.drafts[chat.key]?.count ?? 0)>8000)
                    }.padding(.horizontal,16).padding(.vertical,8).glassPanel().padding(.horizontal,14).padding(.bottom,8)
                }
            }}
        }
        .task(id:chat.key) {store.select(chat.key)}
        .onDisappear {if store.activeKey==chat.key {store.select(nil)}}
        .sheet(isPresented:$reconnect) {ConnectionSheet(store:store)}
    }
}

private struct MessageBubble: View {
    let message:BridgeMessage
    let provider:String
    @Environment(\.colorScheme) private var scheme
    var body:some View {
        let outgoing=message.role=="user"
        HStack {
            if outgoing {Spacer(minLength:30)}
            VStack(alignment:.leading,spacing:7) {
                Text(outgoing ? "You":provider).font(.caption2.weight(.semibold)).foregroundStyle(.secondary)
                Text(message.text).font(message.text.contains("```") ? .system(.body,design:.monospaced):.body).textSelection(.enabled)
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
            Label("Needs your answer",systemImage:"questionmark.bubble").font(.headline)
            ForEach(request.questions,id:\.text) {question in
                Text(question.text)
                ForEach(question.options,id:\.self) {option in
                    let selected=selections[question.text,default:[]].contains(option)
                    Button {
                        let old=selections[question.text,default:[]]
                        selections[question.text]=question.multiSelect ? (selected ? old.filter {$0 != option}:old+[option]):[option]
                    } label: {HStack {Image(systemName:selected ? "checkmark.circle.fill":"circle");Text(option);Spacer()}.padding(10)}
                    .buttonStyle(.bordered).disabled(!request.canResolve || busy)
                }
            }
            if request.canResolve {Button("Submit answer") {submit(selections)}.glassAction().disabled(busy || !request.questions.allSatisfy {!selections[$0.text,default:[]].isEmpty})}
            else {Text("Answer this native form in the desktop app.").font(.footnote).foregroundStyle(.secondary)}
        }.padding(20).background(.blue.opacity(0.07),in:.rect(cornerRadius:24))
    }
}

struct ChatDetails: View {
    let chat:BridgeSession
    let computer:String
    var body:some View {
        ZStack {PageBackground();Form {
            Section("Conversation") {LabeledContent("Provider",value:chat.providerName);LabeledContent("Project",value:chat.project);LabeledContent("Computer",value:computer);Text(chat.statusDetail).font(.footnote)}
            Section("Context & tokens") {Text("Unavailable from this bridge. Chat history is live; telemetry is a later connection.")}
            Section("Estimated API-equivalent cost") {Text("Unavailable · Separate from subscription billing")}
        }.scrollContentBackground(.hidden)}.navigationTitle("Chat details")
    }
}
struct UsageView: View {
    var body:some View {
        ZStack {PageBackground();List {
            ForEach(["Claude","Codex"],id:\.self) {name in Section(name) {
                LabeledContent("5-hour window",value:"Unavailable");LabeledContent("Weekly window",value:"Unavailable")
                Text("The chat bridge does not collect account limits yet.").font(.footnote).foregroundStyle(.secondary)
            }}
        }.scrollContentBackground(.hidden)}.navigationTitle("Usage")
    }
}
