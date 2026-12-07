import UIKit
import SwiftUI
import UniformTypeIdentifiers
import Observation

/// Share sheet → PrintRelay: pick a printer and print without opening the app.
final class ShareViewController: UIViewController {
    override func viewDidLoad() {
        super.viewDidLoad()
        let model = ShareModel(context: extensionContext)
        let host = UIHostingController(rootView: ShareView(model: model))
        addChild(host)
        host.view.frame = view.bounds
        host.view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        view.addSubview(host.view)
        host.didMove(toParent: self)
        Task { await model.load() }
    }
}

@Observable
@MainActor
final class ShareModel {
    enum Phase: Equatable { case loading, ready, sending(Double), done(String), failed(String) }

    weak var context: NSExtensionContext?
    var phase: Phase = .loading
    var files: [URL] = []
    var printers: [PRPrinter] = PRStore.cachedPrinters
    var selection: String? = PRStore.lastPrinterId
    var options = PRPrintOptions()
    let signedIn = PRStore.isSignedIn

    init(context: NSExtensionContext?) { self.context = context }

    var selectedPrinter: PRPrinter? {
        printers.first { $0.id == selection } ?? printers.first { $0.isDefault } ?? printers.first
    }

    func load() async {
        files = await Self.extractFiles(from: context)
        if selection == nil || !printers.contains(where: { $0.id == selection }) { selection = selectedPrinter?.id }
        phase = files.isEmpty ? .failed("There's nothing here PrintRelay can print.") : .ready
        guard signedIn else { return }
        if let fresh = try? await PRClient.shared.printers() {
            printers = fresh
            if !fresh.contains(where: { $0.id == selection }) { selection = selectedPrinter?.id }
        }
    }

    func print() async {
        guard let printer = selectedPrinter else { return }
        phase = .sending(0)
        do {
            var last: PRJob?
            for (i, f) in files.enumerated() {
                last = try await PRClient.shared.submit(file: f, printerId: printer.id, options: options) { p in
                    self.phase = .sending((Double(i) + p) / Double(self.files.count))
                }
            }
            let what = files.count == 1 ? (last?.title ?? "document") : "\(files.count) documents"
            phase = .done("Sent \(what) to \(printer.displayName) @ \(printer.connector.name)")
            UINotificationFeedbackGenerator().notificationOccurred(.success)
            try? await Task.sleep(for: .seconds(1.3))
            finish()
        } catch {
            phase = .failed(error.localizedDescription)
        }
    }

    func finish() {
        for f in files { try? FileManager.default.removeItem(at: f) }
        context?.completeRequest(returningItems: nil)
    }

    func cancel() {
        for f in files { try? FileManager.default.removeItem(at: f) }
        context?.cancelRequest(withError: NSError(domain: "PrintRelay", code: NSUserCancelledError))
    }

    // MARK: attachments → local files

    static func extractFiles(from context: NSExtensionContext?) async -> [URL] {
        let providers = (context?.inputItems as? [NSExtensionItem] ?? []).flatMap { $0.attachments ?? [] }
        var out: [URL] = []
        for p in providers {
            if let u = await copy(from: p) { out.append(u) }
        }
        return out
    }

    private static func tempDir() -> URL {
        let d = FileManager.default.temporaryDirectory.appendingPathComponent("share-\(UUID().uuidString)", isDirectory: true)
        try? FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
        return d
    }

    private static func copy(from p: NSItemProvider) async -> URL? {
        // Prefer a real file representation (keeps the original name and format)
        for type in [UTType.pdf, .image, .plainText, .data] where p.hasItemConformingToTypeIdentifier(type.identifier) {
            if let u = await fileRepresentation(p, type: type) { return u }
        }
        // Plain text shared as a string → .txt
        if p.hasItemConformingToTypeIdentifier(UTType.plainText.identifier),
           let text = try? await p.loadItem(forTypeIdentifier: UTType.plainText.identifier) as? String {
            let u = tempDir().appendingPathComponent("Text.txt")
            try? text.data(using: .utf8)?.write(to: u)
            return u
        }
        return nil
    }

