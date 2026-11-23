// STARSHIP's menu bar icon. It runs the server, restarts it if it crashes, and shows whether it's answering.
// It runs the server itself, rather than leaving that to a background service, because macOS lets an app
// read the Documents folder once you allow it, and a background service has no way to ask.
import AppKit

let localAddress = URL(string: "http://127.0.0.1:8080")!
let port = "8080"
let checkEvery: TimeInterval = 10
let firstRetry: TimeInterval = 5
let longestRetry: TimeInterval = 60
let logLimitBytes = 5_000_000

enum State { case running, starting, stopped, busy }

final class Menu: NSObject, NSApplicationDelegate, NSMenuDelegate {
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    let menu = NSMenu()
    let service = Bundle.main.object(forInfoDictionaryKey: "StarshipService") as? String ?? ""
    var state = State.starting
    var server: Process?
    var wanted = true
    var retry = firstRetry
    var phoneAddress: String?

    var logPath: String { URL(fileURLWithPath: service).deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("logs/starship.log").path }

    func applicationDidFinishLaunching(_ notification: Notification) {
        menu.delegate = self
        item.menu = menu
        show(.starting)
        launch()
        Timer.scheduledTimer(withTimeInterval: checkEvery, repeats: true) { [weak self] _ in self?.check() }
        findPhoneAddress()
    }

    func applicationWillTerminate(_ notification: Notification) {
        wanted = false
        halt()
    }

    // MARK: Running the server

    func running() -> Bool { server?.isRunning == true || !pids().isEmpty }

    /// Whatever is listening on STARSHIP's port, such as a server left behind by an earlier copy of this app.
    /// Looking at the port, rather than searching command lines, can't be fooled by a command that merely mentions it.
    func pids() -> [String] {
        run("/usr/sbin/lsof", ["-nP", "-t", "-iTCP:\(port)", "-sTCP:LISTEN"]).split(separator: "\n").map(String.init)
    }

    func launch() {
        guard wanted, !running() else { return }
        rotateLog()
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/zsh")
        process.arguments = [service, "run"]
        if FileManager.default.fileExists(atPath: logPath) || FileManager.default.createFile(atPath: logPath, contents: nil),
           let log = FileHandle(forWritingAtPath: logPath) {
            log.seekToEndOfFile()
            process.standardOutput = log
            process.standardError = log
        }
        process.terminationHandler = { [weak self] _ in
            DispatchQueue.main.async {
                guard let self, self.wanted else { return }
                // Crashed or failed to start: try again, waiting longer each time so a broken setup doesn't spin.
                self.show(.starting)
                DispatchQueue.main.asyncAfter(deadline: .now() + self.retry) { self.launch() }
                self.retry = min(self.retry * 2, longestRetry)
            }
        }
        do { try process.run(); server = process } catch { server = nil }
    }

    /// Stops the server, including one left behind by an earlier copy of this app.
    func halt() {
        server?.terminationHandler = nil
        server?.terminate()
        server?.waitUntilExit()
        server = nil
        for pid in pids() { _ = run("/bin/kill", ["-TERM", pid]) }
    }

    func rotateLog() {
        let size = (try? FileManager.default.attributesOfItem(atPath: logPath)[.size] as? Int) ?? 0
        guard size > logLimitBytes else { return }
        try? FileManager.default.removeItem(atPath: logPath + ".1")
        try? FileManager.default.moveItem(atPath: logPath, toPath: logPath + ".1")
    }

    /// Ask STARSHIP itself whether it's answering.
    func check() {
        guard state != .busy else { return }
        if wanted && !running() { launch() }
        var request = URLRequest(url: localAddress.appendingPathComponent("api/session"))
        request.timeoutInterval = 3
        URLSession.shared.dataTask(with: request) { [weak self] _, response, _ in
            let up = (response as? HTTPURLResponse)?.statusCode == 200
            DispatchQueue.main.async {
                guard let self, self.state != .busy else { return }
                if up { self.retry = firstRetry }
                self.show(up ? .running : self.wanted ? .starting : .stopped)
            }
        }.resume()
    }

