// S00-04 — launcher tối thiểu: chạy runner.applescript qua osascript để macOS gán quyền Automation cho app.
// Dùng: Launcher <result.json> <runner.applescript> <file.jsx> <params.json> <timeout_s>
// Không nối chuỗi vào shell; tham số truyền thẳng qua argv của Process.
import Foundation

func emit(_ path: String, _ obj: [String: Any]) {
    let data = (try? JSONSerialization.data(withJSONObject: obj, options: [.sortedKeys])) ?? Data("{}".utf8)
    try? data.write(to: URL(fileURLWithPath: path), options: .atomic)
}

let a = CommandLine.arguments
guard a.count == 6, let timeout = Int(a[5]) else {
    FileHandle.standardError.write(Data("Dùng: Launcher <result.json> <runner> <jsx> <params> <timeout_s>\n".utf8))
    exit(64)
}
let resultPath = a[1]
let p = Process()
p.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
p.arguments = [a[2], a[3], a[4], String(timeout)]
let out = Pipe(), err = Pipe()
p.standardOutput = out
p.standardError = err
do { try p.run() } catch {
    emit(resultPath, ["ok": false, "code": "spawn", "message": "Không chạy được osascript."])
    exit(1)
}
let deadline = Date().addingTimeInterval(Double(timeout) + 10)
while p.isRunning && Date() < deadline { Thread.sleep(forTimeInterval: 0.1) }
if p.isRunning { p.terminate() }
p.waitUntilExit()
let so = String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
let se = String(data: err.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
var res: [String: Any] = ["rc": Int(p.terminationStatus), "stdout": so.trimmingCharacters(in: .whitespacesAndNewlines)]
if p.terminationStatus == 0 {
    res["ok"] = true
} else if se.contains("-1743") {
    res["ok"] = false; res["code"] = "automation_denied"
    res["message"] = "Chưa có quyền Tự động hoá: mở Cài đặt hệ thống → Quyền riêng tư & Bảo mật → Tự động hoá, bật Photoshop cho ứng dụng này."
} else if se.contains("-1712") {
    res["ok"] = false; res["code"] = "busy"
    res["message"] = "Photoshop đang bận, hãy đóng hộp thoại."
} else {
    res["ok"] = false; res["code"] = "error"
    res["message"] = "Photoshop báo lỗi (rc \(p.terminationStatus))."
    res["stderr_tail"] = String(se.suffix(200))
}
emit(resultPath, res)
exit(res["ok"] as? Bool == true ? 0 : 1)
