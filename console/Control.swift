import Foundation

@main struct Control {
    static func main() {
        let action = CommandLine.arguments.last
        let before = Service.status()
        if action == "stop" {
            if before == .stopped { print("Already stopped."); return }
            guard Service.stop() else { fail("Cannot stop an unmanaged or unavailable service.") }
        } else if action == "start" {
            if before == .stopped && !Service.start() { fail("Unable to start oMLX.") }
            if before == .busy { fail("Check the local profile, launch job and port 8000.") }
        } else {
            print("Qwen Console:", before)
            if before != .running { exit(1) }
            return
        }
        let target: Service = action == "stop" ? .stopped : .running
        for _ in 0..<100 {
            if Service.status() == target { print("Qwen Console:", target); return }
            Thread.sleep(forTimeInterval: 1)
        }
        fail("Timed out waiting for the oMLX service.")
    }

    static func fail(_ message:String) -> Never {
        FileHandle.standardError.write(Data((message + "\n").utf8))
        exit(1)
    }
}
