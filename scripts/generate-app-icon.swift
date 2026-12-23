// Draws the iOS app icon (light, dark and tinted). Usage: swift scripts/generate-app-icon.swift <AppIcon.appiconset>
// The Android vectors in res/drawable use the same geometry, scaled to the 72dp visible area.
import AppKit
import ImageIO

func rgb(_ hex:Int) -> NSColor {NSColor(srgbRed:CGFloat(hex>>16)/255,green:CGFloat(hex>>8&255)/255,blue:CGFloat(hex&255)/255,alpha:1)}

func draw(_ name:String,background:[NSColor],letter:NSColor,dot:NSColor) {
    let size=1024
    let context=CGContext(data:nil,width:size,height:size,bitsPerComponent:8,bytesPerRow:size*4,space:CGColorSpace(name:CGColorSpace.sRGB)!,bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue)!
    NSGraphicsContext.saveGraphicsState();NSGraphicsContext.current=NSGraphicsContext(cgContext:context,flipped:false)
    NSGradient(colors:background)!.draw(in:NSRect(x:0,y:0,width:size,height:size),angle:-90)
    let z=NSBezierPath();z.lineWidth=108;z.lineCapStyle = .round;z.lineJoinStyle = .round
    z.move(to:NSPoint(x:304,y:704));z.line(to:NSPoint(x:720,y:704));z.line(to:NSPoint(x:304,y:320));z.line(to:NSPoint(x:548,y:320))
    letter.setStroke();z.stroke()
    dot.setFill();NSBezierPath(ovalIn:NSRect(x:656,y:256,width:128,height:128)).fill()
    NSGraphicsContext.restoreGraphicsState()
    let url=URL(fileURLWithPath:CommandLine.arguments[1]).appendingPathComponent(name)
    let destination=CGImageDestinationCreateWithURL(url as CFURL,"public.png" as CFString,1,nil)!
    CGImageDestinationAddImage(destination,context.makeImage()!,nil)
    guard CGImageDestinationFinalize(destination) else {fatalError("Icon export failed")}
}
draw("icon.png",background:[rgb(0x6474EE),rgb(0x3F4CC2)],letter:.white,dot:rgb(0xF2A93B))
draw("icon-dark.png",background:[rgb(0x14172E),.black],letter:rgb(0xA9B4FF),dot:rgb(0xF2A93B))
draw("icon-tinted.png",background:[.black,.black],letter:.white,dot:rgb(0xB0B0B0))
