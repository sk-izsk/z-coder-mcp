import SwiftUI
import Shared

private func styled(_ spans:[MarkdownSpan]) -> AttributedString {
    spans.reduce(into:AttributedString()) {text,span in
        var part=AttributedString(span.text);var intent:InlinePresentationIntent=[]
        if span.bold {intent.insert(.stronglyEmphasized)};if span.italic {intent.insert(.emphasized)};if span.strike {intent.insert(.strikethrough)}
        if span.code {intent.insert(.code);part.backgroundColor=Color.primary.opacity(0.1)}
        part.inlinePresentationIntent=intent
        if let link=span.link,let url=URL(string:link) {part.link=url;part.underlineStyle = .single}
        text+=part
    }
}

struct MessageBody: View {
    let text:String
    let outgoing:Bool
    let image:(String) async -> UIImage?
    var body:some View {
        VStack(alignment:.leading,spacing:10) {
            ForEach(Array(Markdown.shared.message(text:text,outgoing:outgoing).enumerated()),id:\.offset) {_,block in
                switch block.kind {
                case "heading":Text(styled(block.spans)).font(block.level==1 ? .title2.bold():block.level==2 ? .title3.bold():.headline).padding(.top,4).accessibilityAddTraits(.isHeader)
                case "item":HStack(alignment:.firstTextBaseline,spacing:8) {Text(block.marker).foregroundStyle(.secondary);Text(styled(block.spans))}.padding(.leading,CGFloat(block.level)*16)
                case "quote":Text(styled(block.spans)).foregroundStyle(.secondary).padding(.leading,15).overlay(alignment:.leading) {Rectangle().fill(.tertiary).frame(width:3)}
                case "rule":Divider()
                case "code":CodeView(block:block)
                case "table":TableView(rows:block.rows)
                case "image":PictureView(block:block,load:image)
                case "file":Label(block.text,systemImage:"paperclip")
                default:Text(styled(block.spans))
                }
            }
        }.textSelection(.enabled)
    }
}

private struct CodeView: View {
    let block:MarkdownBlock
    @State private var copied=false
    var body:some View {
        VStack(alignment:.leading,spacing:0) {
            HStack {
                Text(block.language.isEmpty ? "Code":block.language).font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button(copied ? "Copied":"Copy") {UIPasteboard.general.string=block.text;copied=true}.font(.caption).frame(minHeight:44)
                    .task(id:copied) {if copied {try? await Task.sleep(for:.seconds(2));copied=false}}
            }
            ScrollView(.horizontal) {Text(block.text).font(.footnote.monospaced()).fixedSize().padding(.bottom,12)}
        }.padding(.horizontal,12).background(Color.page,in:.rect(cornerRadius:12))
    }
}

private struct TableView: View {
    let rows:[[[MarkdownSpan]]]
    var body:some View {
        ScrollView(.horizontal) {
            Grid(alignment:.leadingFirstTextBaseline,horizontalSpacing:18,verticalSpacing:8) {
                ForEach(Array(rows.enumerated()),id:\.offset) {index,row in
                    GridRow {ForEach(Array(row.enumerated()),id:\.offset) {_,cell in Text(styled(cell)).font(index==0 ? .subheadline.weight(.semibold):.subheadline).frame(maxWidth:240,alignment:.leading)}}
                    Divider().gridCellUnsizedAxes(.horizontal)
                }
            }
        }
    }
}

private struct PictureView: View {
    let block:MarkdownBlock
    let load:(String) async -> UIImage?
    @State private var picture:UIImage?
    @State private var missing=false
    var body:some View {
        Group {
            if let picture {Image(uiImage:picture).resizable().scaledToFit().frame(maxHeight:420).clipShape(.rect(cornerRadius:12)).accessibilityLabel(block.text)}
            else {Text(missing ? "\(block.text) can’t be shown here.":"Loading \(block.text)…").font(.footnote).foregroundStyle(.secondary)}
        }.task(id:block.marker) {picture=await load(block.marker);missing=picture==nil}
    }
}

