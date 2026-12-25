// OCR local con el Vision de macOS. No sale nada del computador.
//   swiftc -O ocr.swift -o mch-ocr && ./mch-ocr pagina.png
// Imprime [{"texto","x0","y0","x1","y1","confianza"}], cajas de 0 a 1 con origen arriba a la izquierda.
import Foundation
import ImageIO
import Vision

func salir(_ mensaje: String) -> Never {
    FileHandle.standardError.write((mensaje + "\n").data(using: .utf8)!)
    exit(1)
}

guard CommandLine.arguments.count == 2 else { salir("uso: mch-ocr imagen.png") }
let url = URL(fileURLWithPath: CommandLine.arguments[1])
guard let fuente = CGImageSourceCreateWithURL(url as CFURL, nil),
      let imagen = CGImageSourceCreateImageAtIndex(fuente, 0, nil) else { salir("no se pudo abrir la imagen") }

let pedido = VNRecognizeTextRequest()
pedido.recognitionLevel = .accurate
pedido.recognitionLanguages = ["es-ES"]
pedido.usesLanguageCorrection = true

do { try VNImageRequestHandler(cgImage: imagen, options: [:]).perform([pedido]) }
catch { salir("Vision: \(error.localizedDescription)") }

var lineas: [[String: Any]] = []
for o in pedido.results ?? [] {
    guard let c = o.topCandidates(1).first else { continue }
    let b = o.boundingBox   // Vision mide desde abajo
    lineas.append(["texto": c.string,
                   "x0": Double(b.minX), "y0": Double(1 - b.maxY),
                   "x1": Double(b.maxX), "y1": Double(1 - b.minY),
                   "confianza": Double(c.confidence)])
}
let salida = try! JSONSerialization.data(withJSONObject: lineas)
FileHandle.standardOutput.write(salida)
