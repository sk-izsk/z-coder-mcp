import SwiftUI
import Shared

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
                            Text("Resets: \(localTime(window.resetsAt))").font(.caption).foregroundStyle(.secondary)
                        }.padding(.vertical,6)
                    }
                    if let resets=account.resets {
                        Text(resets.availableCount.map {"\($0) saved resets available"} ?? "Saved reset availability unknown")
                        ForEach(resets.credits.filter {$0.status=="available"},id:\.id) {credit in Text("\(credit.title), expires \(localTime(credit.expiresAt))").font(.caption)}
                        if (resets.availableCount?.intValue ?? 0)>0 && !account.stale && store.online,let binding=account.accountBinding {Button("Review saved reset") {resetBinding=binding;confirm=true}}
                    }
                    Button("Open official Usage & offers") {if let url=URL(string:account.provider=="claude" ? "https://claude.ai/settings/usage":"https://chatgpt.com/codex/settings/usage") {openURL(url)}}
                    Text("Updated \(localTime(account.sourceUpdatedAt)) from \(account.source)").font(.caption2).foregroundStyle(.secondary)
                }
            }
        }.scrollContentBackground(.hidden)}.navigationTitle("Usage").task {await store.refreshUsage()}
        .confirmationDialog("Use one saved Codex reset?",isPresented:$confirm,titleVisibility:.visible) {Button("Use saved reset") {Task {if let resetBinding {await store.redeemReset(resetBinding)}}}} message: {Text("This consumes one banked reset when eligible. It does not buy a reset.")}
    }
}

