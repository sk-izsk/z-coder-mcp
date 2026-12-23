import SwiftUI

/// Marigold means one thing everywhere: something is waiting for the user.
extension Color {
    private static func pair(_ light:UInt32,_ dark:UInt32) -> Color {
        Color(UIColor {traits in
            let hex=traits.userInterfaceStyle == .dark ? dark:light
            return UIColor(red:CGFloat(hex>>16)/255,green:CGFloat(hex>>8&255)/255,blue:CGFloat(hex&255)/255,alpha:1)
        })
    }
    static let iris=pair(0x4351CC,0xA9B4FF)
    /// Behind white button text; plain iris is too pale for that in dark mode.
    static let action=pair(0x4351CC,0x5865E0)
    static let page=pair(0xF5F6FC,0x000000)
    static let panel=pair(0xFFFFFF,0x141621)
    static let mine=pair(0xE0E4FF,0x242D78)
    static let needsYou=pair(0x875100,0xF2A93B)
    static let needsYouFill=pair(0xFFEBC7,0x3A2806)
    /// Small text on the marigold card.
    static let needsYouNote=pair(0x6B4A14,0xD6BC8C)
    static let danger=pair(0xB3261E,0xFF9B94)
    /// Chart colours, checked together for colour blindness in both modes. Text never wears them.
    static let claudeMark=pair(0xC2476B,0xD9607F)
    static let codexMark=pair(0x4351CC,0x7483F2)
    static let online=pair(0x237A52,0x4CC38A)
}

/// A page created while the keyboard is still sliding away keeps a gap of its height, so wait for it to finish.
@MainActor func closeKeyboard() async {
    if UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder),to:nil,from:nil,for:nil) {try? await Task.sleep(for:.milliseconds(400))}
}

extension View {
    @ViewBuilder func primaryAction() -> some View {
        if #available(iOS 26, *) {buttonStyle(.glassProminent).tint(.action)} else {buttonStyle(.borderedProminent).tint(.action)}
    }
    /// A keyboard shortcut with no button of its own on screen. Its name shows when ⌘ is held.
    func shortcut(_ name:String,_ key:KeyEquivalent,action:@escaping ()->Void) -> some View {
        background {Button(name,action:action).keyboardShortcut(key).opacity(0).accessibilityHidden(true)}
    }
    @ViewBuilder func composerSurface() -> some View {
        if #available(iOS 26, *) {glassEffect(.regular,in:.rect(cornerRadius:26))} else {background(.regularMaterial,in:.rect(cornerRadius:26))}
    }
    func panel(needsYou:Bool=false) -> some View {
        padding(16).frame(maxWidth:.infinity,alignment:.leading)
            .background(needsYou ? Color.needsYouFill:.panel,in:.rect(cornerRadius:20))
            .overlay {if needsYou {RoundedRectangle(cornerRadius:20).strokeBorder(Color.needsYou.opacity(0.5))}}
    }
}

/// A plain choice on the marigold card, where the system's tinted grey turns muddy.
struct CardChoice:ButtonStyle {
    var selected=false
    @Environment(\.isEnabled) private var enabled
    func makeBody(configuration:Configuration) -> some View {
        configuration.label.padding(.horizontal,14).padding(.vertical,8).frame(minHeight:48).background(Color.panel,in:.rect(cornerRadius:14))
            .overlay {if selected {RoundedRectangle(cornerRadius:14).strokeBorder(Color.iris,lineWidth:2)}}
            .contentShape(.rect(cornerRadius:14)).opacity(!enabled ? 0.5:configuration.isPressed ? 0.7:1)
    }
}

struct PageBackground: View {var body:some View {Color.page.ignoresSafeArea()}}

/// The dot from the app icon.
struct NeedsYouDot: View {var body:some View {Circle().fill(Color.needsYou).frame(width:10,height:10).accessibilityHidden(true)}}

struct ProviderMark: View {
    let provider:String
    var size:CGFloat=40
    var body:some View {
        Text(provider=="claude" ? "Cl":"Cx").font(.subheadline.weight(.semibold)).foregroundStyle(provider=="claude" ? Color.primary:.iris)
            .frame(width:size,height:size).background(provider=="claude" ? Color.primary.opacity(0.1):.iris.opacity(0.16),in:.rect(cornerRadius:size*0.3)).accessibilityHidden(true)
    }
}
