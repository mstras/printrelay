import AppIntents
import Foundation
import UniformTypeIdentifiers

// MARK: - Printer entity (lets Shortcuts offer a printer picker)

struct PrinterEntity: AppEntity {
    static var typeDisplayRepresentation: TypeDisplayRepresentation = "Printer"
    static var defaultQuery = PrinterQuery()

    var id: String
    var name: String
    var location: String
    var online: Bool

    var displayRepresentation: DisplayRepresentation {
        DisplayRepresentation(title: "\(name)", subtitle: "\(location)\(online ? "" : " · offline")",
                              image: .init(systemName: "printer"))
    }

    init(_ p: PRPrinter) {
        id = p.id
        name = p.displayName
        location = p.connector.name
        online = p.online
    }
}

struct PrinterQuery: EntityStringQuery {
    private func load() async -> [PRPrinter] {
        if let fresh = try? await PRClient.shared.printers() { return fresh }
        return PRStore.cachedPrinters
    }

    func entities(for identifiers: [String]) async throws -> [PrinterEntity] {
        let all = PRStore.cachedPrinters.isEmpty ? await load() : PRStore.cachedPrinters
        return all.filter { identifiers.contains($0.id) }.map(PrinterEntity.init)
    }

    func suggestedEntities() async throws -> [PrinterEntity] {
        await load().map(PrinterEntity.init)
    }

    func entities(matching string: String) async throws -> [PrinterEntity] {
        await load().filter {
            ($0.displayName + " " + $0.connector.name).localizedCaseInsensitiveContains(string)
        }.map(PrinterEntity.init)
    }

    func defaultResult() async -> PrinterEntity? {
        let all = await load()
        return (all.first { $0.isDefault } ?? all.first { $0.online }).map(PrinterEntity.init)
    }
}

// MARK: - Option enums

enum TwoSidedOption: String, AppEnum {
    case printerDefault, off, longEdge, shortEdge
    static var typeDisplayRepresentation: TypeDisplayRepresentation = "Two-sided"
    static var caseDisplayRepresentations: [TwoSidedOption: DisplayRepresentation] = [
        .printerDefault: "Printer default", .off: "Off", .longEdge: "Long edge", .shortEdge: "Short edge",
    ]
    var sides: PRSides {
        switch self {
        case .printerDefault: return .printerDefault
        case .off: return .oneSided
        case .longEdge: return .longEdge
        case .shortEdge: return .shortEdge
        }
    }
}

enum ColorOption: String, AppEnum {
    case printerDefault, color, blackAndWhite
    static var typeDisplayRepresentation: TypeDisplayRepresentation = "Color"
    static var caseDisplayRepresentations: [ColorOption: DisplayRepresentation] = [
        .printerDefault: "Printer default", .color: "Color", .blackAndWhite: "Black & white",
    ]
    var color: PRColor {
        switch self {
        case .printerDefault: return .printerDefault
        case .color: return .color
        case .blackAndWhite: return .monochrome
        }
    }
}

// MARK: - Print with PrintRelay

struct PrintWithPrintRelayIntent: AppIntent {
    static var title: LocalizedStringResource = "Print with PrintRelay"
    static var description = IntentDescription(
        "Prints files, PDFs or photos on any of your PrintRelay printers — at home, the office or any other location.",
        categoryName: "Printing")
    static var openAppWhenRun = false

    @Parameter(title: "Files", description: "PDFs, photos, text or Office documents",
               supportedTypeIdentifiers: ["com.adobe.pdf", "public.image", "public.plain-text", "public.data"],
               inputConnectionBehavior: .connectToPreviousIntentResult)
    var files: [IntentFile]

    @Parameter(title: "Printer", description: "Leave empty to use your default printer")
    var printer: PrinterEntity?

    @Parameter(title: "Copies", default: 1, inclusiveRange: (1, 99))
    var copies: Int

    @Parameter(title: "Two-sided", default: .printerDefault)
    var twoSided: TwoSidedOption

    @Parameter(title: "Color", default: .printerDefault)
    var color: ColorOption

    @Parameter(title: "Pages", description: "For example 1-3,5. Leave empty to print every page.")
    var pages: String?

    static var parameterSummary: some ParameterSummary {
        Summary("Print \(\.$files) on \(\.$printer)") {
            \.$copies
            \.$twoSided
            \.$color
            \.$pages
        }
    }

    func perform() async throws -> some IntentResult & ReturnsValue<[String]> & ProvidesDialog {
        guard PRStore.isSignedIn else { throw PRError.notSignedIn }
        guard !files.isEmpty else { throw PRError(message: "There's nothing to print.") }

        var options = PRPrintOptions()
        options.copies = copies
        options.sides = twoSided.sides
        options.color = color.color
        options.pageRanges = pages ?? ""

        var jobs: [PRJob] = []
        for file in files {
            let url = try Self.materialize(file)
            defer { try? FileManager.default.removeItem(at: url) }
            jobs.append(try await PRClient.shared.submit(file: url, filename: file.filename,
                                                         printerId: printer?.id, options: options))
        }
        let target = jobs.first.map { "\($0.printerLabel ?? "your printer")" + ($0.locationLabel.map { " @ \($0)" } ?? "") } ?? "your printer"
        let what = jobs.count == 1 ? (jobs[0].title ?? "your document") : "\(jobs.count) documents"
        return .result(value: jobs.map(\.id), dialog: "Sent \(what) to \(target).")
    }

    /// Shortcuts hands us data (and sometimes a URL); write it to a temp file with a sensible name.
    static func materialize(_ file: IntentFile) throws -> URL {
        var name = file.filename.isEmpty ? "Document" : file.filename
        if (name as NSString).pathExtension.isEmpty, let ext = file.type?.preferredFilenameExtension {
            name += ".\(ext)"
        }
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let url = dir.appendingPathComponent(name)
        try file.data.write(to: url)
        return url
    }
}

// MARK: - Job status (for follow-up steps in a shortcut)

struct GetPrintJobStatusIntent: AppIntent {
    static var title: LocalizedStringResource = "Get PrintRelay Job Status"
    static var description = IntentDescription("Returns the status of a print job (queued, printing, done, failed or canceled).",
                                               categoryName: "Printing")
    static var openAppWhenRun = false

    @Parameter(title: "Job ID", description: "The value returned by “Print with PrintRelay”")
    var jobId: String

    static var parameterSummary: some ParameterSummary { Summary("Get status of print job \(\.$jobId)") }

    func perform() async throws -> some IntentResult & ReturnsValue<String> & ProvidesDialog {
        let job = try await PRClient.shared.job(jobId)
        let msg = job.message.map { " — \($0)" } ?? ""
        return .result(value: job.state, dialog: "\(job.title ?? "Job"): \(job.stateText)\(msg)")
    }
}

// MARK: - Shortcuts app / Siri / Spotlight

struct PrintRelayShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: PrintWithPrintRelayIntent(),
                    phrases: ["Print with \(.applicationName)", "Print a file with \(.applicationName)"],
                    shortTitle: "Print with PrintRelay",
                    systemImageName: "printer.fill")
    }
    static var shortcutTileColor: ShortcutTileColor = .blue
}
