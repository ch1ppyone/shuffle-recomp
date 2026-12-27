// Regenerate with swift launcher/tools/ribbon-ru.swift launcher/assets/Prompts-ru.png
// The four cells follow the regular prompt atlas in launcher/tools/prompts.swift.
import AppKit

let bitmap = NSBitmapImageRep(
  bitmapDataPlanes: nil, pixelsWide: 1280, pixelsHigh: 80, bitsPerSample: 8, samplesPerPixel: 4,
  hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
let ctx = NSGraphicsContext(bitmapImageRep: bitmap)!
NSGraphicsContext.current = ctx
func rgb(_ n: Int) -> NSColor {
  NSColor(
    srgbRed: CGFloat(n >> 16) / 255, green: CGFloat((n >> 8) & 255) / 255,
    blue: CGFloat(n & 255) / 255, alpha: 1)
}
func box(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat, _ color: NSColor) {
  color.setFill()
  NSBezierPath(roundedRect: NSRect(x: x, y: y, width: w, height: h), xRadius: r, yRadius: r).fill()
}

func ribbon(_ text: String, _ x: CGFloat, _ y: CGFloat, _ width: CGFloat, _ ink: CGFloat) {
  ctx.saveGraphicsState()
  ctx.cgContext.translateBy(x:x,y:y)
  box(0,0,width,80,0,rgb(0xffb400))
  let font = NSFont.systemFont(ofSize: 64, weight: .heavy)
  let size = (text as NSString).size(withAttributes:[.font:font])
  ctx.cgContext.translateBy(x:(width-ink)/2-8,y:0)
  ctx.cgContext.concatenate(CGAffineTransform(a:ink/size.width,b:0,c:0.21,d:1,tx:0,ty:0))
  for (offset, color) in [(2,rgb(0x781500)), (0,rgb(0xe81300))] {
    (text as NSString).draw(at:NSPoint(x:0,y:CGFloat(offset)+1),withAttributes:[.font:font,.foregroundColor:color])
  }
  ctx.restoreGraphicsState()
}
for (i,word) in ["ВВОД","ОПЦИИ","МЕНЮ","КЛАВИШУ"].enumerated() {
  ribbon(word,CGFloat(i*320),0,320,[242,274,238,298][i])
}
try bitmap.representation(using: .png, properties: [:])!.write(
  to: URL(fileURLWithPath: CommandLine.arguments[1]))
