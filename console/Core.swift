import Foundation
import CryptoKit

struct UserKey: Identifiable {
    let name:String
    let value:String
    var id:Data { Data(SHA256.hash(data:Data(value.utf8))) }
}

struct Profile {
    let users:[UserKey]
    static func validName(_ text:String, existing:[String]) -> String? {
        let name = text.trimmingCharacters(in:.whitespacesAndNewlines)
        guard (1...48).contains(name.count), !existing.contains(name),
              name.rangeOfCharacter(from:.controlCharacters) == nil else { return nil }
        return name
    }

    private let main: String
    private let client: String?
    init?(_ data: Data) {
        guard let settings = try? JSONSerialization.jsonObject(with:data) as? [String:Any],
              let server = settings["server"] as? [String:Any],
              server["host"] as? String == "127.0.0.1",
              server["port"] as? Int == 8000,
              let auth = settings["auth"] as? [String:Any],
              auth["skip_api_key_verification"] as? Bool == false,
              auth["allow_unauthenticated_inference"] as? Bool == false,
              let key = auth["api_key"] as? String, !key.isEmpty else { return nil }
        main = key
        let users = auth["sub_keys"] as? [[String:Any]] ?? []
        self.users = users.compactMap { row in
            guard let value = row["key"] as? String, value != key, !value.isEmpty else { return nil }
            return UserKey(name:row["name"] as? String ?? "", value:value)
        }
        let matches = users.filter { $0["name"] as? String == "IngenuityPrint-local" }
        client = matches.count == 1 ? matches[0]["key"] as? String : nil
    }
    func secret(admin:Bool) -> String? {
        if admin { return main }
        guard let value = client, !value.isEmpty, value != main else { return nil }
        return value
    }
    static func current() -> Profile? {
        let fm = FileManager.default
        let url = fm.homeDirectoryForCurrentUser.appendingPathComponent(".omlx/settings.json")
        guard let attr = try? fm.attributesOfItem(atPath:url.path),
              attr[.type] as? FileAttributeType == .typeRegular,
              attr[.ownerAccountID] as? UInt32 == getuid(),
              let mode = attr[.posixPermissions] as? Int, mode & 0o077 == 0,
              let bytes = try? Data(contentsOf:url) else { return nil }
        return Profile(bytes)
    }
}

enum Service {
    case busy, running, stopped, starting
    static let label = "local.ingenuityprint.omlx"
    static let cli: String = {
        let suffix = "/Applications/oMLX.app/Contents/MacOS/omlx-cli"
        if FileManager.default.isExecutableFile(atPath:suffix) { return suffix }
        return FileManager.default.homeDirectoryForCurrentUser.path + suffix
    }()
    static func identify(_ output:String, pid:String?) -> Service {
        let lines = output.split(separator:"\n").map(String.init)
        if lines.isEmpty { return pid == nil ? .stopped : .starting }
        guard let pid, lines.filter({$0.hasPrefix("p")}) == ["p"+pid],
              lines.filter({$0.hasPrefix("n")}) == ["n127.0.0.1:8000"] else { return .busy }
        return .running
    }
    private static func run(_ exe:String, _ args:[String]) -> (Int32,String) {
        let task = Process()
        task.executableURL = URL(fileURLWithPath:exe)
        task.arguments = args
        let pipe = Pipe()
        task.standardOutput = pipe
        task.standardError = FileHandle.nullDevice
        do { try task.run() } catch { return (-1,"") }
        let out = pipe.fileHandleForReading.readDataToEndOfFile()
        task.waitUntilExit()
        return (task.terminationStatus,String(decoding:out, as:UTF8.self))
    }
    static func status() -> Service {
        guard Profile.current() != nil else { return .busy }
        let (code,listing) = run("/bin/launchctl",["list",label])
        var pid:String?
        if code == 0 {
            guard listing.contains("\"Program\" = \""+cli+"\";"),
                  let pidLine = listing.components(separatedBy:"\n").first(where:{$0.contains("\"PID\" = ")}) else { return .busy }
            pid = pidLine.filter(\.isNumber)
        }
        let (rc,text) = run("/usr/sbin/lsof",["-nP","-iTCP:8000","-sTCP:LISTEN","-Fpn"])
        guard rc == 0 || rc == 1 else { return .busy }
        return identify(text,pid:pid)
    }
    static func start() -> Bool {
        guard status() == .stopped, FileManager.default.isExecutableFile(atPath:cli) else { return false }
        return run("/bin/launchctl",["submit","-l",label,"--",cli,"serve","--host","127.0.0.1","--port","8000","--base-path",FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".omlx").path]).0 == 0
    }
    static func stop() -> Bool {
        guard status() == .running, LAN.command("stop") != nil else { return false }
        return run("/bin/launchctl",["remove",label]).0 == 0
    }
}

enum LAN {
    // A non-empty result is the running endpoint. A nil result indicates an error.
    static func command(_ action:String) -> String? {
        let script = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Applications/Qwen Console.app/Contents/Resources/lan.py")
        let python = URL(fileURLWithPath:Service.cli).deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("Resources/Python/cpython-3.11/bin/python3")
        let process = Process()
        process.executableURL = python
        process.arguments = ["-I", "-B", script.path, action]
        let pipe = Pipe()
        process.standardOutput = pipe
        do { try process.run() } catch { return nil }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else { return nil }
        return String(decoding:data,as:UTF8.self).trimmingCharacters(in:.whitespacesAndNewlines)
    }
}