    // MARK: The icon and menu

    func show(_ next: State) {
        state = next
        let (symbol, label): (String, String) = {
            switch next {
            case .running: return ("flame.fill", "Starship is running")
            case .starting: return ("flame", "Starship is starting…")
            case .busy: return ("hourglass", "Working…")
            case .stopped: return ("flame.circle", "Starship is stopped")
            }
        }()
        let image = NSImage(systemSymbolName: symbol, accessibilityDescription: label)
        image?.isTemplate = true
        item.button?.image = image
        item.button?.toolTip = label
    }

    func findPhoneAddress() {
        DispatchQueue.global().async { [weak self] in
            let output = self?.run("/usr/local/bin/tailscale", ["serve", "status"]) ?? ""
            let address = output.split(whereSeparator: { $0 == " " || $0 == "\n" }).first { $0.hasPrefix("https://") }.map(String.init)
            DispatchQueue.main.async { self?.phoneAddress = address }
        }
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        let status = NSMenuItem(title: item.button?.toolTip ?? "", action: nil, keyEquivalent: "")
        status.isEnabled = false
        menu.addItem(status)
        menu.addItem(.separator())
        add("Open Starship", #selector(open), enabled: state == .running)
        if let phoneAddress { add("Copy phone address", #selector(copyPhoneAddress), enabled: true, tip: phoneAddress) }
        menu.addItem(.separator())
        if state == .stopped {
            add("Start Starship", #selector(start), enabled: true)
        } else {
            add("Restart Starship", #selector(restart), enabled: state != .busy)
            add("Stop Starship", #selector(stop), enabled: state != .busy)
        }
        add("Show log", #selector(showLog), enabled: true)
    }

    func add(_ title: String, _ action: Selector, enabled: Bool, tip: String? = nil) {
        let entry = NSMenuItem(title: title, action: enabled ? action : nil, keyEquivalent: "")
        entry.target = self
        entry.toolTip = tip
        menu.addItem(entry)
    }

    @objc func open() { NSWorkspace.shared.open(localAddress) }

    @objc func copyPhoneAddress() {
        guard let phoneAddress else { return }
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(phoneAddress, forType: .string)
    }

    @objc func start() {
        wanted = true
        retry = firstRetry
        show(.starting)
        launch()
    }

    @objc func restart() {
        show(.busy)
        DispatchQueue.global().async { [weak self] in
            self?.halt()
            DispatchQueue.main.async { self?.show(.starting); self?.start() }
        }
    }

    @objc func stop() {
        let alert = NSAlert()
        alert.messageText = "Stop Starship?"
        alert.informativeText = "Your phone won't be able to reach it, and the crew won't check in, until you start it again here or next log in."
        alert.addButton(withTitle: "Stop")
        alert.addButton(withTitle: "Cancel")
        NSApp.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        wanted = false
        show(.busy)
        DispatchQueue.global().async { [weak self] in
            self?.halt()
            DispatchQueue.main.async { self?.show(.stopped) }
        }
    }

    @objc func showLog() { NSWorkspace.shared.open(URL(fileURLWithPath: logPath)) }

    @discardableResult
    func run(_ tool: String, _ arguments: [String]) -> String {
        let process = Process()
        let pipe = Pipe()
        process.executableURL = URL(fileURLWithPath: tool)
        process.arguments = arguments
        process.standardOutput = pipe
        process.standardError = pipe
        do { try process.run() } catch { return "" }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        return String(data: data, encoding: .utf8) ?? ""
    }
}

let app = NSApplication.shared
let delegate = Menu()
app.delegate = delegate
// "service.sh stop" and logging out end this app with SIGTERM, which skips applicationWillTerminate.
// Stop the server first, so it isn't left running on its own.
signal(SIGTERM, SIG_IGN)
let terminate = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
terminate.setEventHandler {
    delegate.wanted = false
    delegate.halt()
    exit(0)
}
terminate.resume()
app.setActivationPolicy(.accessory)
app.run()
