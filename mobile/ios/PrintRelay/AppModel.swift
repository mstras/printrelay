import SwiftUI
import Observation

@Observable
@MainActor
final class AppModel {
    enum Tab: Hashable { case printers, print, jobs, settings }

    var signedIn = PRStore.isSignedIn
    var user: PRUser? = PRStore.user
    var printers: [PRPrinter] = PRStore.cachedPrinters
    var jobs: [PRJob] = []
    var jobsEveryone = false
    var tab: Tab = .printers
    var selectedPrinterId: String? = PRStore.lastPrinterId
    var loadingPrinters = false
    var error: String?
    var pendingPair: PRPairLink?

    var server: String { PRStore.serverURL ?? "" }
    var selectedPrinter: PRPrinter? {
        printers.first { $0.id == selectedPrinterId } ?? printers.first { $0.isDefault } ?? printers.first { $0.online }
    }
    var activeJobCount: Int { jobs.filter(\.isActive).count }

    func handle(url: URL) {
        if let link = PRPairLink(url) { pendingPair = link }
    }

    func didSignIn(_ u: PRUser) {
        user = u
        signedIn = true
        tab = .printers
        Task { await refreshPrinters() }
    }

    func signOut() async {
        await PRClient.shared.signOut()
        signedIn = false
        user = nil
        printers = []
        jobs = []
    }

    func refreshPrinters() async {
        guard signedIn else { return }
        loadingPrinters = true
        defer { loadingPrinters = false }
        do {
            printers = try await PRClient.shared.printers()
            if user == nil { user = try? await PRClient.shared.me() }
            error = nil
        } catch let e as PRError where e.status == 401 {
            PRStore.signOutLocally()
            signedIn = false
            error = "You were signed out. Sign in again."
        } catch {
            self.error = error.localizedDescription
        }
    }

    func refreshJobs() async {
        guard signedIn else { return }
        if let j = try? await PRClient.shared.jobs(everyone: jobsEveryone && (user?.isAdmin ?? false)) { jobs = j }
    }

    func makeDefault(_ p: PRPrinter) async {
        do {
            try await PRClient.shared.makeDefault(p)
            await refreshPrinters()
        } catch { self.error = error.localizedDescription }
    }
}
