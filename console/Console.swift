import SwiftUI
import AppKit

private let keys = KeyClipboard(.general)
private let admin = URL(string:"http://127.0.0.1:8000/admin")!

struct Console: View {
    @State private var status:Service = .starting
    @State private var working = false
    @State private var note = "모델 설정은 관리 화면에서 바꿀 수 있어요."
    @State private var confirm = false
    @State private var hasClient = false
    @State private var tab = 0
    @State private var endpoint = ""
    @State private var lanError = false
    @State private var rows:[UserKey] = []
    @State private var name = ""
    @State private var revoke:UserKey?
    @State private var changing = false
    private let tick = Timer.publish(every: 8, on:.main, in:.common).autoconnect()
    private var stateText:String {
        switch status {
        case .running: return "실행 중"
        case .starting: return "확인 중"
        case .stopped: return "중지됨"
        case .busy: return "연결 확인 필요"
        }
    }
    private func refresh(_ action:String = "") {
        guard !working else { return }
        working = true
        Task {
            let (next, exists, success, url) = await Task.detached {
                var success = true
                if action == "start" { success = Service.start() }
                if action == "stop" { success = Service.stop() }
                var next = Service.status()
                if action == "start" && success {
                    for _ in 0..<45 {
                        if next == .running { break }
                        try? await Task.sleep(nanoseconds:1_000_000_000)
                        next = Service.status()
                    }
                }
                var mode = "status"
                if action == "start" && next == .running { mode = "resume" }
                if action == "on" && next == .running { mode = "on" }
                if action == "off" { mode = "off" }
                let url = LAN.command(mode)
                return (next, Profile.current()?.secret(admin:false) != nil, success, url)
            }.value
            status = next
            lanError = url == nil
            if let url { endpoint = url }
            working = false
            hasClient = exists
            rows = Profile.current()?.users ?? []
            if lanError { note = "사내망 연결과 8001번 포트를 확인해 주세요." }
            else if !success { note = "작업을 완료하지 못했어요. 상태를 다시 확인하세요." }
            else if action == "on" && !endpoint.isEmpty { note = "사내 접속을 켰어요. 사용자별로 키를 발급해 주세요." }
            else if action == "off" { note = "사내 접속을 껐어요. 이 Mac에서는 계속 사용할 수 있어요." }
            else if action == "open" && next == .running { NSWorkspace.shared.open(admin) }
            else if action == "start" && next == .running { note = "서버가 준비됐어요. 관리 화면을 열 수 있어요." }
            else if action == "stop" { note = "서버를 중지했어요." }
        }
    }

    private var sharing:some View {
        VStack(alignment:.leading,spacing:12) {
            HStack {
                Label("사내망에서 사용",systemImage:"network").font(.headline)
                Spacer()
                Toggle("사내 접속",isOn:Binding(get:{ !endpoint.isEmpty },
                    set:{ refresh($0 ? "on" : "off") }))
                    .labelsHidden().toggleStyle(.switch)
                    .disabled(working || (status != .running && endpoint.isEmpty))
            }
            if !endpoint.isEmpty && !lanError {
                Text(endpoint).font(.system(.body,design:.monospaced)).textSelection(.enabled)
                HStack {
                    Button("API 주소 복사") {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(endpoint,forType:.string)
                        note = "API 기본 주소를 복사했어요."
                    }
                    Button("채팅 주소 복사") {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(endpoint + "/chat/completions", forType:.string)
                        note = "IngenuityPrint용 채팅 주소를 복사했어요."
                    }
                }
                Text("사용자 키가 필요해요. 관리 화면은 이 Mac에서만 열려요.")
                    .font(.callout).foregroundStyle(.secondary)
            } else {
                Text("같은 사내망에 있는 PC에서 사용자 키로 모델을 호출할 수 있어요.")
                    .foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
            }
            Label("HTTP는 암호화되지 않아요. 신뢰하는 사내망에서만 켜세요.",systemImage:"lock.open")
                .font(.caption).foregroundStyle(.secondary)
        }
    }
    private func copyKey(_ isAdmin: Bool) {
        guard let value = Profile.current()?.secret(admin:isAdmin), keys.copy(value) else {
            note = "키가 없거나 복사할 수 없어요. 설정을 확인하세요."
            return
        }
        note = isAdmin ? "관리자 키를 복사했어요. 로그인 창에 붙여넣으세요." : "사용 키를 복사했어요. IngenuityPrint에 붙여넣으세요."
    }
    private func changeKey(_ entry:UserKey? = nil) {
        let label = name
        changing = true
        Task {
            let ok:Bool
            if let entry {
                ok = await KeyManager.revoke(entry)
            } else {
                ok = await KeyManager.create(label)
            }
            changing = false
            let profile = Profile.current()
            rows = profile?.users ?? []
            hasClient = profile?.secret(admin:false) != nil
            guard ok else { note = "변경하지 못했어요. 서버 상태와 키 이름을 확인하세요."; return }
            if entry == nil { name = "" }
            note = entry == nil ? "사용 키를 발급했어요. 목록에서 복사하세요." : "선택한 사용 키를 폐기했어요."
        }
    }