/// Commands, edits and tests between two messages, folded into one line.
struct ActivityView: View {
    let steps:[BridgeStep]
    let working:Bool
    @State private var open=false
    private func failed(_ step:BridgeStep) -> Int {step.failed?.intValue ?? 0}
    var body:some View {
        let running=working ? steps.last.flatMap {$0.status=="running" ? $0:nil}:nil
        let failing=steps.last {$0.passed != nil}.map(failed) ?? 0 > 0
        DisclosureGroup(isExpanded:$open) {
            VStack(alignment:.leading,spacing:10) {ForEach(steps,id:\.id) {step in
                VStack(alignment:.leading,spacing:2) {
                    Text("\(step.verb) \(step.title)").font(.subheadline)
                    if !step.detail.isEmpty && step.detail != step.title {Text(step.detail).font(.caption.monospaced()).foregroundStyle(.secondary).lineLimit(8).textSelection(.enabled)}
                    if let passed=step.passed {Text(failed(step)>0 ? "\(failed(step)) failed, \(passed) passed":"\(passed) passed").font(.caption).foregroundStyle(failed(step)>0 ? Color.danger:.secondary)}
                    else if step.status=="failed" {Text("Failed").font(.caption).foregroundStyle(Color.danger)}
                    if !step.result.isEmpty {Text(step.result).font(.caption.monospaced()).foregroundStyle(Color.danger).lineLimit(8)}
                }
            }}.frame(maxWidth:.infinity,alignment:.leading).padding(.top,8)
        } label: {
            Text(running.map {"\($0.verb) \($0.title)"} ?? BridgeCodec.shared.stepSummary(steps:steps)).font(.subheadline).foregroundStyle(failing ? Color.danger:.secondary).lineLimit(2).multilineTextAlignment(.leading).frame(minHeight:44)
        }.padding(.horizontal,12)
    }
}

struct ChangesView: View {
    let store:BridgeStore
    let chat:BridgeSession
    var body:some View {
        List {
            if let changes=store.changes {
                Text(!changes.available ? changes.reason:changes.files.isEmpty ? "Nothing has changed since the last commit.":"\(changes.files.count)\(changes.truncated ? " or more":"") changed since the last commit\(changes.branch.isEmpty ? "":" on \(changes.branch)")").foregroundStyle(.secondary)
                ForEach(changes.files,id:\.path) {file in
                    DisclosureGroup {
                        if !file.note.isEmpty || file.diff.isEmpty {Text(file.note.isEmpty ? "No text changes to show.":file.note).font(.footnote).foregroundStyle(.secondary)}
                        else {ScrollView(.horizontal) {LazyVStack(alignment:.leading,spacing:0) {ForEach(Array(file.diff.components(separatedBy:"\n").enumerated()),id:\.offset) {_,line in
                            Text(line.isEmpty ? " ":line).font(.caption.monospaced()).fixedSize().foregroundStyle(line.hasPrefix("+") ? Color.online:line.hasPrefix("-") ? .danger:line.hasPrefix("@@") ? .iris:.primary)
                        }}}.textSelection(.enabled)}
                    } label: {
                        HStack {
                            VStack(alignment:.leading) {
                                Text(file.path.components(separatedBy:"/").last ?? file.path).font(.headline)
                                Text(file.status=="changed" ? file.path:"\(file.path), \(file.status)").font(.caption).foregroundStyle(.secondary)
                            }
                            Spacer()
                            if file.added>0 {Text("+\(file.added)").foregroundStyle(Color.online)}
                            if file.removed>0 {Text("−\(file.removed)").foregroundStyle(Color.danger)}
                        }.font(.subheadline.monospacedDigit())
                    }
                }
            } else {ProgressView()}
        }.scrollContentBackground(.hidden).background(PageBackground()).navigationTitle("Changed files").navigationBarTitleDisplayMode(.inline)
        .refreshable {await store.loadChanges(chat.key)}.task {await store.loadChanges(chat.key)}
    }
}
