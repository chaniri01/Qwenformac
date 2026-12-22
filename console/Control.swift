import Foundation

@main struct Control {
    static func main() {
        let action = CommandLine.arguments.last
        let before = Service.status()
        if action == "check-local" { exit(before == .running ? 0 : 1) }
        if action == "stop" {
            if before == .stopped {
                guard LAN.command("stop") != nil else { fail("Cannot stop LAN sharing.") }
                print("Already stopped.")
                return
            }
            guard Service.stop() else { fail("Cannot stop an unmanaged or unavailable service.") }
        } else if action == "start" || action == "lan" || action == "local" {
            if action == "local" && LAN.command("off") == nil { fail("Cannot disable LAN sharing.") }
            if before == .stopped && !Service.start() { fail("Unable to start oMLX.") }
            if before == .busy { fail("Check the local profile, launch job and port 8000.") }
        } else {
            print("Qwen Console:", before)
            showLAN("status")
            if before != .running { exit(1) }
            return
        }
        let target: Service = action == "stop" ? .stopped : .running
        for _ in 0..<100 {
            if Service.status() == target {
                print("Qwen Console:", target)
                if target == .running { showLAN(action == "lan" ? "on" : "resume") }
                return
            }
            Thread.sleep(forTimeInterval: 1)
        }
        fail("Timed out waiting for the oMLX service.")
    }

    static func showLAN(_ command:String) {
        guard let url = LAN.command(command) else { fail("Check LAN settings and port 8001.") }
        print("LAN:", url.isEmpty ? "off" : url)
    }

    static func fail(_ message:String) -> Never {
        FileHandle.standardError.write(Data((message + "\n").utf8))
        exit(1)
    }
}
