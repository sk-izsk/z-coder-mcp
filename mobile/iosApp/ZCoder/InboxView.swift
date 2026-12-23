import SwiftUI
import Shared

struct InboxView: View {
    let store:BridgeStore
    private var inboxes:[BridgeInbox] {store.inboxes.values.sorted {$0.computer.name<$1.computer.name}}
    private struct Waiting:Identifiable {let computer:BridgeComputer;let item:InboxItem;var id:String {computer.id+item.id}}
    private struct Recent:Identifiable {let computer:BridgeComputer;let event:InboxEvent;var id:String {computer.id+String(event.sequence)}}
    private func place(_ computer:BridgeComputer,_ project:String) -> String {store.computers.count>1 ? "\(project) on \(computer.name)":project}
    var body:some View {
        let waiting=inboxes.flatMap {inbox in inbox.waiting.map {Waiting(computer:inbox.computer,item:$0)}}
        let recent=inboxes.flatMap {inbox in inbox.recent.map {Recent(computer:inbox.computer,event:$0)}}.sorted {$0.event.createdAt>$1.event.createdAt}
        ScrollView {
            LazyVStack(alignment:.leading,spacing:14) {
                if let note=store.inboxNote {Text(note).font(.subheadline).foregroundStyle(.secondary)}
                if waiting.isEmpty {
                    VStack(alignment:.leading,spacing:6) {
                        Text("Nothing is waiting for you").font(.title2.weight(.semibold))
                        Text("Questions and permission requests show up here while you are away from the Mac.").foregroundStyle(.secondary)
                    }.padding(.vertical,20)
                }
                ForEach(waiting) {row in
                    RequestCard(request:row.item.request,busy:store.answering.contains(row.item.id),heading:AnyView(
                        Button {open(row.computer,row.item.sessionKey)} label: {
                            HStack(spacing:12) {
                                ProviderMark(provider:row.item.provider)
                                VStack(alignment:.leading,spacing:2) {Text(row.item.title).font(.subheadline.weight(.semibold)).lineLimit(2);Text(place(row.computer,row.item.project)).font(.footnote).foregroundStyle(.secondary)}
                                Spacer();Image(systemName:"chevron.right").font(.footnote).foregroundStyle(.secondary)
                            }.contentShape(.rect)
                        }.buttonStyle(.plain).accessibilityHint("Opens the chat")
                    )) {answers,text in Task {await store.respond(row.computer.id,row.item.sessionKey,row.item.id,answers,text)}}
                }
                if !recent.isEmpty {
                    HStack {Text("Since you last looked").font(.headline);Spacer();Button("Clear") {Task {await store.clearRecent()}}}.padding(.top,10)
                    ForEach(recent) {row in
                        let failed=row.event.kind=="failed"
                        Button {open(row.computer,row.event.sessionKey)} label: {
                            HStack(alignment:.top,spacing:12) {
                                ProviderMark(provider:row.event.provider)
                                VStack(alignment:.leading,spacing:3) {
                                    HStack(alignment:.firstTextBaseline) {Text(row.event.title).font(.subheadline.weight(.semibold)).lineLimit(1);Spacer(minLength:8);Text(shortTime(row.event.createdAt)).font(.caption).foregroundStyle(.secondary)}
                                    Text(failed ? "Stopped with an error":row.event.preview.isEmpty ? "Finished":row.event.preview).font(.subheadline).foregroundStyle(failed ? Color.danger:.secondary).lineLimit(2)
                                    Text(place(row.computer,row.event.project)).font(.caption).foregroundStyle(Color.iris)
                                }
                            }.multilineTextAlignment(.leading).padding(.vertical,4).contentShape(.rect)
                        }.buttonStyle(.plain).accessibilityHint("Opens the chat")
                    }
                }
                ForEach(inboxes,id:\.computer.id) {inbox in
                    VStack(alignment:.leading,spacing:8) {
                        let title=inboxes.count>1 ? "Where \(inbox.computer.name) asks":"Where to ask you"
                        Text(title).font(.headline)
                        Picker(title,selection:Binding(get:{inbox.presence.mode},set:{mode in Task {await store.askOn(inbox.computer.id,mode)}})) {Text("Automatic").tag("auto");Text("This device").tag("phone");Text("Mac").tag("desk")}.pickerStyle(.segmented)
                        Text(explain(inbox.presence)).font(.subheadline).foregroundStyle(.secondary)
                    }.padding(.top,16)
                }
            }.padding(18).frame(maxWidth:720).frame(maxWidth:.infinity)
        }.background(PageBackground()).navigationTitle("Inbox")
    }
    private func open(_ computer:BridgeComputer,_ key:String) {Task {await store.openNotification(computer:computer.id,key:key)}}
    private func explain(_ presence:BridgePresence) -> String {
        switch presence.mode {
        case "phone":"Everything comes here, even when you are at the Mac."
        case "desk":"Everything stays on the Mac."
        default:presence.answering=="desk" ? "You are using the Mac, so it asks there right now.":"You are away from the Mac, so it asks here right now."
        }
    }
}

