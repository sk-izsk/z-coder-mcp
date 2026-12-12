import AppKit
import ImageIO
let size=1024
let bitmap=CGContext(data:nil,width:size,height:size,bitsPerComponent:8,bytesPerRow:size*4,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue)!
NSGraphicsContext.saveGraphicsState();NSGraphicsContext.current=NSGraphicsContext(cgContext:bitmap,flipped:false)
NSColor(srgbRed:0.03,green:0.05,blue:0.09,alpha:1).setFill();NSBezierPath(rect:NSRect(x:0,y:0,width:size,height:size)).fill()
func bubble(_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat,_ color:NSColor,_ right:Bool) {
 color.setFill();NSBezierPath(roundedRect:NSRect(x:x,y:y,width:w,height:h),xRadius:104,yRadius:104).fill()
 let tail=NSBezierPath();tail.move(to:NSPoint(x:x+(right ? w-170:160),y:y+35));tail.line(to:NSPoint(x:x+(right ? w-90:70),y:y-85));tail.line(to:NSPoint(x:x+(right ? w-275:285),y:y+35));tail.close();tail.fill()
}
bubble(387,302,450,430,NSColor(srgbRed:0.23,green:0.40,blue:0.70,alpha:1),true)
bubble(168,377,490,430,NSColor(srgbRed:0.71,green:0.82,blue:1,alpha:1),false)
NSColor(srgbRed:0.06,green:0.13,blue:0.24,alpha:1).setStroke()
let command=NSBezierPath();command.lineWidth=36;command.lineCapStyle = .round;command.lineJoinStyle = .round
command.move(to:NSPoint(x:300,y:654));command.line(to:NSPoint(x:370,y:584));command.line(to:NSPoint(x:300,y:514));command.move(to:NSPoint(x:439,y:514));command.line(to:NSPoint(x:524,y:514));command.stroke()
NSGraphicsContext.restoreGraphicsState()
let destination=CGImageDestinationCreateWithURL(URL(fileURLWithPath:CommandLine.arguments[1]) as CFURL,"public.png" as CFString,1,nil)!
CGImageDestinationAddImage(destination,bitmap.makeImage()!,nil)
guard CGImageDestinationFinalize(destination) else {fatalError("Icon export failed")}
