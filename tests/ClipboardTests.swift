import AppKit
@main struct ClipboardTests {
    static func main() {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        let safe = KeyClipboard(board)
        guard safe.copy("sample-a") && board.string(forType:.string) == "sample-a" else {
            print("FAIL explicit copy"); exit(1)
        }
        guard board.types?.contains(NSPasteboard.PasteboardType("org.nspasteboard.ConcealedType")) == true else {
            print("FAIL conceal"); exit(1)
        }
        safe.clear()
        guard board.string(forType:.string) == nil else { print("FAIL expire"); exit(1) }
        _ = safe.copy("sample-b")
        board.clearContents()
        board.setString("unrelated",forType:.string)
        safe.clear()
        guard board.string(forType:.string) == "unrelated" else { print("FAIL unrelated contents"); exit(1) }
        print("PASS copy, conceal, expire, preserve unrelated contents")
    }
}
