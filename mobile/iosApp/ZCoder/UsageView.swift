import SwiftUI
import Shared
import Charts

func metric(_ number:NSNumber?) -> String {number.map {NumberFormatter.localizedString(from:$0,number:.decimal)} ?? "Unavailable"}
func localTime(_ value:String?) -> String {
    guard let value else {return "Unavailable"}
    let formatter=ISO8601DateFormatter();formatter.formatOptions=[.withInternetDateTime,.withFractionalSeconds]
    let date=formatter.date(from:value) ?? ISO8601DateFormatter().date(from:value)
    return date?.formatted(date:.abbreviated,time:.shortened) ?? value
}

struct UsageView: View {
    let store:BridgeStore
    @State private var confirm=false
    @State private var resetBinding:String?
    @Environment(\.openURL) private var openURL
    var body:some View {
        ZStack {PageBackground();List {
            if let message=store.resetMessage {Text(message)}
            if let suggestion=store.usage?.suggestion {Text(suggestion).font(.headline).listRowBackground(Color.panel)}
            if (store.usage?.accounts ?? []).isEmpty {Section {Text("Connect a computer with a supported account-usage source.").foregroundStyle(.secondary)}}
            ForEach(Array((store.usage?.accounts ?? []).enumerated()),id:\.offset) {_,account in
                Section(account.label) {
                    if let plan=account.plan {Text(plan).font(.caption).foregroundStyle(.secondary)}
                    if account.stale || !store.online {Text("Not updated recently. Showing the last known numbers.").foregroundStyle(Color.needsYou)}
                    ForEach(account.windows,id:\.id) {window in
                        VStack(alignment:.leading,spacing:8) {
                            Text(window.label).font(.headline)
                            if let used=window.usedPercent {Text("\(metric(used))% used, \(metric(window.remainingPercent))% left");ProgressView(value:used.doubleValue,total:100)}
                            else {Text("Unavailable").foregroundStyle(.secondary)}
                            switch window.pace {
                            case "runs_out":Text("At this pace it runs out \(localTime(window.runsOutAt))").font(.subheadline).foregroundStyle(Color.danger)
                            case "lasts":Text("At this pace it lasts until the reset").font(.subheadline).foregroundStyle(.secondary)
                            case "used_up":Text("Used up").font(.subheadline).foregroundStyle(Color.danger)
                            default:EmptyView()
                            }
                            Text("Resets \(localTime(window.resetsAt))").font(.footnote).foregroundStyle(.secondary)
                        }.padding(.vertical,6)
                    }
                    if let resets=account.resets {
                        Text(resets.availableCount.map {$0.intValue==1 ? "1 saved reset available":"\($0) saved resets available"} ?? "Saved reset availability unknown")
                        ForEach(resets.credits.filter {$0.status=="available"},id:\.id) {credit in Text("\(credit.title), expires \(localTime(credit.expiresAt))").font(.caption)}
                        if (resets.availableCount?.intValue ?? 0)>0 && !account.stale && store.online,let binding=account.accountBinding {Button("Review saved reset") {resetBinding=binding;confirm=true}}
                    }
                    Button("Open official Usage & offers") {if let url=URL(string:account.provider=="claude" ? "https://claude.ai/settings/usage":"https://chatgpt.com/codex/settings/usage") {openURL(url)}}
                    Text("Updated \(localTime(account.sourceUpdatedAt)) from \(account.source)").font(.caption2).foregroundStyle(.secondary)
                }.listRowBackground(Color.panel)
            }
            if let history=store.usageHistory,history.days.contains(where:{$0.total>0}) {WeekSection(history:history)}
        }.scrollContentBackground(.hidden)}.navigationTitle("Usage").task(id:store.selectedComputer) {await store.loadUsageHistory()}.refreshable {await store.loadUsageHistory()}
        .confirmationDialog("Use one saved Codex reset?",isPresented:$confirm,titleVisibility:.visible) {Button("Use saved reset") {Task {if let resetBinding {await store.redeemReset(resetBinding)}}}} message: {Text("This consumes one banked reset when eligible. It does not buy a reset.")}
    }
}

