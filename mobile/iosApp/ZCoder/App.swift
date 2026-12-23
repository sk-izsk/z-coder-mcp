import SwiftUI
import Shared

@main struct ZCoderApp: App {
    @UIApplicationDelegateAdaptor(BridgeAppDelegate.self) private var appDelegate
    var body: some Scene {WindowGroup {RootView().tint(.iris)}}
}

enum AppTab:Hashable {case inbox,chats,usage,computers}

struct RootView: View {
    @State private var store=BridgeStore()
    @State private var tab=AppTab.inbox
    @State private var openChat:String?
    @State private var setup=false
    @Environment(\.scenePhase) private var phase
    var body:some View {
        TabView(selection:$tab) {
            NavigationStack {
                if store.computers.isEmpty && store.snapshot==nil {welcome} else {InboxView(store:store)}
            }.tabItem {Label("Inbox",systemImage:"tray")}.badge(store.waitingCount).tag(AppTab.inbox)
            chats.tabItem {Label("Chats",systemImage:"bubble.left.and.text.bubble.right")}.tag(AppTab.chats)
            NavigationStack {UsageView(store:store)}.tabItem {Label("Usage",systemImage:"gauge.with.needle")}.tag(AppTab.usage)
            NavigationStack {ComputersView(store:store,connect:{setup=true}) {tab = .chats}}.tabItem {Label("Computers",systemImage:"desktopcomputer")}.tag(AppTab.computers)
        }
        .shortcut("Inbox","1") {tab = .inbox}.shortcut("Chats","2") {tab = .chats}.shortcut("Usage","3") {tab = .usage}.shortcut("Computers","4") {tab = .computers}
        .onAppear {store.setForeground(phase == .active)}
        .task {
            #if DEBUG
            // UI-test process environment only; never bundled credentials or a production bypass.
            if let link=ProcessInfo.processInfo.environment["ZCODER_UI_TEST_CONNECTION"] {await store.connect(link,remember:false);if let key=ProcessInfo.processInfo.environment["ZCODER_UI_TEST_SESSION"] {store.notificationChat=key}}
            #endif
        }
        .onChange(of:phase) {_,value in store.setForeground(value == .active)}
        .onChange(of:store.selectedComputer) {old,_ in if old != nil {openChat=nil}}
        .onChange(of:openChat) {_,key in if let key,store.activeKey != key {store.select(key)}}
        .onChange(of:store.notificationUsage) {_,_ in tab = .usage}
        .onChange(of:store.notificationChat) {_,key in if let key {tab = .chats;openChat=key;store.notificationChat=nil}}
        .onOpenURL {url in
            guard url.scheme=="zcoder",url.host=="connect",let link=URLComponents(url:url,resolvingAgainstBaseURL:false)?.queryItems?.first(where:{$0.name=="link"})?.value else {return}
            Task {await store.connect(link,remember:true)}
        }
        .sheet(isPresented:$setup) {ConnectionSheet(store:store)}
    }
    private var welcome:some View {
        ContentUnavailableView {Label("Connect your Mac",systemImage:"desktopcomputer")}
            description: {
                Text("On the Mac, open the Z Coder pairing page and scan its QR code here. Your chats stay on your own computers.")
                if let error=store.error {Text(error).foregroundStyle(Color.danger)}
            }
            actions: {Button("Connect a Mac") {setup=true}.primaryAction()}.background(PageBackground())
    }
    @ViewBuilder private var chats:some View {
        if store.computers.isEmpty && store.snapshot==nil {
            welcome
        } else {
            NavigationSplitView {
                Group {if store.online || store.connecting {ChatListView(store:store,selection:$openChat)} else {OfflineView(store:store) {setup=true}}}.navigationSplitViewColumnWidth(min:320,ideal:360)
            } detail: {
                NavigationStack {
                    if let openChat {
                        if let chat=store.snapshot?.sessions.first(where:{$0.key==openChat}) ?? store.activeSession.flatMap({$0.key==openChat ? $0:nil}) {ChatView(store:store,chat:chat).id(openChat)}
                        else {ContentUnavailableView("Opening this chat",systemImage:"bubble.left",description:Text("If it doesn’t open, it may no longer be on your Mac."))}
                    } else {ContentUnavailableView("Choose a chat",systemImage:"bubble.left.and.text.bubble.right").background(PageBackground())}
                }
            }.background(PageBackground())
        }
    }
}
