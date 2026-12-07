import SwiftUI

struct JobsView: View {
    @Environment(AppModel.self) private var model
    @State private var error: String?

    var body: some View {
        @Bindable var model = model
        NavigationStack {
            List {
                if model.user?.isAdmin ?? false {
                    Picker("Show", selection: $model.jobsEveryone) {
                        Text("Mine").tag(false)
                        Text("Everyone").tag(true)
                    }
                    .pickerStyle(.segmented)
                    .listRowBackground(Color.clear)
                    .onChange(of: model.jobsEveryone) { _, _ in Task { await model.refreshJobs() } }
                }
                if let error { Label(error, systemImage: "exclamationmark.triangle.fill").foregroundStyle(.red) }
                ForEach(model.jobs) { job in
                    HStack(alignment: .top, spacing: 10) {
                        StatusDot(state: job.state).padding(.top, 6)
                        VStack(alignment: .leading, spacing: 3) {
                            Text(job.title ?? "Document").font(.body.weight(.semibold)).lineLimit(2)
                            Text(detail(job)).font(.caption).foregroundStyle(.secondary)
                            if let m = job.message, !m.isEmpty { Text(m).font(.caption).foregroundStyle(.secondary) }
                        }
                        Spacer(minLength: 0)
                        StatePill(job: job)
                    }
                    .swipeActions(edge: .trailing) {
                        if job.isActive && !(job.cancelRequested ?? false) {
                            Button(role: .destructive) { act { try await PRClient.shared.cancel(job) } } label: {
                                Label("Cancel", systemImage: "xmark")
                            }
                        } else if !job.isActive && (job.fileAvailable ?? false) {
                            Button { act { _ = try await PRClient.shared.reprint(job) } } label: {
                                Label("Reprint", systemImage: "arrow.clockwise")
                            }.tint(.accentColor)
                        }
                    }
                }
            }
            .overlay {
                if model.jobs.isEmpty {
                    ContentUnavailableView("No print jobs yet", systemImage: "tray",
                                           description: Text("Share a document to PrintRelay, or use the Print tab."))
                }
            }
            .refreshable { await model.refreshJobs() }
            .navigationTitle("Jobs")
            .task {
                // live updates while the tab is visible
                while !Task.isCancelled {
                    await model.refreshJobs()
                    try? await Task.sleep(for: .seconds(3))
                }
            }
        }
    }

    private func detail(_ j: PRJob) -> String {
        var parts: [String] = []
        if model.jobsEveryone, let u = j.username { parts.append(u) }
        parts.append("\(j.printerLabel ?? "?")" + (j.locationLabel.map { " @ \($0)" } ?? ""))
        parts.append(j.created.formatted(.relative(presentation: .named)))
        if let p = j.pages { parts.append(p == 1 ? "1 page" : "\(p) pages") }
        return parts.joined(separator: " · ")
    }

    private func act(_ op: @escaping () async throws -> Void) {
        Task {
            do { try await op(); error = nil } catch { self.error = error.localizedDescription }
            await model.refreshJobs()
        }
    }
}