    private var keyList: some View {
        VStack(alignment:.leading, spacing:12) {
            Text("사용자별 API 키").font(.headline)
            HStack {
                TextField("새 키 이름",text:$name).textFieldStyle(.roundedBorder)
                Button("키 발급") { changeKey() }
                    .disabled(Profile.validName(name,existing:rows.map(\.name)) == nil)
            }
            ScrollView {
                VStack(spacing:8) {
                    if rows.isEmpty { Text("등록한 사용 키가 없어요.").foregroundStyle(.secondary) }
                    ForEach(rows) { item in
                        HStack {
                            Text(item.name.isEmpty ? "이름 없음" : item.name).lineLimit(1)
                            Spacer()
                            Button("복사") {
                                guard Profile.current()?.users.contains(where: { $0.id == item.id }) == true,
                                      keys.copy(item.value) else { note = "사용 키를 다시 확인하세요."; return }
                                note = "사용 키를 복사했어요."
                            }
                            Button("폐기",role:.destructive) { revoke = item }
                        }
                    }
                }
            }.frame(height:128)
        }
        .disabled(status != .running || changing)
        .alert("사용 키를 폐기할까요?", isPresented:Binding(get:{revoke != nil}, set:{if !$0 { revoke = nil }}), presenting:revoke) { item in
            Button("취소",role:.cancel) {}
            Button("키 폐기",role:.destructive) { changeKey(item) }
        } message: { item in
            Text("‘\(item.name)’ 키를 사용하던 기기는 새 키가 필요해요.")
        }
    }

    var body: some View {
        VStack(alignment:.leading,spacing:18) {
            HStack(spacing:12) {
                Image(systemName:"cpu.fill").font(.system(size:26)).foregroundStyle(.teal)
                VStack(alignment:.leading,spacing:3) {
                    Text("Qwen4").font(.title.bold())
                    Text(lanError ? "35B-A3B  ·  사내 접속 확인 필요" :
                        endpoint.isEmpty ? "35B-A3B  ·  oMLX  ·  이 Mac에서만 사용" : "35B-A3B  ·  oMLX  ·  사내 접속 켜짐")
                        .font(.callout).foregroundStyle(.secondary)
                }
                Spacer()
                Circle().fill(status == .running ? Color.green : Color.secondary).frame(width:8,height:8)
                Text(stateText).font(.callout.weight(.medium))
            }
            HStack {
                Text("127.0.0.1:8000").font(.system(.body,design:.monospaced)).textSelection(.enabled)
                Spacer()
                if status == .running {
                    Button("서버 중지") { confirm = true }
                } else {
                    Button("서버 시작") { refresh("start") }.disabled(status != .stopped)
                }
                Button("관리 화면 열기") { refresh("open") }.buttonStyle(.borderedProminent).disabled(status != .running)
            }.controlSize(.large).disabled(working)
            Picker("설정",selection:$tab) {
                Text("서버와 로그인").tag(0)
                Text("API 키 관리").tag(1)
                Text("사내 접속").tag(2)
            }.pickerStyle(.segmented).labelsHidden()
            if tab == 2 {
                sharing
            } else if tab == 1 {
                keyList
            } else {
            HStack {
                VStack(alignment:.leading,spacing:4) {
                    Text("관리자 키").font(.headline)
                    Text("관리 화면에 로그인할 때만 사용하세요.").foregroundStyle(.secondary)
                }
                Spacer()
                Button("관리자 키 복사") { copyKey(true) }.disabled(status != .running)
            }
            HStack {
                VStack(alignment:.leading,spacing:4) {
                    Text("IngenuityPrint-local").font(.headline)
                    Text(hasClient ? "앱에서 추론을 요청할 때 사용하는 키" : "관리 화면에서 사용 키를 확인하세요.").foregroundStyle(.secondary)
                }
                Spacer()
                Button("사용 키 복사") { copyKey(false) }.disabled(!hasClient || status != .running)
            }
            }
            VStack(alignment:.leading,spacing:5) {
                Text(status == .busy ? "로컬 포트나 설정이 달라 연결을 중단했어요." : note).font(.callout.weight(.medium))
                Text("복사한 키는 45초 후 또는 창을 닫을 때 클립보드에서 지워요.").font(.caption).foregroundStyle(.secondary)
            }.padding(12).frame(maxWidth:.infinity,alignment:.leading).background(.quaternary,in:RoundedRectangle(cornerRadius:10))
        }
        .padding(24).frame(width:488)
        .onAppear { refresh() }
        .onReceive(tick) { _ in refresh() }
        .onDisappear { keys.clear() }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.willTerminateNotification)) { _ in keys.clear() }
        .alert("서버를 중지할까요?",isPresented:$confirm) {
            Button("취소",role:.cancel) {}
            Button("서버 중지",role:.destructive) { refresh("stop") }
        } message: { Text("진행 중인 요청이 끝나지 않을 수 있어요. 이 창에서 다시 시작할 수 있어요.") }
    }
}

@main struct QwenConsole: App {
    var body: some Scene {
        Window("Qwen Console", id:"main") { Console() }
            .windowResizability(.contentSize)
    }
}
