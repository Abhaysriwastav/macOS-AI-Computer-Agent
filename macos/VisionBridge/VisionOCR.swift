import Foundation
import Vision
import CoreGraphics
import ImageIO

struct MatchBox: Codable {
    let x: Double
    let y: Double
    let width: Double
    let height: Double
    let center_x: Double
    let center_y: Double
}

struct MatchItem: Codable {
    let text: String
    let confidence: Double
    let box: MatchBox
}

struct OCRResult: Codable {
    let status: String
    let image_width: Double
    let image_height: Double
    let matches: [MatchItem]
    let error: String?
}

func runOCR(imagePath: String, searchTerm: String? = nil) {
    let url = URL(fileURLWithPath: imagePath)
    guard let imageSource = CGImageSourceCreateWithURL(url as CFURL, nil),
          let cgImage = CGImageSourceCreateImageAtIndex(imageSource, 0, nil) else {
        let errRes = OCRResult(status: "error", image_width: 0, image_height: 0, matches: [], error: "Could not load image at \(imagePath)")
        outputJSON(errRes)
        return
    }

    let imgWidth = Double(cgImage.width)
    let imgHeight = Double(cgImage.height)

    let request = VNRecognizeTextRequest { (request, error) in
        if let error = error {
            let errRes = OCRResult(status: "error", image_width: imgWidth, image_height: imgHeight, matches: [], error: error.localizedDescription)
            outputJSON(errRes)
            return
        }

        guard let observations = request.results as? [VNRecognizedTextObservation] else {
            let emptyRes = OCRResult(status: "ok", image_width: imgWidth, image_height: imgHeight, matches: [], error: nil)
            outputJSON(emptyRes)
            return
        }

        var matches: [MatchItem] = []
        let lowerSearch = searchTerm?.lowercased().trimmingCharacters(in: .whitespacesAndNewlines)

        for obs in observations {
            guard let candidate = obs.topCandidates(1).first else { continue }
            let candidateText = candidate.string
            let lowerCandidate = candidateText.lowercased()

            if let search = lowerSearch, !search.isEmpty {
                if !lowerCandidate.contains(search) && !search.contains(lowerCandidate) {
                    continue
                }
            }

            // Vision bounding box has (0, 0) at lower-left corner
            let normBox = obs.boundingBox
            let pixelX = normBox.origin.x * imgWidth
            let pixelWidth = normBox.size.width * imgWidth
            let pixelHeight = normBox.size.height * imgHeight
            // Convert to macOS top-left origin
            let pixelY = (1.0 - normBox.origin.y - normBox.size.height) * imgHeight
            let centerX = pixelX + (pixelWidth / 2.0)
            let centerY = pixelY + (pixelHeight / 2.0)

            let box = MatchBox(
                x: pixelX,
                y: pixelY,
                width: pixelWidth,
                height: pixelHeight,
                center_x: centerX,
                center_y: centerY
            )

            matches.append(MatchItem(
                text: candidateText,
                confidence: Double(candidate.confidence),
                box: box
            ))
        }

        let result = OCRResult(
            status: "ok",
            image_width: imgWidth,
            image_height: imgHeight,
            matches: matches,
            error: nil
        )
        outputJSON(result)
    }

    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = true

    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    do {
        try handler.perform([request])
    } catch {
        let errRes = OCRResult(status: "error", image_width: imgWidth, image_height: imgHeight, matches: [], error: error.localizedDescription)
        outputJSON(errRes)
    }
}

func outputJSON<T: Encodable>(_ value: T) {
    let encoder = JSONEncoder()
    encoder.outputFormatting = .prettyPrinted
    if let data = try? encoder.encode(value), let str = String(data: data, encoding: .utf8) {
        print(str)
    }
}

// Entry Point
let args = CommandLine.arguments
if args.count < 2 {
    let res = OCRResult(status: "error", image_width: 0, image_height: 0, matches: [], error: "Usage: VisionOCR <image_path> [search_term]")
    outputJSON(res)
    exit(1)
}

let imagePath = args[1]
let searchTerm = args.count > 2 ? args[2] : nil
runOCR(imagePath: imagePath, searchTerm: searchTerm)
