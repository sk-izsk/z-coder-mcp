import SwiftUI
import Shared

struct NewChatView: View {
    let store:BridgeStore
    let open:(String)->Void
    @State private var provider="claude"
    @State private var project=""
    @State private var text=""
    @State private var model=""
    @State private var effort=""
    @FocusState private var writing:Bool
    @Environment(\.dismiss) private var dismiss
    var body:some View {
        NavigationStack {
            Form {
                if let options=store.launch {
                    if options.projects.isEmpty {
                        Text("First choose which projects this device may start chats in. On the Mac, in the Z Coder folder, run:")
                        Text("make approve project=<project folder>").font(.callout.monospaced()).textSelection(.enabled)
                    } else {
                        let models=options.models(provider:provider)
                        let efforts=models.first {$0.id==model}?.efforts ?? (provider=="claude" ? models.first?.efforts ?? []:[])
                        Section {
                            if options.claude.isEmpty || options.codex.isEmpty {LabeledContent("Assistant",value:provider=="claude" ? "Claude":"Codex")}
                            else {Picker("Assistant",selection:$provider) {Text("Claude").tag("claude");Text("Codex").tag("codex")}.pickerStyle(.segmented)}
                            Picker("Project",selection:$project) {ForEach(options.projects,id:\.path) {Text($0.name).tag($0.path)}}
                        }.listRowBackground(Color.panel)
                        Section("What should it do?") {TextField("Describe the task",text:$text,axis:.vertical).lineLimit(4...12).focused($writing).accessibilityIdentifier("newChatText")}.listRowBackground(Color.panel)
                        Section {
                            Picker("Model",selection:$model) {Text("Default").tag("");ForEach(models,id:\.id) {Text($0.name).tag($0.id)}}
                            if !efforts.isEmpty {Picker("Effort",selection:$effort) {Text("Default").tag("");ForEach(efforts,id:\.self) {Text(BridgeCodec.shared.effortName(value:$0)).tag($0)}}}
                        } footer: {Text("It works inside this project and asks you before anything else.")}.listRowBackground(Color.panel)
                    }
                } else if store.startNote==nil {ProgressView()}
                if let note=store.startNote {Text(note).foregroundStyle(Color.danger)}
            }.scrollContentBackground(.hidden).background(PageBackground()).navigationTitle("New chat").navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement:.cancellationAction) {Button("Cancel") {dismiss()}}
                ToolbarItem(placement:.confirmationAction) {
                    Button(store.starting ? "Starting…":"Start") {Task {if let key=await store.start(provider,project,text.trimmingCharacters(in:.whitespacesAndNewlines),model,effort) {await closeKeyboard();dismiss();open(key)}}}
                        .disabled(store.starting || project.isEmpty || text.count>8000 || text.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
                }
            }
            .onChange(of:provider) {_,_ in model="";effort=""}.onChange(of:model) {_,_ in effort=""}
            .task {
                await store.loadLaunch()
                guard let options=store.launch else {return}
                project=options.projects.first?.path ?? "";if options.claude.isEmpty {provider="codex"};writing=true
            }
        }.interactiveDismissDisabled(store.starting)
    }
}
