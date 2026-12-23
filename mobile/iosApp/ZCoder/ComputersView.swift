import SwiftUI
import Shared
import VisionKit
import AVFoundation

struct ComputersView: View {
    let store:BridgeStore
    let connect:()->Void
    let openChats:()->Void
    var body:some View {
        List {
            ForEach(store.computers.sorted {$0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending}) {computer in
                Section {
                    Button {Task {if store.selectedComputer != computer.id {await store.switchComputer(computer.id)};if store.online {openChats()}}} label: {
                        HStack(spacing:14) {
                            Image(systemName:"desktopcomputer").font(.title3).foregroundStyle(Color.iris)
                            VStack(alignment:.leading,spacing:2) {
                                Text(computer.name).font(.headline).foregroundStyle(Color.primary)
                                Text(status(computer)).font(.subheadline).foregroundStyle(computer.status=="online" ? Color.online:computer.status=="pair_again" ? .needsYou:.secondary)
                            }
                        }.padding(.vertical,6)
                    }.accessibilityIdentifier("connectedComputer")
                    if computer.status=="pair_again" {Button("Pair again",action:connect)}
                    if store.selectedComputer==computer.id {NavigationLink("Health and devices") {ComputerSettingsView(store:store,computer:computer)}}
                }.listRowBackground(Color.panel)
            }
            Section {
                Button("Add a computer",systemImage:"plus",action:connect).accessibilityIdentifier("addComputer")
            }.listRowBackground(Color.panel)
        }.scrollContentBackground(.hidden).background(PageBackground()).navigationTitle("Computers")
    }
    private func status(_ computer:ComputerProfile) -> String {
        switch computer.status {case "online":"Online";case "pair_again":"Needs pairing again";case "offline":"Offline";default:"Checking…"}
    }
}

struct ComputerSettingsView: View {
    let store:BridgeStore
    let computer:ComputerProfile
    @State private var removing=false
    @State private var revoking:PairedDevice?
    @Environment(\.dismiss) private var dismiss
    var body:some View {
        List {
            Section("Health") {
                LabeledContent("Companion",value:store.online ? "Running"+(store.health.map {", version "+$0.version} ?? ""):"Not reachable")
                if let scan=store.health?.lastScan {LabeledContent("Last looked for new messages",value:shortTime(scan.doubleValue))}
                if let issues=store.health?.issues,issues>0 {LabeledContent("Unreadable chats",value:"\(issues)")}
                ForEach((store.health?.providers ?? [:]).sorted {$0.key<$1.key},id:\.key) {name,provider in
                    VStack(alignment:.leading,spacing:3) {
                        LabeledContent(name=="claude" ? "Claude":"Codex",value:provider.version ?? "Unknown version")
                        Text(provider.detail).font(.footnote).foregroundStyle(provider.ok ? Color.secondary:.needsYou)
                    }
                }
            }.listRowBackground(Color.panel)
            if let hooks=store.health?.hooks,!hooks.projects.isEmpty || !hooks.missing.isEmpty {
                Section {
                    if !hooks.projects.isEmpty {LabeledContent("Set up",value:hooks.projects.joined(separator:", "))}
                    if !hooks.missing.isEmpty {LabeledContent("Not set up",value:hooks.missing.joined(separator:", "))}
                } header: {Text("Answering from this device")} footer: {if !hooks.missing.isEmpty {Text("Add a project with “make hooks project=<folder>” on the Mac.")}}.listRowBackground(Color.panel)
            }
            if let alerts=store.alerts {
                Section {
                    toggle("questions","Questions",alerts.questions);toggle("approvals","Permission requests",alerts.approvals);toggle("failures","Failed tasks",alerts.failures)
                    toggle("finished","Finished tasks",alerts.finished);toggle("messages","Every new message",alerts.messages);toggle("quota","Usage limits and resets",alerts.quota);toggle("summary","Daily summary at 8 pm",alerts.summary);toggle("quiet","Quiet hours",alerts.quiet)
                    if alerts.quiet {clock("quietFrom","From",alerts.quietFrom);clock("quietTo","Until",alerts.quietTo)}
                    Button("Allow notifications",systemImage:"bell") {Task {await store.allowNotifications()}}
                } header: {Text("Alerts on this device")} footer: {Text(store.pushStatus)}.listRowBackground(Color.panel)
            }
            Section("Paired devices") {
                ForEach(store.devices,id:\.id) {device in
                    HStack {
                        VStack(alignment:.leading) {Text(device.name);Text(device.current ? "This device":"Paired \(shortTime(device.createdAt))").font(.footnote).foregroundStyle(.secondary)}
                        Spacer()
                        if !device.current {Button("Revoke",role:.destructive) {revoking=device}.buttonStyle(.borderless)}
                    }
                }
            }.listRowBackground(Color.panel)
            Section {Button("Remove \(computer.name) from this device",role:.destructive) {removing=true}} footer: {if let error=store.error {Text(error)}}.listRowBackground(Color.panel)
        }.scrollContentBackground(.hidden).background(PageBackground()).navigationTitle(computer.name).navigationBarTitleDisplayMode(.inline)
        .task(id:store.online) {if store.online {await store.loadComputer()}}
        .confirmationDialog("Revoke \(revoking?.name ?? "")?",isPresented:Binding(get:{revoking != nil},set:{if !$0 {revoking=nil}}),titleVisibility:.visible) {
            Button("Revoke",role:.destructive) {if let revoking {Task {await store.revoke(revoking)}};revoking=nil}
        } message: {Text("It loses access right away and has to be paired again.")}
        .confirmationDialog("Remove \(computer.name)?",isPresented:$removing,titleVisibility:.visible) {
            Button("Remove",role:.destructive) {store.disconnect();dismiss()}
        } message: {Text("This device forgets its key. Nothing on the Mac is deleted.")}
    }
}

