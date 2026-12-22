import Foundation
@main struct Tests {
    static func main() throws {
        var failures = 0
        func check(_ ok: Bool, _ label: String) {
            print(ok ? "PASS" : "FAIL", label)
            if !ok { failures += 1 }
        }
        let base = #"{"server":{"host":"127.0.0.1","port":8000},"auth":{"api_key":"fake-admin","sub_keys":[{"name":"other","key":"other-user"},{"name":"IngenuityPrint-local","key":"fake-user"}],"allow_unauthenticated_inference":false,"skip_api_key_verification":false}}"#
        func build(_ text:String) -> Profile? { Profile(Data(text.utf8)) }
        let p = build(base)
        check(p != nil, "Authenticated loopback profile accepted")
        check(p?.secret(admin: false) == "fake-user", "Exact named key selected")
        check(p?.secret(admin: true) == "fake-admin", "Admin copy explicit")
        check(build(base.replacingOccurrences(of: "IngenuityPrint-local", with:"disabled"))?.secret(admin:false) == nil, "Never fall back to admin")
        check(build(base.replacingOccurrences(of:"127.0.0.1",with:"0.0.0.0")) == nil, "Reject network binding")
        check(build(base.replacingOccurrences(of:"8000",with:"8001")) == nil, "Reject port mismatch")
        check(build(base.replacingOccurrences(of:"false",with:"true")) == nil, "Reject disabled auth")
        check(build(base.replacingOccurrences(of:"fake-admin",with:"")) == nil,"Reject missing admin key")
        check(build("invalid") == nil, "Malformed settings fail closed")
        check(Service.identify("p43\nf4\nn127.0.0.1:8000\n", pid:"43") == .running, "Match only the managed listener")
        check(Service.identify("p43\nf4\nn127.0.0.1:8000\n", pid:"44") == .busy, "Do not open an unrelated service")
        check(Service.identify("p43\nf4\nn*:8000\n",pid:"43") == .busy, "Reject nonlocal listeners")
        check(Service.identify("",pid:nil) == .stopped,"Allow startup only on a vacant port")
        check(Service.identify("",pid:"43") == .starting,"Suppress duplicate starts")
        check(p?.users.map(\.name) == ["other","IngenuityPrint-local"], "List user keys without exposing the administrator")
        check(Profile.validName("  tester  ", existing: ["other"]) == "tester", "Normalize a new user label")
        check(Profile.validName(" other ", existing: ["other"]) == nil, "Prevent duplicate user labels")
        check(Profile.validName(" ", existing: []) == nil, "Reject blank labels")
        if failures>0 { exit(1) }
    }
}
