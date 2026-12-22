import AppKit
final class KeyClipboard {
    private let board:NSPasteboard
    private var ownChange:Int?
    private var expiration: Timer?
    init(_ board:NSPasteboard) { self.board = board }
    func copy(_ value:String) -> Bool {
        guard !value.isEmpty else { return false }
        expiration?.invalidate()
        board.prepareForNewContents(with: .currentHostOnly)
        let marker = NSPasteboard.PasteboardType("org.nspasteboard.ConcealedType")
        guard board.setData(Data(), forType:marker), board.setString(value,forType:.string) else { return false }
        ownChange = board.changeCount
        expiration = Timer.scheduledTimer(withTimeInterval: 45, repeats:false) { [weak self] _ in self?.clear() }
        return true
    }
    func clear() {
        expiration?.invalidate()
        if board.changeCount == ownChange { board.prepareForNewContents(with:.currentHostOnly) }
        ownChange = nil
    }
}
