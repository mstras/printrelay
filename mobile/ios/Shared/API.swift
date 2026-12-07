import Foundation
import UniformTypeIdentifiers
#if canImport(UIKit)
import UIKit
#endif

struct PRError: LocalizedError {
    var message: String
    var status: Int = 0
    var errorDescription: String? { message }
    static let notSignedIn = PRError(message: "Open PrintRelay and sign in first.", status: 401)
}

/// Talks to the PrintRelay server's REST API with the account's API token.
final class PRClient {
    static let shared = PRClient()

    private let session: URLSession = {
        let c = URLSessionConfiguration.default
        c.timeoutIntervalForRequest = 60
        c.timeoutIntervalForResource = 600
        c.waitsForConnectivity = true
        return URLSession(configuration: c)
    }()

    private let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }()

    static var deviceName: String {
        #if canImport(UIKit)
        return UIDevice.current.name
        #else
        return Host.current().localizedName ?? "device"
        #endif
    }

    static func normalize(server raw: String) -> String {
        var s = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if !s.lowercased().hasPrefix("http://") && !s.lowercased().hasPrefix("https://") { s = "https://" + s }
        while s.hasSuffix("/") { s.removeLast() }
        return s
    }

    // MARK: plumbing

    private func request(_ path: String, method: String = "GET", json: [String: Any]? = nil,
                         server: String? = nil, auth: Bool = true) throws -> URLRequest {
        guard let base = server ?? PRStore.serverURL, let url = URL(string: base + path) else { throw PRError.notSignedIn }
        var r = URLRequest(url: url)
        r.httpMethod = method
        if auth {
            guard let t = PRStore.token else { throw PRError.notSignedIn }
            r.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization")
        }
        if let json {
            r.httpBody = try JSONSerialization.data(withJSONObject: json)
            r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        return r
    }

    private func check(_ data: Data, _ resp: URLResponse) throws {
        guard let http = resp as? HTTPURLResponse else { throw PRError(message: "No response from the server") }
        guard (200..<300).contains(http.statusCode) else {
            let msg = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["error"] as? String
            throw PRError(message: msg ?? "Server error (HTTP \(http.statusCode))", status: http.statusCode)
        }
    }

    private func send<T: Decodable>(_ r: URLRequest, as: T.Type) async throws -> T {
        let (data, resp) = try await session.data(for: r)
        try check(data, resp)
        return try decoder.decode(T.self, from: data)
    }

    private func sendIgnoringBody(_ r: URLRequest) async throws {
        let (data, resp) = try await session.data(for: r)
        try check(data, resp)
    }

    // MARK: sign in / out

    @discardableResult
    func signIn(server: String, username: String, password: String) async throws -> PRUser {
        let s = Self.normalize(server: server)
        let r = try request("/api/auth/token", method: "POST", json: [
            "username": username, "password": password, "device": Self.deviceName, "platform": "ios"],
            server: s, auth: false)
        return try save(try await send(r, as: PRTokenResponse.self), server: s)
    }

    @discardableResult
    func pair(server: String, code: String) async throws -> PRUser {
        let s = Self.normalize(server: server)
        let r = try request("/api/auth/pair", method: "POST", json: [
            "code": code, "device": Self.deviceName, "platform": "ios"], server: s, auth: false)
        return try save(try await send(r, as: PRTokenResponse.self), server: s)
    }

    private func save(_ t: PRTokenResponse, server: String) throws -> PRUser {
        PRStore.serverURL = server
        PRStore.token = t.token
        PRStore.tokenId = t.tokenId
        PRStore.user = t.user
        return t.user
    }

    func signOut() async {
        if let r = try? request("/api/auth/token", method: "DELETE") { _ = try? await session.data(for: r) }
        PRStore.signOutLocally()
    }

    // MARK: reads

    func me() async throws -> PRUser {
        let u = try await send(try request("/api/me"), as: PRUser.self)
        PRStore.user = u
        return u
    }

    func printers(includeHidden: Bool = false) async throws -> [PRPrinter] {
        let list = try await send(try request("/api/printers" + (includeHidden ? "?include_hidden=true" : "")),
                                  as: [PRPrinter].self).filter { $0.present ?? true }
        if !includeHidden { PRStore.cachedPrinters = list }
        return list
    }

    func jobs(everyone: Bool = false, limit: Int = 60) async throws -> [PRJob] {
        try await send(try request("/api/jobs?limit=\(limit)&scope=\(everyone ? "all" : "mine")"), as: [PRJob].self)
    }

    func job(_ id: String) async throws -> PRJob {
        try await send(try request("/api/jobs/\(id)"), as: PRJob.self)
    }

    // MARK: actions

    func cancel(_ job: PRJob) async throws {
        try await sendIgnoringBody(try request("/api/jobs/\(job.id)/cancel", method: "POST"))
    }

    func reprint(_ job: PRJob) async throws -> PRJob {
        try await send(try request("/api/jobs/\(job.id)/reprint", method: "POST"), as: PRJob.self)
    }

    func makeDefault(_ printer: PRPrinter) async throws {
        try await sendIgnoringBody(try request("/api/me/default-printer", method: "POST", json: ["printer_id": printer.id]))
    }

    /// Upload a file and queue it. `printerId == nil` → the account's default printer.
    func submit(file: URL, filename: String? = nil, printerId: String?, options: PRPrintOptions,
                progress: ((Double) -> Void)? = nil) async throws -> PRJob {
        let (file, converted) = Self.printable(file)
        defer { if converted { try? FileManager.default.removeItem(at: file) } }
        var r = try request("/api/jobs", method: "POST")
        let boundary = "PrintRelay-\(UUID().uuidString)"
        r.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        var name = filename ?? file.lastPathComponent
        if converted { name = ((name as NSString).deletingPathExtension as String) + ".jpg" }
        let body = try Self.multipartFile(boundary: boundary, fields: [
            "printer_id": printerId ?? "", "options": options.json, "title": name,
        ].filter { !$0.value.isEmpty }, fileURL: file, filename: name, mime: Self.mimeType(for: file))
        defer { try? FileManager.default.removeItem(at: body) }

        let delegate = UploadProgress(progress)
        let (data, resp) = try await session.upload(for: r, fromFile: body, delegate: delegate)
        try check(data, resp)
        let job = try decoder.decode(PRJob.self, from: data)
        if let pid = printerId { PRStore.lastPrinterId = pid }
        return job
    }

    /// HEIC/WebP and other photo formats → JPEG (printers and the server handle JPEG/PNG/PDF).
    static func printable(_ url: URL) -> (URL, Bool) {
        guard let t = UTType(filenameExtension: url.pathExtension), t.conforms(to: .image),
              ![UTType.jpeg, .png, .gif, .tiff].contains(where: { t.conforms(to: $0) }) else { return (url, false) }
        #if canImport(UIKit)
        if let img = UIImage(contentsOfFile: url.path), let jpg = img.jpegData(compressionQuality: 0.9) {
            let out = FileManager.default.temporaryDirectory
                .appendingPathComponent(url.deletingPathExtension().lastPathComponent + "-\(UUID().uuidString.prefix(6)).jpg")
            if (try? jpg.write(to: out)) != nil { return (out, true) }
        }
        #endif
        return (url, false)
    }

    static func mimeType(for url: URL) -> String {
        UTType(filenameExtension: url.pathExtension)?.preferredMIMEType ?? "application/octet-stream"
    }

    /// Streams the file into a temporary multipart body so big PDFs never sit in memory (matters in the Share extension).
    private static func multipartFile(boundary: String, fields: [String: String], fileURL: URL,
                                      filename: String, mime: String) throws -> URL {
        let out = FileManager.default.temporaryDirectory.appendingPathComponent("upload-\(UUID().uuidString)")
        FileManager.default.createFile(atPath: out.path, contents: nil)
        let h = try FileHandle(forWritingTo: out)
        defer { try? h.close() }
        func w(_ s: String) { h.write(Data(s.utf8)) }
        for (k, v) in fields {
            w("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(k)\"\r\n\r\n\(v)\r\n")
        }
        let safeName = filename.replacingOccurrences(of: "\"", with: "'")
        w("--\(boundary)\r\nContent-Disposition: form-data; name=\"file\"; filename=\"\(safeName)\"\r\nContent-Type: \(mime)\r\n\r\n")
        let input = try FileHandle(forReadingFrom: fileURL)
        defer { try? input.close() }
        while let chunk = try input.read(upToCount: 1 << 20), !chunk.isEmpty { h.write(chunk) }
        w("\r\n--\(boundary)--\r\n")
        return out
    }
}

private final class UploadProgress: NSObject, URLSessionTaskDelegate {
    let onProgress: ((Double) -> Void)?
    init(_ cb: ((Double) -> Void)?) { onProgress = cb }
    func urlSession(_ session: URLSession, task: URLSessionTask, didSendBodyData bytesSent: Int64,
                    totalBytesSent: Int64, totalBytesExpectedToSend: Int64) {
        guard totalBytesExpectedToSend > 0 else { return }
        let p = Double(totalBytesSent) / Double(totalBytesExpectedToSend)
        DispatchQueue.main.async { self.onProgress?(p) }
    }
}

extension PRJob {
    /// One-line summary used by Shortcuts and the Share sheet.
    var sentSummary: String {
        "Sent \(title ?? "document") to \(printerLabel ?? "printer")" + (locationLabel.map { " @ \($0)" } ?? "")
    }
}
