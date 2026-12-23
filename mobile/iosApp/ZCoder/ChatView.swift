import SwiftUI
import Shared
import PhotosUI
import UniformTypeIdentifiers

struct ChatView: View {
    @Bindable var store:BridgeStore
    let chat:BridgeSession
    @State private var followLatest=true
    @State private var pickingFile=false
    @State private var pickingMedia=false
    @State private var takingMedia=false
    @State private var media:[PhotosPickerItem]=[]
    @State private var showingDetails=false
    @State private var showingChanges=false
    @State private var stopping=false
    @State private var reconnect=false
    @State private var scrollRevision=0
    @FocusState private var composerFocused:Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    private var pendingQuestion:Bool {store.history?.questions.contains {$0.state=="pending"} ?? false}
    private var working:Bool {store.online && store.historyError==nil && !store.viewingEarlier && !store.hasNewer && store.history?.activity=="working" && !pendingQuestion}
    private struct Row:Identifiable {let id:String;let message:BridgeMessage?;let steps:[BridgeStep]}
    /// Activity sits under the message it followed.
    private var timeline:[Row] {
        let groups=Dictionary(grouping:store.steps,by:\.after);let first=store.messages.first?.sequence ?? .max
        let early=store.nextBefore==nil ? groups.keys.filter {$0<first}.sorted().map {Row(id:"steps:\($0)",message:nil,steps:groups[$0]!)}:[]
        return early+store.messages.flatMap {message in [Row(id:message.id,message:message,steps:[])]+(groups[message.sequence].map {[Row(id:"steps:\(message.sequence)",message:nil,steps:$0)]} ?? [])}
    }
    private func addToDraft(_ prompt:String) {let old=store.draftFor(chat.key);store.setDraft(chat.key,old.isEmpty ? prompt:old+"\n"+prompt)}
    var body:some View {
        let chat=store.activeSession?.key==self.chat.key ? store.activeSession! : self.chat
        ZStack {
            PageBackground()
            if !store.online {OfflineView(store:store,reconnect:{reconnect=true})}
            else {
                ChatScroller(target:ChatScrollTarget(chat:chat.key,message:timeline.last?.id,text:store.messages.last?.text,focus:store.focus.flatMap {at in store.messages.first {$0.sequence==at}?.id},question:store.history?.questions.last?.id,working:working,loading:store.loadingHistory,follow:followLatest && !store.viewingEarlier && !store.hasNewer,revision:scrollRevision),following:{followLatest=$0}) {
                    LazyVStack(alignment:.leading,spacing:14) {
                        if store.nextBefore != nil {Button("Load earlier messages") {followLatest=false;Task {await store.older()}}.frame(maxWidth:.infinity)}
                        if store.loadingHistory {ProgressView().frame(maxWidth:.infinity)}
                        if store.history?.partial==true {Text("Some transcript data is incomplete or still syncing.").font(.caption).foregroundStyle(.secondary)}
                        let rows=timeline
                        ForEach(rows) {row in
                            if let message=row.message {MessageBubble(message:message,provider:chat.providerName,found:message.sequence==store.focus,image:store.image).onAppear {store.markRead(message.sequence)}}
                            else {ActivityView(steps:row.steps,working:working && row.id==rows.last?.id)}
                        }
                        ForEach(store.history?.questions ?? [],id:\.id) {request in RequestCard(request:request,busy:store.answering.contains(request.id)) {answers,text in Task {await store.respond(store.selectedComputer ?? "",chat.key,request.id,answers,text)}}}
                        if working {
                            HStack(alignment:.bottom,spacing:12) {
                                TypingBubble(provider:chat.providerName)
                                if chat.capabilities.stop {Button("Stop",systemImage:"stop.fill") {stopping=true}.buttonStyle(.bordered).tint(.danger)}
                                else {Text(chat.provider=="claude" ? "Send a message to redirect it. Stop it in the desktop app.":"Stop it in the Codex app on your Mac.").font(.footnote).foregroundStyle(.secondary)}
                            }.id("typing")
                        }
                        if let error=store.historyError {Text(error).foregroundStyle(Color.danger).font(.footnote)}
                        Color.clear.frame(height:1).id("conversationBottom")
                    }.scrollTargetLayout().padding(18).frame(maxWidth:820).frame(maxWidth:.infinity)
                }
                .onChange(of:composerFocused) {_,focused in if focused && followLatest {scrollRevision += 1}}
                .overlay(alignment:.bottomTrailing) {
                    if !followLatest || store.viewingEarlier || store.hasNewer {
                        Button("Latest",systemImage:"arrow.down") {followLatest=true;Task {await store.latest();scrollRevision += 1}}.padding(.horizontal,14).frame(minHeight:44).background(Color.panel,in:.capsule).overlay {Capsule().strokeBorder(Color.iris.opacity(0.4))}.padding()
                    }
                }
            }
        }
        .navigationTitle(chat.title).navigationBarTitleDisplayMode(.inline).toolbarTitleMenu {Text("\(chat.providerName) in \(chat.project)")}
        .toolbar {
            Button("Changed files",systemImage:"plusminus") {showingChanges=true}
            Button("Details",systemImage:"info.circle") {showingDetails=true}
        }
        .navigationDestination(isPresented:$showingChanges) {ChangesView(store:store,chat:chat)}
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
                    Text(pendingQuestion ? "Answer the pending question before sending another message.":chat.statusDetail).font(.footnote).foregroundStyle(.secondary).padding().frame(maxWidth:.infinity).background(Color.page)
                } else {
                    ModelPicker(store:store,chat:chat).frame(maxWidth:.infinity,alignment:.leading).padding(.horizontal,18)
                    HStack(alignment:.bottom,spacing:12) {
                        let draft=store.draftFor(chat.key).trimmingCharacters(in:.whitespacesAndNewlines)
                        Menu {
                            if UIImagePickerController.isSourceTypeAvailable(.camera) {Button("Take a photo or video",systemImage:"camera") {Task {await closeKeyboard();takingMedia=true}}}
                            Button("Choose photos or videos",systemImage:"photo.on.rectangle") {pickingMedia=true}
                            Button("Browse files",systemImage:"folder") {pickingFile=true}
                            if !draft.isEmpty && !store.prompts.contains(draft) {Button("Save this message as a prompt",systemImage:"bookmark") {store.prompts.insert(draft,at:0)}}
                            if !store.prompts.isEmpty {
                                Section("Saved prompts") {ForEach(store.prompts,id:\.self) {prompt in Button(String(prompt.prefix(80))) {addToDraft(prompt)}}}
                                Menu("Delete a prompt",systemImage:"trash") {ForEach(store.prompts,id:\.self) {prompt in Button(String(prompt.prefix(80)),role:.destructive) {store.prompts.removeAll {$0==prompt}}}}
                            }
                        } label: {Image(systemName:"plus").frame(width:44,height:44)}.accessibilityLabel("Attach something or use a saved prompt").disabled(store.sending)
                        TextField("Message \(chat.providerName)",text:Binding(get:{store.draftFor(chat.key)},set:{store.setDraft(chat.key,$0)}),axis:.vertical)
                            .lineLimit(1...5).frame(minHeight:44).focused($composerFocused)
                            .contentShape(.rect).onTapGesture {composerFocused=true}.accessibilityIdentifier("messageComposer")
                        Button {Task {await store.send()}} label: {Image(systemName:store.sending ? "ellipsis":"arrow.up").font(.headline).frame(width:44,height:44)}.buttonStyle(.borderedProminent).tint(.action).clipShape(.circle).keyboardShortcut(.return)
                            .accessibilityLabel("Send message").accessibilityIdentifier("sendMessage")
                            .disabled(store.sending || store.isUncertain(chat) || store.historyError != nil || (store.draftFor(chat.key).trimmingCharacters(in:.whitespacesAndNewlines).isEmpty && store.filesFor(chat.key).isEmpty) || store.filesFor(chat.key).contains {$0.status != "ready"} || store.draftFor(chat.key).count>8000)
                    }.padding(.horizontal,16).padding(.vertical,8).composerSurface().padding(.horizontal,14).padding(.bottom,8)
                }
            }}
        }
        .confirmationDialog("Stop this chat?",isPresented:$stopping,titleVisibility:.visible) {Button("Stop",role:.destructive) {Task {await store.stop(chat.key)}}} message: {
            Text("Changes it already made stay. You can send another message to carry on.")
        }
        .fileImporter(isPresented:$pickingFile,allowedContentTypes:[.item],allowsMultipleSelection:true) {result in
            if case .success(let urls)=result {Task {await store.attach(urls,to:chat.key)}}
        }
        // Compatible turns HEIC into JPEG, which both agents can open.
        .photosPicker(isPresented:$pickingMedia,selection:$media,maxSelectionCount:10,matching:.any(of:[.images,.videos]),preferredItemEncoding:.compatible)
        .onChange(of:media) {_,items in
            guard !items.isEmpty else {return}
            media=[];Task {await store.attach(items,to:chat.key)}
        }
        .fullScreenCover(isPresented:$takingMedia) {
            CameraView {url in takingMedia=false;if let url {Task {await store.attach([url],to:chat.key)}}}.ignoresSafeArea()
        }
        .onChange(of:store.focus,initial:true) {_,at in if at != nil {followLatest=false}}
        .task(id:chat.key) {if store.activeKey != chat.key {store.select(chat.key)}}
        .onDisappear {if !showingDetails && !showingChanges && store.activeKey==chat.key {store.select(nil)}}
        .sheet(isPresented:$reconnect) {ConnectionSheet(store:store)}
    }
}