extension ComputerSettingsView {
    private func toggle(_ name:String,_ label:String,_ on:Bool) -> some View {Toggle(label,isOn:Binding(get:{on},set:{value in Task {await store.setAlert(name,value)}}))}
    private func clock(_ name:String,_ label:String,_ value:String) -> some View {
        let parts=value.split(separator:":").compactMap {Int($0)}
        let date=Calendar.current.date(bySettingHour:parts.first ?? 0,minute:parts.last ?? 0,second:0,of:Date()) ?? Date()
        return DatePicker(label,selection:Binding(get:{date},set:{next in
            let time=Calendar.current.dateComponents([.hour,.minute],from:next)
            Task {await store.setAlert(name,String(format:"%02d:%02d",time.hour ?? 0,time.minute ?? 0))}
        }),displayedComponents:.hourAndMinute)
    }
}

struct OfflineView: View {
    let store:BridgeStore
    let reconnect:()->Void
    var body:some View {
        let name=store.computers.first {$0.id==store.selectedComputer}?.name ?? "Your Mac"
        ContentUnavailableView {Label(store.keyRejected ? "Pair \(name) again":"\(name) is offline",systemImage:store.keyRejected ? "key":"desktopcomputer.trianglebadge.exclamationmark")}
            description: {Text(store.error ?? "Reconnecting. Your draft is kept and sending is paused.")}
            actions: {Button(store.keyRejected ? "Pair again":"Try again") {if store.keyRejected {reconnect()} else {Task {await store.retry()}}}.primaryAction()}
            .background(PageBackground())
    }
}