    private static func fileRepresentation(_ p: NSItemProvider, type: UTType) async -> URL? {
        await withCheckedContinuation { cont in
            _ = p.loadFileRepresentation(forTypeIdentifier: type.identifier) { url, _ in
                guard let url else { return cont.resume(returning: nil) }
                // The provided URL only lives inside this callback — copy it out.
                let name = p.suggestedName.map { n in
                    (n as NSString).pathExtension.isEmpty ? n + "." + url.pathExtension : n
                } ?? url.lastPathComponent
                let dest = tempDir().appendingPathComponent(name)
                do { try FileManager.default.copyItem(at: url, to: dest); cont.resume(returning: dest) }
                catch { cont.resume(returning: nil) }
            }
        }
    }
}

struct ShareView: View {
    @Bindable var model: ShareModel
    @State private var pickingPrinter = false

    var body: some View {
        NavigationStack {
            Group {
                if !model.signedIn {
                    ContentUnavailableView {
                        Label("Sign in to PrintRelay", systemImage: "person.crop.circle.badge.questionmark")
                    } description: {
                        Text("Open the PrintRelay app once and sign in, then share to it from any app.")
                    }
                } else {
                    switch model.phase {
                    case .loading:
                        ProgressView("Preparing…")
                    case .done(let msg):
                        VStack(spacing: 14) {
                            Image(systemName: "checkmark.circle.fill").font(.system(size: 56)).foregroundStyle(.green)
                            Text(msg).font(.headline).multilineTextAlignment(.center)
                        }.padding()
                    default:
                        form
                    }
                }
            }
            .navigationTitle("PrintRelay")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { model.cancel() } }
                if model.signedIn, case .ready = model.phase {
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Print") { Task { await model.print() } }.bold().disabled(model.selectedPrinter == nil)
                    }
                }
                if model.signedIn, case .failed = model.phase, !model.files.isEmpty {
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Retry") { Task { await model.print() } }.bold()
                    }
                }
            }
        }
    }

    private var form: some View {
        Form {
            Section {
                ForEach(model.files, id: \.self) { f in
                    Label(f.lastPathComponent, systemImage: "doc.fill").lineLimit(1)
                }
            }
            Section("Printer") {
                Button { pickingPrinter = true } label: {
                    if let p = model.selectedPrinter {
                        HStack {
                            PrinterRow(printer: p)
                            Image(systemName: "chevron.right").font(.footnote).foregroundStyle(.tertiary)
                        }
                    } else { Text("No printers available") }
                }
                .buttonStyle(.plain)
                if let p = model.selectedPrinter {
                    Label(p.connector.name, systemImage: "mappin.and.ellipse").font(.footnote).foregroundStyle(.secondary)
                }
            }
            Section("Options") {
                Stepper("Copies: \(model.options.copies)", value: $model.options.copies, in: 1...99)
                Picker("Two-sided", selection: $model.options.sides) { ForEach(PRSides.allCases) { Text($0.label).tag($0) } }
                Picker("Color", selection: $model.options.color) { ForEach(PRColor.allCases) { Text($0.label).tag($0) } }
            }
            if case .sending(let p) = model.phase {
                Section { ProgressView(value: p) { Text("Sending…") } }
            }
            if case .failed(let msg) = model.phase {
                Section { Label(msg, systemImage: "exclamationmark.triangle.fill").foregroundStyle(.red) }
            }
        }
        .disabled({ if case .sending = model.phase { return true }; return false }())
        .sheet(isPresented: $pickingPrinter) {
            NavigationStack {
                List { PrinterPickerList(printers: model.printers, selection: $model.selection) }
                    .navigationTitle("Choose printer").navigationBarTitleDisplayMode(.inline)
                    .onChange(of: model.selection) { _, _ in pickingPrinter = false }
            }
            .presentationDetents([.medium, .large])
        }
    }
}
