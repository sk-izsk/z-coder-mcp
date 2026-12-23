import SwiftUI
import Shared

struct ChatListView: View {
    let store:BridgeStore
    @Binding var selection:String?
    @State private var query=""
    @State private var searching=false
    @State private var provider="All"
    @State private var hiding:BridgeSession?
    @State private var renaming:BridgeSession?
    @State private var name=""
    @State private var starting=false
    private var chats:[BridgeSession] {
        BridgeCodec.shared.search(sessions:store.snapshot?.sessions ?? [],query:query,provider:provider).filter {!store.hidden.contains("\($0.computerId):\($0.key)")}
    }
    private func row(_ chat:BridgeSession) -> some View {
        ChatRow(chat:chat).tag(chat.key).listRowBackground(selection==chat.key ? Color.mine:Color.clear)
            .swipeActions {Button("Hide",role:.destructive) {hiding=chat}}
            .swipeActions(edge:.leading) {Button(chat.pinned ? "Unpin":"Pin",systemImage:chat.pinned ? "pin.slash":"pin") {Task {await store.setChat(chat.key,"pinned",!chat.pinned)}}.tint(.iris)}
            .contextMenu {
                Button(chat.pinned ? "Unpin":"Pin to top",systemImage:chat.pinned ? "pin.slash":"pin") {Task {await store.setChat(chat.key,"pinned",!chat.pinned)}}
                Button("Rename",systemImage:"pencil") {name=chat.title;renaming=chat}
                if chat.renamed {Button("Use original name",systemImage:"arrow.uturn.backward") {Task {await store.setChat(chat.key,"title","")}}}
                Button(chat.muted ? "Unmute alerts":"Mute alerts",systemImage:chat.muted ? "bell":"bell.slash") {Task {await store.setChat(chat.key,"muted",!chat.muted)}}
                Button("Hide",systemImage:"eye.slash") {hiding=chat}
            }
    }
    /// Pinned first, then each project in the order of its newest chat.
    private var projects:[(name:String,chats:[BridgeSession])] {
        chats.reduce(into:[]) {groups,chat in
            let name=chat.pinned ? "Pinned":chat.project
            if let index=groups.firstIndex(where:{$0.name==name}) {groups[index].chats.append(chat)} else {groups.append((name,[chat]))}
        }
    }
    var body:some View {
        List(selection:$selection) {
            Picker("Provider",selection:$provider) {ForEach(["All","Claude","Codex"],id:\.self) {Text($0)}}.pickerStyle(.segmented).listRowBackground(Color.clear).listRowSeparator(.hidden)
            if store.byProject {ForEach(projects,id:\.name) {project in Section(project.name) {ForEach(project.chats,id:\.key,content:row)}}}
            else {ForEach(chats,id:\.key,content:row)}
            if !store.hits.isEmpty {
                Section("In messages") {ForEach(store.hits,id:\.sequence) {hit in
                    Button {store.select(hit.sessionKey,at:hit.sequence);selection=hit.sessionKey} label: {
                        VStack(alignment:.leading,spacing:3) {
                            Text(hit.title).font(.headline).lineLimit(1);Text(hit.snippet).font(.subheadline).foregroundStyle(.secondary).lineLimit(3);Text(hit.project).font(.caption).foregroundStyle(Color.iris)
                        }.frame(maxWidth:.infinity,alignment:.leading).contentShape(.rect)
                    }.buttonStyle(.plain).listRowBackground(Color.clear)
                }}
            }
            if chats.isEmpty && store.hits.isEmpty {Text(query.isEmpty ? "No chats yet. If you just connected, history may still be loading.":"Nothing matches “\(query)”.").foregroundStyle(.secondary).listRowBackground(Color.clear).listRowSeparator(.hidden)}
            if store.snapshot?.nextCursor != nil {Button(store.loadingMoreChats ? "Loading…":"Load more chats") {Task {await store.moreChats()}}.disabled(store.loadingMoreChats).listRowBackground(Color.clear)}
            if !store.hidden.isEmpty {Button("Restore hidden chats") {store.restore()}.listRowBackground(Color.clear)}
        }
        .listStyle(.plain).scrollContentBackground(.hidden).background(PageBackground())
        .navigationTitle("Chats").shortcut("Search chats","f") {searching=true}.searchable(text:$query,isPresented:$searching,placement:.navigationBarDrawer(displayMode:.always),prompt:"Search projects and chats")
        .toolbar {
            Toggle("Group by project",systemImage:"folder",isOn:Binding(get:{store.byProject},set:{store.byProject=$0}))
            Button("New chat",systemImage:"square.and.pencil") {starting=true}.keyboardShortcut("n")
        }
        .sheet(isPresented:$starting) {NewChatView(store:store) {selection=$0}}
        .alert("Rename chat",isPresented:Binding(get:{renaming != nil},set:{if !$0 {renaming=nil}})) {
            TextField("Name",text:$name)
            Button("Rename") {if let key=renaming?.key {let title=String(name.trimmingCharacters(in:.whitespacesAndNewlines).prefix(120));if !title.isEmpty {Task {await store.setChat(key,"title",title)}}}}
            Button("Cancel",role:.cancel) {}
        } message: {Text("The name only changes in Z Coder.")}
        .onChange(of:query) {_,_ in store.search(query,provider:provider)}
        .onChange(of:provider) {_,_ in store.search(query,provider:provider)}
        .confirmationDialog("Hide this chat?",isPresented:Binding(get:{hiding != nil},set:{if !$0 {hiding=nil}}),titleVisibility:.visible) {
            Button("Hide",role:.destructive) {if let hiding {store.hide(hiding.key)};hiding=nil}
        } message: {Text("It stays on your Mac. You can restore hidden chats at the end of this list.")}
    }
}

/// Time for today, weekday for this week, otherwise a date.
func shortTime(_ epoch:Double) -> String {
    let date=Date(timeIntervalSince1970:epoch)
    if Calendar.current.isDateInToday(date) {return date.formatted(date:.omitted,time:.shortened)}
    return Date().timeIntervalSince(date)<6*86400 ? date.formatted(.dateTime.weekday()):date.formatted(.dateTime.day().month())
}

private struct ChatRow: View {
    let chat:BridgeSession
    @Environment(\.dynamicTypeSize) private var typeSize
    var body:some View {
        HStack(alignment:.top,spacing:12) {
            ProviderMark(provider:chat.provider)
            VStack(alignment:.leading,spacing:3) {
                HStack(alignment:.firstTextBaseline) {
                    Text(chat.title).font(.headline).fontWeight(chat.unread ? .bold:.medium).lineLimit(typeSize.isAccessibilitySize ? 2:1).accessibilityIdentifier("chat-\(chat.key)")
                    Spacer(minLength:8)
                    Text(shortTime(chat.updatedAt)).font(.caption).foregroundStyle(chat.unread ? Color.iris:.secondary)
                }
                Text(chat.preview.isEmpty ? chat.statusDetail:chat.preview).font(.subheadline).foregroundStyle(.secondary).lineLimit(2)
                Text(chat.project+(chat.pinned ? ", pinned":"")+(chat.muted ? ", muted":"")).font(.caption).foregroundStyle(Color.iris).lineLimit(1)
            }
        }.padding(.vertical,4).accessibilityElement(children:.combine).accessibilityValue(chat.unread ? "Unread":"")
    }
}
