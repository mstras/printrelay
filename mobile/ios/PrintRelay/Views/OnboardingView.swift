import SwiftUI

struct OnboardingView: View {
    @Environment(AppModel.self) private var model
    @State private var server = PRStore.serverURL ?? ""
    @State private var username = ""
    @State private var password = ""
    @State private var code = ""
    @State private var usePairCode = false
    @State private var busy = false
    @State private var error: String?
    @State private var scanning = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 22) {
                    VStack(spacing: 10) {
                        Image("Logo").resizable().frame(width: 84, height: 84)
                            .clipShape(RoundedRectangle(cornerRadius: 19, style: .continuous))
                            .shadow(color: .blue.opacity(0.25), radius: 12, y: 6)
                        Text("PrintRelay").font(.largeTitle.bold())
                        Text("Print to your printers at home, the office and anywhere else — from your iPhone.")
                            .multilineTextAlignment(.center).foregroundStyle(.secondary)
                    }
                    .padding(.top, 24)

                    Button { scanning = true } label: {
                        Label("Scan QR code", systemImage: "qrcode.viewfinder").frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.borderedProminent).controlSize(.large)
                    Text("In PrintRelay on the web, open Settings → Phones & tablets → Connect a phone.")
                        .font(.footnote).foregroundStyle(.secondary).multilineTextAlignment(.center)

                    HStack { line; Text("or").font(.footnote).foregroundStyle(.secondary); line }

                    VStack(spacing: 12) {
                        field("Server", text: $server, prompt: "print.example.com", keyboard: .URL)
                        Picker("", selection: $usePairCode) {
                            Text("Password").tag(false)
                            Text("Pairing code").tag(true)
                        }.pickerStyle(.segmented)
                        if usePairCode {
                            field("Code", text: $code, prompt: "ABCD-2345", keyboard: .asciiCapable)
                        } else {
                            field("Username", text: $username, prompt: "username", keyboard: .emailAddress)
                            SecureField("Password", text: $password)
                                .textContentType(.password)
                                .padding(12).background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 10))
                        }
                    }

                    if let error {
                        Label(error, systemImage: "exclamationmark.triangle.fill")
                            .font(.footnote).foregroundStyle(.red)
                    }

                    Button(action: signIn) {
                        Text(busy ? "Signing in…" : "Sign in").frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.bordered).controlSize(.large)
                    .disabled(busy || server.isEmpty || (usePairCode ? code.isEmpty : username.isEmpty || password.isEmpty))
                }
                .padding(24)
            }
            .sheet(isPresented: $scanning) {
                QRScannerSheet { value in
                    scanning = false
                    if let link = PRPairLink(string: value) {
                        // let the scanner sheet finish closing before the confirm sheet opens
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { model.pendingPair = link }
                    } else {
                        error = "That QR code isn't a PrintRelay code."
                    }
                }
            }
        }
    }

    private var line: some View { Rectangle().fill(.quaternary).frame(height: 1) }

    private func field(_ title: String, text: Binding<String>, prompt: String, keyboard: UIKeyboardType) -> some View {
        TextField(title, text: text, prompt: Text(prompt))
            .keyboardType(keyboard)
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .padding(12).background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 10))
    }

    private func signIn() {
        busy = true
        error = nil
        Task {
            do {
                let u = usePairCode
                    ? try await PRClient.shared.pair(server: server, code: code)
                    : try await PRClient.shared.signIn(server: server, username: username, password: password)
                model.didSignIn(u)
            } catch {
                self.error = error.localizedDescription
            }
            busy = false
        }
    }
}
