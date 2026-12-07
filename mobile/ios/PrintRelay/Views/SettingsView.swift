import SwiftUI

struct SettingsView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.openURL) private var openURL
    @State private var confirmSignOut = false

    var body: some View {
        NavigationStack {
            Form {
                Section("Account") {
                    LabeledContent("Signed in as", value: model.user?.displayName ?? "—")
                    LabeledContent("Role", value: (model.user?.isAdmin ?? false) ? "Admin" : "Member")
                    LabeledContent("Server") { Text(model.server).font(.footnote.monospaced()).textSelection(.enabled) }
                    if let url = URL(string: model.server) {
                        Button { openURL(url) } label: { Label("Open PrintRelay on the web", systemImage: "safari") }
                    }
                }

                Section {
                    Label {
                        VStack(alignment: .leading, spacing: 3) {
                            Text("Share sheet").font(.body.weight(.semibold))
                            Text("In any app, tap Share → PrintRelay. If you don't see it, scroll the app row, tap More, and turn PrintRelay on.")
                                .font(.footnote).foregroundStyle(.secondary)
                        }
                    } icon: { Image(systemName: "square.and.arrow.up") }
                    Label {
                        VStack(alignment: .leading, spacing: 3) {
                            Text("Shortcuts").font(.body.weight(.semibold))
                            Text("Use the “Print with PrintRelay” action in your own shortcuts. To print from the share sheet with a preset printer: new shortcut → turn on Show in Share Sheet → add “Print with PrintRelay” with Shortcut Input as the file.")
                                .font(.footnote).foregroundStyle(.secondary)
                        }
                    } icon: { Image(systemName: "square.2.layers.3d") }
                    if let url = URL(string: "shortcuts://") {
                        Button { openURL(url) } label: { Label("Open Shortcuts", systemImage: "arrow.up.forward.app") }
                    }
                } header: { Text("Print from other apps") }

                Section {
                    Button(role: .destructive) { confirmSignOut = true } label: { Label("Sign out", systemImage: "rectangle.portrait.and.arrow.right") }
                } footer: {
                    Text("Signing out removes this iPhone's access token from PrintRelay.\nPrintRelay \(Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "")")
                }
            }
            .navigationTitle("Settings")
            .confirmationDialog("Sign out of PrintRelay?", isPresented: $confirmSignOut, titleVisibility: .visible) {
                Button("Sign out", role: .destructive) { Task { await model.signOut() } }
            }
        }
    }
}