private struct WeekSection: View {
    let history:UsageHistory
    @State private var picked:String?
    private func date(_ day:String) -> Date {(try? Date(day,strategy:.iso8601.year().month().day())) ?? .now}
    /// The parsed day is midnight UTC, so it is also shown in UTC.
    private func name(_ day:String,_ style:Date.FormatStyle.Symbol.Weekday) -> String {var format=Date.FormatStyle.dateTime.weekday(style);format.timeZone = .gmt;return date(day).formatted(format)}
    private struct Part:Identifiable {let day:String;let provider:String;let tokens:Int64;var id:String {day+provider}}
    var body:some View {
        let chosen=history.days.first {$0.day==picked} ?? history.days[history.days.count-1]
        let parts=history.days.flatMap {[Part(day:$0.day,provider:"Codex",tokens:$0.codex),Part(day:$0.day,provider:"Claude",tokens:$0.claude)]}
        Section("Last 7 days") {
            VStack(alignment:.leading,spacing:12) {
                Text("\(name(chosen.day,.wide)): \(BridgeCodec.shared.tokens(value:chosen.total)) tokens").font(.headline)
                // The legend doubles as the values of the chosen day.
                HStack(spacing:20) {legend("Claude",chosen.claude,.claudeMark);legend("Codex",chosen.codex,.codexMark)}
                Chart(parts) {part in
                    BarMark(x:.value("Day",part.day),y:.value("Tokens",part.tokens),width:.fixed(24)).foregroundStyle(part.provider=="Claude" ? Color.claudeMark:.codexMark)
                        .opacity(picked==nil || part.day==chosen.day ? 1:0.55).accessibilityLabel("\(name(part.day,.wide)), \(part.provider)").accessibilityValue("\(BridgeCodec.shared.tokens(value:part.tokens)) tokens")
                }
                .chartXSelection(value:$picked).chartLegend(.hidden).frame(height:180)
                .chartXAxis {AxisMarks {mark in AxisValueLabel {if let day=mark.as(String.self) {Text(name(day,.abbreviated))}}}}
                .chartYAxis {AxisMarks(values:.automatic(desiredCount:3)) {mark in AxisGridLine();AxisValueLabel {if let value=mark.as(Int64.self) {Text(BridgeCodec.shared.tokens(value:value))}}}}
            }.padding(.vertical,6)
            ShareRows(title:"By project",rows:history.projects)
            ShareRows(title:"By model",rows:history.models)
            VStack(alignment:.leading,spacing:4) {
                if let cost=BridgeCodec.shared.apiValue(cost:history.cost) {Text(cost+" Your plan is not billed this way.")}
                Text("Counts the chats Z Coder can see on this computer, including text read from the cache.")
            }.font(.footnote).foregroundStyle(.secondary)
        }.listRowBackground(Color.panel)
    }
    private func legend(_ name:String,_ value:Int64,_ color:Color) -> some View {
        HStack(spacing:8) {Circle().fill(color).frame(width:10,height:10);Text("\(name) \(BridgeCodec.shared.tokens(value:value))").font(.subheadline)}.accessibilityElement(children:.combine)
    }
}

private struct ShareRows: View {
    let title:String
    let rows:[UsageShare]
    var body:some View {
        if !rows.isEmpty {
            VStack(alignment:.leading,spacing:8) {
                Text(title).font(.subheadline.weight(.semibold))
                ForEach(rows,id:\.name) {row in HStack {Text(row.name).lineLimit(1);Spacer();Text(BridgeCodec.shared.tokens(value:row.tokens)).foregroundStyle(.secondary).monospacedDigit()}}
            }.padding(.vertical,4)
        }
    }
}