private struct ModelPicker: View {
    let store:BridgeStore
    let chat:BridgeSession
    var body:some View {
        let options=store.launch ?? LaunchOptions(projects:[],claude:[],codex:[])
        let choice=(chat.capabilities.changeModel ? store.choices[chat.key]:nil) ?? options.current(chat:chat)
        let label=options.label(chat:chat,choice:choice)
        Menu {
            if !chat.capabilities.changeModel {Text("This chat belongs to the desktop app. Change its model there.")}
            else if store.launch==nil {Text(store.startNote ?? "Loading models…")}
            else {
                // Toggles, because a picker inside a menu drops its section heading.
                Section("Model") {ForEach(options.models(provider:chat.provider),id:\.id) {model in
                    Toggle(model.name,isOn:Binding(get:{model.id==choice.model},set:{_ in store.choices[chat.key]=options.switch(provider:chat.provider,choice:choice,model:model.id)}))
                }}
                let efforts=options.efforts(provider:chat.provider,model:choice.model)
                if !efforts.isEmpty {
                    Section("Effort") {ForEach(efforts,id:\.self) {effort in
                        Toggle(BridgeCodec.shared.effortName(value:effort),isOn:Binding(get:{effort==choice.effort},set:{_ in store.choices[chat.key]=ModelChoice(model:choice.model,effort:effort)}))
                    }}
                }
            }
        } label: {HStack(spacing:4) {Text(label);Image(systemName:"chevron.down").imageScale(.small)}.font(.footnote.weight(.medium)).frame(minHeight:44).contentShape(.rect)}
        .menuOrder(.fixed).accessibilityLabel("Model: "+label).accessibilityIdentifier("modelPicker")
        .task(id:chat.key) {if store.launch==nil {await store.loadLaunch()}}
    }
}