struct ConnectionSheet: View {
    @Bindable var store:BridgeStore
    @State private var link=""
    @State private var remember=true
    @State private var validation:String?
    @State private var scanning=false
    @State private var codeMode=false
    @State private var address=""
    @State private var code=""
    @State private var fingerprint=""
    @State private var scannedAddress=""
    @Environment(\.dismiss) private var dismiss
    var body:some View {
        NavigationStack {
            ZStack {
                Color.panel.ignoresSafeArea() // On black, the sheet needs a visible edge.
                ScrollView {VStack(alignment:.leading,spacing:20) {
                    Text("On the Mac, open the Z Coder pairing page and scan its QR code, or enter its details below.").foregroundStyle(.secondary)
                    Button("Scan QR code",systemImage:"qrcode.viewfinder") {
                        Task {
                            guard DataScannerViewController.isSupported else {validation="Camera scanning is unavailable on this device. Paste the connection link instead.";return}
                            let status=AVCaptureDevice.authorizationStatus(for:.video)
                            var allowed=status == .authorized
                            if status == .notDetermined {allowed=await AVCaptureDevice.requestAccess(for:.video)}
                            if allowed && DataScannerViewController.isAvailable {scanning=true}
                            else {validation="Allow camera access in Settings, or paste the connection link instead."}
                        }
                    }.primaryAction()
                    Toggle("Use connection code",isOn:$codeMode)
                    if codeMode {
                        VStack(alignment:.leading,spacing:6) {
                            Text("Computer address").font(.caption).foregroundStyle(.secondary)
                            TextField("Computer address",text:$address,prompt:Text("192.168.1.10:47932").foregroundColor(.secondary)).accessibilityLabel("Computer address").accessibilityIdentifier("pairAddress").keyboardType(.numbersAndPunctuation).textInputAutocapitalization(.never).autocorrectionDisabled().textFieldStyle(.roundedBorder)
                        }
                        VStack(alignment:.leading,spacing:6) {
                            Text("6-character code").font(.caption).foregroundStyle(.secondary)
                            TextField("6-character code",text:$code,prompt:Text("AB2CD3").foregroundColor(.secondary)).accessibilityLabel("6-character code").accessibilityIdentifier("pairCode").textInputAutocapitalization(.characters).autocorrectionDisabled().textFieldStyle(.roundedBorder).onChange(of:code) {_,value in code=String(value.uppercased().filter {$0.isLetter || $0.isNumber}.prefix(6))}
                        }
                        Text("Enter the address below your computer's QR. The code expires after five minutes.").font(.caption).foregroundStyle(.secondary)
                    } else {
                        SecureField("Connection link",text:$link).textInputAutocapitalization(.never).autocorrectionDisabled().textFieldStyle(.roundedBorder).accessibilityIdentifier("connectionLink")
                        Toggle("Remember securely on this device",isOn:$remember)
                    }
                    if let validation {Text(validation).font(.footnote).foregroundStyle(Color.danger)}
                    Button("Connect") {
                        if codeMode {Task {await closeKeyboard();if await store.pair(address:address,code:code,fingerprint:address==scannedAddress ? fingerprint:"") {dismiss()} else {validation=store.error}}}
                        else {do {_=try BridgeCodec.shared.connection(link:link);Task {await closeKeyboard();dismiss();await store.connect(link,remember:remember)}}
                        catch {validation="Paste the complete private connection link from your Mac."}}
                    }.primaryAction().disabled(codeMode ? code.count != 6 || address.isEmpty:link.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty).accessibilityIdentifier("confirmConnection")
                }.padding(24).frame(maxWidth:560)}
            }.navigationTitle("Connect your Mac").toolbar {Button("Cancel") {dismiss()}}
        }.presentationDetents([.large])
        .fullScreenCover(isPresented:$scanning) {
            NavigationStack {
                CameraQRScanner {value in
                    do {if value.hasPrefix("zcoder-pair:") {let scanned=try BridgeCodec.shared.pairingScan(value:value);address=scanned.address.replacingOccurrences(of:"https://",with:"");code=scanned.code;fingerprint=scanned.fingerprint;scannedAddress=address;codeMode=true} else {link=try BridgeCodec.shared.scannedConnection(value:value);codeMode=false};validation=nil}
                    catch {validation="This is not a valid Z Coder connection QR."}
                    scanning=false
                } failed:{validation="Camera scanning is unavailable. Paste the connection link instead.";scanning=false}
                .ignoresSafeArea(edges:.bottom).navigationTitle("Scan your Mac's QR")
                .toolbar {Button("Cancel") {scanning=false}}
            }
        }
    }
}

private struct CameraQRScanner: UIViewControllerRepresentable {
    let found:(String)->Void
    let failed:()->Void
    func makeCoordinator() -> Coordinator {Coordinator(found:found,failed:failed)}
    func makeUIViewController(context:Context) -> DataScannerViewController {
        let controller=DataScannerViewController(recognizedDataTypes:[.barcode(symbologies:[.qr])],qualityLevel:.balanced,recognizesMultipleItems:false,isHighFrameRateTrackingEnabled:false,isPinchToZoomEnabled:true,isGuidanceEnabled:true,isHighlightingEnabled:true)
        controller.delegate=context.coordinator
        DispatchQueue.main.async {do {try controller.startScanning()} catch {failed()}}
        return controller
    }
    func updateUIViewController(_ controller:DataScannerViewController,context:Context) {}
    static func dismantleUIViewController(_ controller:DataScannerViewController,coordinator:Coordinator) {controller.stopScanning()}
    @MainActor final class Coordinator:NSObject,DataScannerViewControllerDelegate {
        let found:(String)->Void;let failed:()->Void;private var handled=false
        init(found:@escaping (String)->Void,failed:@escaping ()->Void) {self.found=found;self.failed=failed}
        func dataScanner(_ dataScanner:DataScannerViewController,didAdd addedItems:[RecognizedItem],allItems:[RecognizedItem]) {
            guard !handled else {return}
            for item in addedItems {if case .barcode(let barcode)=item,let value=barcode.payloadStringValue {handled=true;dataScanner.stopScanning();found(value);return}}
        }
        func dataScanner(_ dataScanner:DataScannerViewController,becameUnavailableWithError error:DataScannerViewController.ScanningUnavailable) {guard !handled else {return};handled=true;failed()}
    }
}

