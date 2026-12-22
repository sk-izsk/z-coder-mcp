import SwiftUI
import Shared
import UniformTypeIdentifiers

struct ChatView: View {
    @Bindable var store:BridgeStore
    let chat:BridgeSession
    @State private var followLatest=true
    @State private var pickingFile=false
    @State private var showingDetails=false
    @State private var reconnect=false
    @State private var scrollRevision=0
    @FocusState private var composerFocused:Bool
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
        .navigationTitle(chat.title).navigationBarTitleDisplayMode(.inline).toolbarTitleMenu {Text("\(chat.providerName) in \(chat.project)")}
        .toolbar {Button("Details",systemImage:"info.circle") {showingDetails=true}}
        .navigationDestination(isPresented:$showingDetails) {ChatDetails(store:store,chat:chat,computer:store.snapshot?.computer.name ?? "Mac")}
        .safeAreaInset(edge:.bottom) {
            if store.online {VStack(spacing:8) {
                ForEach(store.filesFor(chat.key)) {file in
                    HStack {
                        Text(file.name+", "+(file.status=="uploading" ? "\(Int(file.progress*100))%":file.status)).font(.caption).lineLimit(1)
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
                    }.padding(.horizontal,16).padding(.vertical,8).composerSurface().padding(.horizontal,14).padding(.bottom,8)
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

struct TypingBubble: View {
    let provider:String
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
            .background(Color.panel,in:.rect(cornerRadius:20))
    }
}

private struct MessageBubble: View {
    @State private var expanded=false
    let message:BridgeMessage
    let provider:String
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
            }.padding(16).background(outgoing ? Color.mine:.panel,in:.rect(cornerRadius:20))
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
            HStack(spacing:8) {NeedsYouDot();Text(request.kind=="approval" ? "Permission needed":request.state=="resolution_unknown" ? "Asked on the desktop":"Needs your answer").font(.headline)}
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
            if request.canResolve {Button("Submit answer") {submit(selections)}.primaryAction().disabled(busy || !request.questions.allSatisfy {!selections[$0.text,default:[]].isEmpty})}
            else {Text("Answer this one in the desktop app.").font(.footnote).foregroundStyle(.secondary)}
        }.panel(needsYou:true)
    }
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