private struct ChatScrollTarget: Equatable {
    let chat:String
    let message:String?
    let text:String?
    let focus:String?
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
                    .task(id:target.focus) {if let focus=target.focus {await Task.yield();proxy.scrollTo(focus,anchor:.top)}}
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
            .task(id:target.focus) {if let focus=target.focus {await Task.yield();position.scrollTo(id:focus,anchor:.top)}}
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
    let found:Bool
    let image:(String) async -> UIImage?
    var body:some View {
        let outgoing=message.role=="user"
        let long=message.text.utf8.count>8000
        let visible=expanded || !long ? message.text:String(message.text.prefix(8000))+"…"
        HStack {
            if outgoing {Spacer(minLength:30)}
            VStack(alignment:.leading,spacing:7) {
                Text(outgoing ? "You":provider).font(.caption2.weight(.semibold)).foregroundStyle(.secondary)
                MessageBody(text:visible,outgoing:outgoing,image:image).accessibilityIdentifier("message-"+message.id)
                if long {HStack {Button(expanded ? "Show less":"Expand message") {expanded.toggle()};Button("Copy full text") {UIPasteboard.general.string=message.text}}.font(.caption)}
            }.padding(16).background(outgoing ? Color.mine:.panel,in:.rect(cornerRadius:20))
                .overlay {if found {RoundedRectangle(cornerRadius:20).strokeBorder(Color.iris,lineWidth:2)}}
            if !outgoing {Spacer(minLength:20)}
        }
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

