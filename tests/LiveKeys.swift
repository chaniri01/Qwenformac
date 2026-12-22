import Foundation

// Only runs when explicitly invoked against a managed local server.
@main struct LiveKeys {
    static func canList(_ key:String) async throws -> Int {
        var request = URLRequest(url:URL(string:"http://127.0.0.1:8000/v1/models")!)
        request.setValue("Bearer "+key, forHTTPHeaderField:"Authorization")
        let (_, response) = try await URLSession.shared.data(for:request)
        return (response as! HTTPURLResponse).statusCode
    }
    static func main() async throws {
        guard Service.status() == .running else { exit(1) }
        let name = "check-" + UUID().uuidString
        guard await KeyManager.create(name),
              let created = Profile.current()?.users.first(where:{$0.name == name}) else { exit(2) }
        let before = try? await canList(created.value)
        let duplicate = await KeyManager.create(name)
        guard await KeyManager.revoke(created) else { print("Remove the check key in oMLX."); exit(3) }
        let after = try await canList(created.value)
        guard before == 200, !duplicate, after == 401 else { exit(4) }
        print("PASS issued, authenticated, duplicate refused, revoked, rejected")
    }
}
