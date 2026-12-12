import SwiftUI
import Shared

@main
struct ZCoderApp: App {
    var body: some Scene {
        WindowGroup { RootView().tint(Color(red: 0.14, green: 0.35, blue: 0.78)) }
    }
}

struct RootView: View {
    @State private var selection: String?
    @State private var notice: String?
    private let computers = DemoCatalog.shared.computers()

    var body: some View {
        TabView {
            NavigationSplitView {
                List(selection: $selection) {
                    Section {
                        Text("Preview · Sample data").font(.caption).foregroundStyle(.secondary)
                    }
                    ForEach(computers, id: \.id) { computer in
                        if computer.state.canOpenChats {
                            NavigationLink(value: computer.id) { computerRow(computer) }
                        } else {
                            Button { notice = "\(computer.state.label): \(computer.detail). Chat entry is unavailable." } label: {
                                computerRow(computer)
                            }.foregroundStyle(.primary)
                        }
                    }
                    Button("Add computer", systemImage: "qrcode.viewfinder") {
                        notice = "QR pairing will connect to the companion service in a later milestone."
                    }
                }
                .navigationTitle("Computers")
            } detail: {
                NavigationStack {
                    if let computer = computers.first(where: { $0.id == selection }), computer.state.canOpenChats {
                        ChatsView(computer: computer)
                    } else {
                        ContentUnavailableView("Your work, within reach", systemImage: "desktopcomputer",
                            description: Text("Select an online computer to see its conversations."))
                    }
                }
            }
            .tabItem { Label("Computers", systemImage: "desktopcomputer") }
            NavigationStack { UsageView() }.tabItem { Label("Usage", systemImage: "chart.bar") }
        }
        .alert("Connection details", isPresented: Binding(get: { notice != nil }, set: { if !$0 { notice = nil } })) {
            Button("Done", role: .cancel) { notice = nil }
        } message: { Text(notice ?? "") }
    }

    private func computerRow(_ computer: Computer) -> some View {
        let icon = computer.state == ConnectionState.pairingRequired ? "key.fill"
            : (computer.state.canOpenChats ? "desktopcomputer" : "desktopcomputer.trianglebadge.exclamationmark")
        let color: Color = computer.state.canOpenChats ? .green
            : (computer.state == ConnectionState.offline ? .gray : .orange)
        return VStack(alignment: .leading, spacing: 6) {
            Label(computer.name, systemImage: icon)
                .font(.headline)
            HStack(spacing: 6) {
                Circle().fill(color).frame(width: 8, height: 8).accessibilityHidden(true)
                Text(computer.state.label).font(.subheadline)
            }
            Text(computer.detail).font(.caption).foregroundStyle(.secondary)
        }.padding(.vertical, 6)
    }
}

struct ChatsView: View {
    let computer: Computer
    @State private var query = ""
    @State private var provider = "All"
    @State private var hidden: Set<String> = []
    @State private var removing: Chat?
    private var chats: [Chat] {
        DemoCatalog.shared.search(chats: DemoCatalog.shared.chats(), query: query, provider: provider)
            .filter { $0.computerId == computer.id && !hidden.contains($0.id) }
    }

    var body: some View {
        List {
            Section {
                Text("Preview · Sample data").font(.caption).foregroundStyle(.secondary)
                Picker("Provider", selection: $provider) {
                    ForEach(["All", "Claude", "Codex"], id: \.self) { Text($0) }
                }.pickerStyle(.segmented)
            }
            ForEach(chats, id: \.id) { chat in
                NavigationLink { ChatView(chat: chat, computer: computer) } label: {
                    VStack(alignment: .leading, spacing: 6) {
                        HStack { Text(chat.title).font(.headline); if chat.unread { Text("New").font(.caption).foregroundStyle(.tint) } }
                        Text("\(chat.provider) · \(chat.project)").font(.caption).foregroundStyle(.secondary)
                        Text(chat.preview).font(.subheadline).lineLimit(2)
                    }.padding(.vertical, 6)
                }
                .swipeActions { Button("Remove", role: .destructive) { removing = chat } }
                .contextMenu { Button("Remove from this app", role: .destructive) { removing = chat } }
            }
            if chats.isEmpty { Text("No conversations match.").foregroundStyle(.secondary) }
            if !hidden.isEmpty { Button("Restore hidden sample chats") { hidden.removeAll() } }
        }
        .navigationTitle(computer.name)
        .searchable(text: $query, prompt: "Projects and conversations")
        .confirmationDialog("Remove from this app?", isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } }), titleVisibility: .visible) {
            Button("Remove", role: .destructive) { if let removing { hidden.insert(removing.id) }; removing = nil }
            Button("Cancel", role: .cancel) { removing = nil }
        } message: { Text("The original desktop conversation stays on your computer. You can restore this sample chat.") }
    }
}

struct ChatView: View {
    let chat: Chat
    let computer: Computer
    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 16) {
                Text("Preview · Sample data").font(.caption).foregroundStyle(.secondary)
                Text("Your desktop conversations will appear here.")
                Text(chat.preview).padding().background(.secondary.opacity(0.12), in: RoundedRectangle(cornerRadius: 16))
                Text("Sending and question answers connect in the next milestone.").font(.footnote).foregroundStyle(.secondary)
            }.padding()
        }
        .navigationTitle(chat.title)
        .toolbar { NavigationLink("Details") { ChatDetails(chat: chat, computer: computer) } }
    }
}

struct ChatDetails: View {
    let chat: Chat
    let computer: Computer
    var body: some View {
        Form {
            Section("Conversation") {
                LabeledContent("Provider", value: chat.provider)
                LabeledContent("Project", value: chat.project)
                LabeledContent("Computer", value: computer.name)
            }
            Section("Context window") { Text("Unavailable · Waiting for a provider measurement") }
            Section("Token usage") { Text("Unavailable · Input, output and cached tokens will appear separately") }
            Section("Estimated API-equivalent cost") { Text("Unavailable · Separate from subscription billing") }
        }.navigationTitle("Chat details")
    }
}

struct UsageView: View {
    var body: some View {
        List {
            Section { Text("Preview · Account usage is separate from each chat's context and tokens.") }
            ForEach(["Claude", "Codex"], id: \.self) { name in
                Section(name) {
                    LabeledContent("5-hour window", value: "Unavailable")
                    LabeledContent("Weekly window", value: "Unavailable")
                    Text("Connect a computer to load reported values.").font(.footnote).foregroundStyle(.secondary)
                }
            }
        }.navigationTitle("Usage")
    }
}
