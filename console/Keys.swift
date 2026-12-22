import Foundation
import CryptoKit

private final class NoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

enum KeyManager {
    static func create(_ label:String) async -> Bool {
        guard let profile = Profile.current(),
              let name = Profile.validName(label, existing:profile.users.map(\.name)) else { return false }
        let bytes = SymmetricKey(size:.bits256)
        let key = bytes.withUnsafeBytes { "ip-" + $0.map { String(format:"%02x", $0) }.joined() }
        let ok = await send("POST", ["name":name, "key":key])
        return ok && Profile.current()?.users.contains(where: { $0.name == name && $0.value == key }) == true
    }

    static func revoke(_ entry:UserKey) async -> Bool {
        guard Profile.current()?.users.contains(where: { $0.value == entry.value }) == true else { return false }
        let ok = await send("DELETE", ["key":entry.value])
        return ok && Profile.current()?.users.contains(where: { $0.value == entry.value }) == false
    }

    private static func send(_ method:String, _ body:[String:String]) async -> Bool {
        guard Service.status() == .running, let admin = Profile.current()?.secret(admin:true) else { return false }
        let config = URLSessionConfiguration.ephemeral
        config.connectionProxyDictionary = [:]
        config.httpShouldSetCookies = false
        config.urlCache = nil
        let session = URLSession(configuration:config, delegate:NoRedirect(), delegateQueue:nil)
        defer { session.invalidateAndCancel() }
        var req = URLRequest(url:URL(string:"http://127.0.0.1:8000/admin/api/sub-keys")!,timeoutInterval:10)
        req.httpMethod = method
        req.setValue("Bearer "+admin, forHTTPHeaderField:"Authorization")
        req.setValue("application/json", forHTTPHeaderField:"Content-Type")
        do {
            req.httpBody = try JSONEncoder().encode(body)
            let (_, response) = try await session.data(for:req)
            guard let r = response as? HTTPURLResponse else { return false }
            return (200..<300).contains(r.statusCode)
        } catch { return false }
    }
}
