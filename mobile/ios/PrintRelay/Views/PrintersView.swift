import SwiftUI

struct PrintersView: View {
    @Environment(AppModel.self) private var model
    @State private var search = ""

    private var filtered: [PRPrinter] {
        guard !search.isEmpty else { return model.printers }
        return model.printers.filter {
            ($0.displayName + " " + $0.connector.name + " " + ($0.location ?? "")).localizedCaseInsensitiveContains(search)
        }
    }

    var body: some View {
        NavigationStack {
            List {
                if let e = model.error {
                    Label(e, systemImage: "exclamationmark.triangle.fill").foregroundStyle(.red).font(.footnote)
                }
                ForEach(filtered.byLocation, id: \.location.id) { group in
                    Section {
                        ForEach(group.printers) { p in
                            Button {
                                model.selectedPrinterId = p.id
                                model.tab = .print
                            } label: { PrinterRow(printer: p) }
                            .buttonStyle(.plain)
                            .swipeActions(edge: .trailing) {
                                if !p.isDefault {
                                    Button { Task { await model.makeDefault(p) } } label: {
                                        Label("Default", systemImage: "star")
                                    }.tint(.yellow)
                                }
                            }
                            .contextMenu {
                                Button { model.selectedPrinterId = p.id; model.tab = .print } label: {
                                    Label("Print to this printer", systemImage: "paperplane")
                                }
                                if !p.isDefault {
                                    Button { Task { await model.makeDefault(p) } } label: {
                                        Label("Make my default", systemImage: "star")
                                    }
                                }
                            }
                        }
                    } header: {
                        HStack {
                            Text(group.location.name)
                            if let a = group.location.address, !a.isEmpty { Text("· \(a)").textCase(nil) }
                            Spacer()
                            if !group.printers.contains(where: \.online) { Text("Offline").textCase(nil) }
                        }
                    }
                }
            }
            .overlay {
                if model.printers.isEmpty && !model.loadingPrinters {
                    ContentUnavailableView("No printers yet", systemImage: "printer",
                                           description: Text("Printers appear here once a location's connector is running and shared with you."))
                }
            }
            .searchable(text: $search, prompt: "Search printers")
            .refreshable { await model.refreshPrinters() }
            .navigationTitle("Printers")
        }
    }
}
