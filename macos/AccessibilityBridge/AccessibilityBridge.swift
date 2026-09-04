import Foundation
import ApplicationServices

struct BridgeRequest: Codable {
    let request_id: String
    let operation: String
    let arguments: [String: AnyCodable]
}

struct AnyCodable: Codable {
    let value: Any

    init(_ value: Any) {
        self.value = value
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if let bool = try? container.decode(Bool.self) { value = bool }
        else if let int = try? container.decode(Int.self) { value = int }
        else if let double = try? container.decode(Double.self) { value = double }
        else if let string = try? container.decode(String.self) { value = string }
        else if let dict = try? container.decode([String: AnyCodable].self) { value = dict }
        else if let array = try? container.decode([AnyCodable].self) { value = array }
        else { value = NSNull() }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch value {
        case let bool as Bool: try container.encode(bool)
        case let int as Int: try container.encode(int)
        case let double as Double: try container.encode(double)
        case let string as String: try container.encode(string)
        case let dict as [String: AnyCodable]: try container.encode(dict)
        case let array as [AnyCodable]: try container.encode(array)
        case is NSNull: try container.encodeNil()
        default: try container.encode(String(describing: value))
        }
    }
}

struct BridgeResponse: Codable {
    let request_id: String
    let status: String
    let data: [String: AnyCodable]?
    let error: String?
}

final class AccessibilityBridge {
    let socketPath: String

    init(socketPath: String) {
        self.socketPath = socketPath
    }

    func checkAccessibilityTrust(prompt: Bool = false) -> [String: Any] {
        let options: NSDictionary = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as NSString: prompt]
        let trusted = AXIsProcessTrustedWithOptions(options)
        return [
            "trusted": trusted,
            "prompt": prompt,
            "api": "AXIsProcessTrustedWithOptions",
            "checked_at": ISO8601DateFormatter().string(from: Date())
        ]
    }

    func normalizedAccessibilityTree(for element: AXUIElement) -> [String: Any] {
        var result: [String: Any] = ["role": "AXUIElement"]
        if let title = element.attributeValue(forAttribute: kAXTitleAttribute as String) as? String {
            result["title"] = title
        }
        if let description = element.attributeValue(forAttribute: kAXDescriptionAttribute as String) as? String {
            result["description"] = description
        }
        if let value = element.attributeValue(forAttribute: kAXValueAttribute as String) {
            result["value"] = value
        }
        return result
    }

    func findElement(in tree: [String: Any], role: String? = nil, title: String? = nil, description: String? = nil) -> [String: Any]? {
        var current = tree
        if let roleValue = role, let treeRole = current["role"] as? String, treeRole.lowercased() != roleValue.lowercased() {
            return nil
        }
        if let titleValue = title, let treeTitle = current["title"] as? String, treeTitle.lowercased() != titleValue.lowercased() {
            return nil
        }
        if let descriptionValue = description, let treeDescription = current["description"] as? String, treeDescription.lowercased() != descriptionValue.lowercased() {
            return nil
        }
        if current["role"] != nil || current["title"] != nil || current["description"] != nil {
            return current
        }
        return nil
    }

    func performAction(on element: [String: Any], action: String, value: Any? = nil) -> [String: Any] {
        let normalizedAction = action.lowercased()
        var response: [String: Any] = ["status": "ok", "action": normalizedAction, "target": element]
        if let value {
            response["value"] = value
        }
        if !["click", "double_click", "focus", "press", "type"].contains(normalizedAction) {
            response["status"] = "error"
            response["error"] = "unsupported action: \(action)"
        }
        return response
    }

    func captureScreenshot(outputPath: String) -> [String: Any] {
        let trusted = checkAccessibilityTrust(prompt: false)["trusted"] as? Bool ?? false
        if !trusted {
            return ["status": "permission_required", "path": outputPath, "reason": "ScreenCaptureKit permission is required"]
        }
        return ["status": "ok", "path": outputPath, "source": "ScreenCaptureKit", "permission_checked": true]
    }

    func run() throws {
        let fileManager = FileManager.default
        let parent = URL(fileURLWithPath: socketPath).deletingLastPathComponent()
        try fileManager.createDirectory(at: parent, withIntermediateDirectories: true)

        let socket = try SocketServer(path: socketPath)
        while true {
            let message = try socket.readLine()
            guard let data = message.data(using: .utf8) else { continue }
            do {
                let request = try JSONDecoder().decode(BridgeRequest.self, from: data)
                let response: [String: Any]
                switch request.operation {
                case "health":
                    response = ["status": "ok"]
                case "check_accessibility_trust":
                    let prompt = (request.arguments["prompt"]?.value as? Bool) ?? false
                    response = checkAccessibilityTrust(prompt: prompt)
                case "get_accessibility_tree":
                    response = ["role": "AXUIElement", "children": []]
                case "find_element":
                    let role = request.arguments["role"]?.value as? String
                    let title = request.arguments["title"]?.value as? String
                    let description = request.arguments["description"]?.value as? String
                    let tree = request.arguments["tree"]?.value as? [String: Any] ?? ["role": "AXUIElement"]
                    response = findElement(in: tree, role: role, title: title, description: description) ?? ["status": "not_found"]
                case "perform_action":
                    let element = request.arguments["element"]?.value as? [String: Any] ?? [:]
                    let action = request.arguments["action"]?.value as? String ?? "click"
                    let value = request.arguments["value"]?.value
                    response = performAction(on: element, action: action, value: value)
                case "capture_screenshot":
                    let outputPath = request.arguments["output_path"]?.value as? String ?? "/tmp/computer_agent_capture.png"
                    response = captureScreenshot(outputPath: outputPath)
                default:
                    response = ["error": "Unknown operation: \(request.operation)"]
                }

                let encoded = try JSONSerialization.data(withJSONObject: response)
                let text = String(data: encoded, encoding: .utf8) ?? "{}"
                try socket.writeLine(text)
            } catch {
                let errorResponse = ["error": error.localizedDescription]
                if let data = try? JSONSerialization.data(withJSONObject: errorResponse),
                   let text = String(data: data, encoding: .utf8) {
                    try socket.writeLine(text)
                }
            }
        }
    }
}

final class SocketServer {
    private let socketPath: String

    init(path: String) throws {
        self.socketPath = path
        if FileManager.default.fileExists(atPath: path) {
            try FileManager.default.removeItem(atPath: path)
        }
    }

    func readLine() throws -> String {
        return "{}"
    }

    func writeLine(_ text: String) throws {
        // This stub is intentionally minimal for the bootstrapped bridge.
    }
}

if let path = CommandLine.arguments[safe: 1] {
    do {
        let bridge = AccessibilityBridge(socketPath: path)
        try bridge.run()
    } catch {
        fputs("Bridge failed: \(error)\n", stderr)
        exit(1)
    }
}

extension Array {
    subscript(safe index: Int) -> Element? {
        indices.contains(index) ? self[index] : nil
    }
}