/// One question or permission request, in the inbox and inside its chat.
struct RequestCard: View {
    let request:BridgeRequest
    let busy:Bool
    var heading:AnyView?
    let submit:([String:[String]],[String:String])->Void
    var body:some View {
        VStack(alignment:.leading,spacing:14) {
            heading
            HStack(spacing:8) {NeedsYouDot();Text(request.approval?.title ?? (request.kind=="approval" ? "Permission needed":request.state=="resolution_unknown" ? "Asked on the desktop":"Needs your answer")).font(.headline)}
            if let approval=request.approval,let question=request.questions.first?.text {ApprovalBody(question:question,approval:approval,enabled:request.canResolve && !busy,submit:submit)}
            else {ChoicesBody(request:request,enabled:request.canResolve && !busy,submit:submit)}
            if !request.canResolve {Text("Answer this one in the desktop app.").font(.footnote).foregroundStyle(.secondary)}
            else if let expires=request.expiresAt {Text("Goes back to the Mac at \(shortTime(expires.doubleValue)) if you don’t answer.").font(.footnote).foregroundStyle(.secondary)}
        }.foregroundStyle(Color.primary,Color.needsYouNote).panel(needsYou:true).id(request.id)
    }
}

private struct ApprovalBody: View {
    let question:String
    let approval:ApprovalDetail
    let enabled:Bool
    let submit:([String:[String]],[String:String])->Void
    @State private var full=false
    @State private var denying=false
    @State private var confirming=false
    @State private var reason=""
    var body:some View {
        if !approval.note.isEmpty {Text(approval.note)}
        let command=full && !approval.input.isEmpty ? approval.input:approval.command
        if !command.isEmpty {
            Text(full || command.count<=600 ? command:String(command.prefix(600))+"…").font(.callout.monospaced()).textSelection(.enabled)
                .padding(12).frame(maxWidth:.infinity,alignment:.leading).background(Color.page,in:.rect(cornerRadius:12))
        }
        if !approval.input.isEmpty {Button(full ? "Show less":"Show the full request") {full.toggle()}.font(.subheadline)}
        if !approval.folder.isEmpty {Text("In \(approval.folder)").font(.footnote).foregroundStyle(.secondary)}
        Text(approval.riskLabel).font(.subheadline.weight(.semibold)).foregroundStyle(approval.risk=="high" ? Color.danger:.primary)
        if denying {TextField("What should it do instead? (optional)",text:$reason,axis:.vertical).lineLimit(1...4).padding(12).background(Color.panel,in:.rect(cornerRadius:14))}
        HStack(spacing:12) {
            Button {if denying {submit([question:["Deny"]],[question:reason])} else {denying=true}} label: {Text("Deny").fontWeight(.medium).frame(maxWidth:.infinity)}.buttonStyle(CardChoice()).disabled(!enabled)
            if denying {Button {denying=false} label: {Text("Cancel").frame(maxWidth:.infinity,minHeight:32)}.buttonStyle(.borderless)}
            else {Button {if approval.risk=="high" {confirming=true} else {allow()}} label: {Text("Allow once").fontWeight(.medium).frame(maxWidth:.infinity,minHeight:34)}.buttonStyle(.borderedProminent).buttonBorderShape(.roundedRectangle(radius:14)).disabled(!enabled)}
        }.confirmationDialog("Allow this once?",isPresented:$confirming,titleVisibility:.visible) {Button("Allow once",role:.destructive,action:allow)} message: {Text(approval.riskLabel)}
    }
    private func allow() {submit([question:["Allow once"]],[:])}
}

private struct ChoicesBody: View {
    let request:BridgeRequest
    let enabled:Bool
    let submit:([String:[String]],[String:String])->Void
    @State private var picked:[String:[String]]=[:]
    @State private var written:[String:String]=[:]
    var body:some View {
        ForEach(request.questions,id:\.text) {question in
            Text(question.text)
            ForEach(question.options,id:\.self) {option in
                let selected=picked[question.text,default:[]].contains(option)
                Button {
                    let old=picked[question.text,default:[]]
                    if question.multiSelect {picked[question.text]=selected ? old.filter {$0 != option}:old+[option]}
                    else {picked[question.text]=[option];written[question.text]=nil}
                } label: {
                    HStack {
                        Image(systemName:selected ? "checkmark.circle.fill":"circle").foregroundStyle(Color.iris)
                        VStack(alignment:.leading,spacing:4) {Text(option);if let detail=question.descriptions[option],!detail.isEmpty {Text(detail).font(.caption).foregroundStyle(.secondary)}}.multilineTextAlignment(.leading)
                        Spacer()
                    }
                }.buttonStyle(CardChoice(selected:selected)).disabled(!enabled).accessibilityAddTraits(selected ? .isSelected:[])
            }
            if request.allowText && request.canResolve {
                TextField(question.options.isEmpty ? "Your answer":"Or answer in your own words",text:Binding(get:{written[question.text] ?? ""},set:{value in
                    written[question.text]=String(value.prefix(4000))
                    if !question.multiSelect && !value.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty {picked[question.text]=nil}
                }),axis:.vertical).lineLimit(1...5).padding(12).background(Color.panel,in:.rect(cornerRadius:14)).disabled(!enabled)
            }
        }
        if request.canResolve {
            Button("Send answer") {submit(picked.filter {!$0.value.isEmpty},written)}.primaryAction()
                .disabled(!enabled || !request.questions.allSatisfy {!picked[$0.text,default:[]].isEmpty || !(written[$0.text] ?? "").trimmingCharacters(in:.whitespacesAndNewlines).isEmpty})
        }
    }
}
