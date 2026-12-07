import SwiftUI

@main
struct PrintRelayApp: App {
    @State private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(model)
                .onOpenURL { model.handle(url: $0) }
                .tint(Color.accentColor)
        }
    }
}

struct RootView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        Group {
            if model.signedIn {
                TabView(selection: $model.tab) {
                    PrintersView().tabItem { Label("Printers", systemImage: "printer") }.tag(AppModel.Tab.printers)
                    PrintView().tabItem { Label("Print", systemImage: "paperplane") }.tag(AppModel.Tab.print)
                    JobsView().tabItem { Label("Jobs", systemImage: "list.bullet.rectangle") }
                        .badge(model.activeJobCount)
                        .tag(AppModel.Tab.jobs)
                    SettingsView().tabItem { Label("Settings", systemImage: "gearshape") }.tag(AppModel.Tab.settings)
                }
                .task { await model.refreshPrinters() }
            } else {
                OnboardingView()
            }
        }
        .sheet(item: Binding(get: { model.pendingPair.map(PairBox.init) }, set: { model.pendingPair = $0?.link })) { box in
            PairConfirmView(link: box.link)
        }
    }
}

private struct PairBox: Identifiable {
    let link: PRPairLink
    var id: String { link.server + link.code }
}

/// Opened from the QR code in the web app (printrelay://pair?...).
struct PairConfirmView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    let link: PRPairLink
    @State private var busy = false
    @State private var error: String?

    var body: some View {
        VStack(spacing: 18) {
            Image("Logo").resizable().frame(width: 72, height: 72).clipShape(RoundedRectangle(cornerRadius: 16))
            Text("Connect to PrintRelay").font(.title2.bold())
            Text(link.server).font(.callout.monospaced()).foregroundStyle(.secondary)
            if model.signedIn {
                Text("You're already signed in as \(model.user?.displayName ?? "someone"). Connecting will switch accounts.")
                    .font(.footnote).foregroundStyle(.secondary).multilineTextAlignment(.center)
            }
            if let error { Text(error).foregroundStyle(.red).font(.footnote).multilineTextAlignment(.center) }
            Button {
                busy = true
                Task {
                    do {
                        if model.signedIn { await model.signOut() }
                        let u = try await PRClient.shared.pair(server: link.server, code: link.code)
                        model.didSignIn(u)
                        dismiss()
                    } catch { self.error = error.localizedDescription }
                    busy = false
                }
            } label: {
                Text(busy ? "Connecting…" : "Connect").frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent).controlSize(.large).disabled(busy)
            Button("Cancel", role: .cancel) { dismiss() }
        }
        .padding(28)
        .presentationDetents([.medium])
    }
}
