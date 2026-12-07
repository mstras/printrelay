import Foundation
import Security

/// Settings shared by the app, the Share extension and the Shortcuts actions through the App Group.
/// The API token lives in the Keychain (shared through the same App Group).
enum PRStore {
    static let appGroup = "group.com.strasserco.printrelay"
    static let defaults = UserDefaults(suiteName: appGroup) ?? .standard

    private enum Key {
        static let server = "server", user = "user", printers = "printersCache", lastPrinter = "lastPrinter"
        static let tokenId = "tokenId"
    }

    static var serverURL: String? {
        get { defaults.string(forKey: Key.server) }
        set { defaults.set(newValue, forKey: Key.server) }
    }

    static var user: PRUser? {
        get { defaults.data(forKey: Key.user).flatMap { try? JSONDecoder().decode(PRUser.self, from: $0) } }
        set { defaults.set(newValue.flatMap { try? JSONEncoder().encode($0) }, forKey: Key.user) }
    }

    static var tokenId: String? {
        get { defaults.string(forKey: Key.tokenId) }
        set { defaults.set(newValue, forKey: Key.tokenId) }
    }

    /// Last printer list, so Shortcuts and the Share sheet can offer printers instantly.
    static var cachedPrinters: [PRPrinter] {
        get { defaults.data(forKey: Key.printers).flatMap { try? JSONDecoder().decode([PRPrinter].self, from: $0) } ?? [] }
        set { defaults.set(try? JSONEncoder().encode(newValue), forKey: Key.printers) }
    }

    static var lastPrinterId: String? {
        get { defaults.string(forKey: Key.lastPrinter) }
        set { defaults.set(newValue, forKey: Key.lastPrinter) }
    }

    static var isSignedIn: Bool { serverURL != nil && token != nil }

    // MARK: Keychain

    private static let service = "com.strasserco.printrelay.token"

    static var token: String? {
        get { keychainRead() }
        set { if let v = newValue { keychainWrite(v) } else { keychainDelete() } }
    }

    private static func query(accessGroup: Bool) -> [String: Any] {
        var q: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                kSecAttrService as String: service,
                                kSecAttrAccount as String: "api"]
        if accessGroup { q[kSecAttrAccessGroup as String] = appGroup }
        return q
    }

    private static func keychainRead() -> String? {
        for shared in [true, false] {
            var q = query(accessGroup: shared)
            q[kSecReturnData as String] = true
            q[kSecMatchLimit as String] = kSecMatchLimitOne
            var out: AnyObject?
            if SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let d = out as? Data {
                return String(decoding: d, as: UTF8.self)
            }
        }
        return nil
    }

    private static func keychainWrite(_ value: String) {
        keychainDelete()
        for shared in [true, false] {   // unsigned simulator builds have no App Group entitlement
            var q = query(accessGroup: shared)
            q[kSecValueData as String] = Data(value.utf8)
            q[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
            if SecItemAdd(q as CFDictionary, nil) == errSecSuccess { return }
        }
    }

    private static func keychainDelete() {
        SecItemDelete(query(accessGroup: true) as CFDictionary)
        SecItemDelete(query(accessGroup: false) as CFDictionary)
    }

    static func signOutLocally() {
        token = nil
        user = nil
        tokenId = nil
        cachedPrinters = []
    }
}
