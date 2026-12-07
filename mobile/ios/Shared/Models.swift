import Foundation

// Mirrors the PrintRelay server's JSON (snake_case is converted by the decoder).

struct PRUser: Codable, Hashable {
    var id: String
    var username: String
    var displayName: String
    var role: String
    var isAdmin: Bool
}

struct PRLocation: Codable, Hashable {
    var id: String
    var name: String
    var address: String?
}

struct PRPrinterOption: Codable, Hashable {
    var label: String
    var choices: [String]
    var `default`: String?
}

struct PRPrinter: Codable, Identifiable, Hashable {
    var id: String
    var name: String
    var displayName: String
    var description: String?
    var location: String?
    var state: String
    var stateMessage: String?
    var isDefault: Bool
    var online: Bool
    var hidden: Bool?
    var present: Bool?
    var connector: PRLocation
    var options: [String: PRPrinterOption]?

    var supportsDuplex: Bool { (options?["Duplex"]?.choices.count ?? 2) > 1 }
    var statusText: String {
        guard online else { return "Offline" }
        let s = state.capitalized
        if let m = stateMessage, !m.isEmpty { return "\(s) — \(m)" }
        return s
    }
}

struct PRJob: Codable, Identifiable, Hashable {
    var id: String
    var title: String?
    var state: String
    var message: String?
    var printerLabel: String?
    var locationLabel: String?
    var username: String?
    var createdAt: Double
    var pages: Int?
    var fileAvailable: Bool?
    var cancelRequested: Bool?

    var isActive: Bool { ["queued", "dispatched", "printing"].contains(state) }
    var created: Date { Date(timeIntervalSince1970: createdAt) }
    var stateText: String {
        if isActive && (cancelRequested ?? false) { return "Canceling" }
        return state == "dispatched" ? "Sending" : state.capitalized
    }
}

struct PRTokenResponse: Codable {
    var token: String
    var tokenId: String
    var user: PRUser
    var serverVersion: String?
}

enum PRSides: String, Codable, CaseIterable, Identifiable {
    case printerDefault = "", oneSided = "one-sided", longEdge = "two-sided-long-edge", shortEdge = "two-sided-short-edge"
    var id: String { rawValue }
    var label: String {
        switch self {
        case .printerDefault: return "Printer default"
        case .oneSided: return "Off"
        case .longEdge: return "Long edge"
        case .shortEdge: return "Short edge"
        }
    }
}

enum PRColor: String, Codable, CaseIterable, Identifiable {
    case printerDefault = "", color = "color", monochrome = "monochrome"
    var id: String { rawValue }
    var label: String {
        switch self {
        case .printerDefault: return "Printer default"
        case .color: return "Color"
        case .monochrome: return "Black & white"
        }
    }
}

struct PRPrintOptions: Hashable {
    var copies: Int = 1
    var pageRanges: String = ""
    var sides: PRSides = .printerDefault
    var color: PRColor = .printerDefault
    var fitToPage: Bool = false

    var json: String {
        var d: [String: Any] = ["copies": copies]
        let pr = pageRanges.replacingOccurrences(of: " ", with: "")
        if !pr.isEmpty { d["page_ranges"] = pr }
        if sides != .printerDefault { d["sides"] = sides.rawValue }
        if color != .printerDefault { d["color"] = color.rawValue }
        if fitToPage { d["fit_to_page"] = true }
        let data = (try? JSONSerialization.data(withJSONObject: d)) ?? Data("{}".utf8)
        return String(decoding: data, as: UTF8.self)
    }
}

/// printrelay://pair?server=https://print.example.com&code=ABCD2345
struct PRPairLink {
    var server: String
    var code: String

    init?(_ url: URL) {
        guard url.scheme?.lowercased() == "printrelay",
              let comps = URLComponents(url: url, resolvingAgainstBaseURL: false),
              let server = comps.queryItems?.first(where: { $0.name == "server" })?.value,
              let code = comps.queryItems?.first(where: { $0.name == "code" })?.value else { return nil }
        self.server = server
        self.code = code
    }

    init?(string: String) {
        guard let url = URL(string: string.trimmingCharacters(in: .whitespacesAndNewlines)) else { return nil }
        self.init(url)
    }
}

extension Array where Element == PRPrinter {
    /// Printers grouped by location, in a stable order (default/online first inside a group).
    var byLocation: [(location: PRLocation, printers: [PRPrinter])] {
        var order: [String] = []
        var groups: [String: (PRLocation, [PRPrinter])] = [:]
        for p in self {
            if groups[p.connector.id] == nil { order.append(p.connector.id); groups[p.connector.id] = (p.connector, []) }
            groups[p.connector.id]!.1.append(p)
        }
        return order.map { id in
            let g = groups[id]!
            return (g.0, g.1.sorted { ($0.isDefault ? 0 : 1, $0.online ? 0 : 1, $0.displayName) < ($1.isDefault ? 0 : 1, $1.online ? 0 : 1, $1.displayName) })
        }
    }
}
