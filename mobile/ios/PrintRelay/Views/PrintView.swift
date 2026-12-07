import SwiftUI
import PhotosUI
import UniformTypeIdentifiers

struct PrintView: View {
    @Environment(AppModel.self) private var model
    @State private var file: URL?
    @State private var showImporter = false
    @State private var photo: PhotosPickerItem?
    @State private var options = PRPrintOptions()
    @State private var sending = false
    @State private var progress: Double = 0
    @State private var error: String?
    @State private var pickingPrinter = false

    var body: some View {
        @Bindable var model = model
        NavigationStack {
            Form {
                Section("Document") {
                    if let file {
                        HStack {
                            Image(systemName: "doc.fill").foregroundStyle(Color.accentColor)
                            Text(file.lastPathComponent).lineLimit(1)
                            Spacer()
                            Button(role: .destructive) { self.file = nil } label: { Image(systemName: "xmark.circle.fill") }
                                .buttonStyle(.plain).foregroundStyle(.secondary)
                        }
                    }
                    Button { showImporter = true } label: { Label("Choose a file", systemImage: "folder") }
                    PhotosPicker(selection: $photo, matching: .images) { Label("Choose a photo", systemImage: "photo") }
                }

                Section("Printer") {
                    Button { pickingPrinter = true } label: {
                        if let p = model.selectedPrinter {
                            HStack {
                                PrinterRow(printer: p)
                                Image(systemName: "chevron.right").font(.footnote).foregroundStyle(.tertiary)
                            }
                        } else {
                            Text("Choose a printer")
                        }
                    }
                    .buttonStyle(.plain)
                    if let p = model.selectedPrinter {
                        Label(p.connector.name, systemImage: "mappin.and.ellipse").font(.footnote).foregroundStyle(.secondary)
                    }
                }

                Section("Options") {
                    Stepper("Copies: \(options.copies)", value: $options.copies, in: 1...99)
                    TextField("Pages (all)", text: $options.pageRanges, prompt: Text("All pages — e.g. 1-3,5"))
                        .keyboardType(.numbersAndPunctuation)
                    Picker("Two-sided", selection: $options.sides) {
                        ForEach(PRSides.allCases) { Text($0.label).tag($0) }
                    }
                    Picker("Color", selection: $options.color) {
                        ForEach(PRColor.allCases) { Text($0.label).tag($0) }
                    }
                    Toggle("Fit to page", isOn: $options.fitToPage)
                }

                if let error {
                    Section { Label(error, systemImage: "exclamationmark.triangle.fill").foregroundStyle(.red) }
                }

                Section {
                    Button(action: send) {
                        HStack {
                            Spacer()
                            if sending {
                                ProgressView(value: progress).frame(width: 120)
                                Text("Sending…")
                            } else {
                                Label("Print", systemImage: "printer.fill").font(.headline)
                            }
                            Spacer()
                        }
                    }
                    .disabled(file == nil || model.selectedPrinter == nil || sending)
                }
            }
            .navigationTitle("Print")
            .fileImporter(isPresented: $showImporter, allowedContentTypes: [.pdf, .image, .plainText, .item]) { result in
                if case .success(let url) = result { file = copyIn(url) }
            }
            .onChange(of: photo) { _, item in
                guard let item else { return }
                Task {
                    if let data = try? await item.loadTransferable(type: Data.self) {
                        let url = FileManager.default.temporaryDirectory.appendingPathComponent("Photo-\(Int(Date().timeIntervalSince1970)).jpg")
                        let jpeg = UIImage(data: data)?.jpegData(compressionQuality: 0.92) ?? data
                        try? jpeg.write(to: url)
                        file = url
                    }
                    photo = nil
                }
            }
            .sheet(isPresented: $pickingPrinter) {
                NavigationStack {
                    List { PrinterPickerList(printers: model.printers, selection: $model.selectedPrinterId) }
                        .navigationTitle("Choose printer").navigationBarTitleDisplayMode(.inline)
                        .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { pickingPrinter = false } } }
                        .onChange(of: model.selectedPrinterId) { _, _ in pickingPrinter = false }
                }
                .presentationDetents([.medium, .large])
            }
        }
    }

    /// Files from the picker are security-scoped; copy them somewhere we can read later.
    private func copyIn(_ url: URL) -> URL? {
        let ok = url.startAccessingSecurityScopedResource()
        defer { if ok { url.stopAccessingSecurityScopedResource() } }
        let dest = FileManager.default.temporaryDirectory.appendingPathComponent(url.lastPathComponent)
        try? FileManager.default.removeItem(at: dest)
        do { try FileManager.default.copyItem(at: url, to: dest); return dest } catch {
            self.error = "Couldn't open that file."
            return nil
        }
    }

    private func send() {
        guard let file, let printer = model.selectedPrinter else { return }
        sending = true
        progress = 0
        error = nil
        Task {
            do {
                _ = try await PRClient.shared.submit(file: file, printerId: printer.id, options: options) { progress = $0 }
                self.file = nil
                options = PRPrintOptions()
                UINotificationFeedbackGenerator().notificationOccurred(.success)
                await model.refreshJobs()
                model.tab = .jobs
            } catch {
                self.error = error.localizedDescription
            }
            sending = false
        }
    }
}
