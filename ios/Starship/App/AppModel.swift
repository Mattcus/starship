import Foundation
import LocalAuthentication
import SwiftData
import SwiftUI
import UIKit

/// App-wide state: pairing, the Face ID lock, reachability, the screen cache and the offline write queue.
@Observable
final class AppModel {
    enum Phase: Equatable { case pairing, locked, ready }

    static let lockAfter: TimeInterval = 5 * 60
    private static let tokenAccount = "device-token"
    private static let serverKey = "serverURL"

    private(set) var phase: Phase
    private(set) var isOffline = false
    /// When the ship last answered anything, kept across launches for Settings › Ship.
    private(set) var lastAnswered: Date? = UserDefaults.standard.object(forKey: "lastAnswered") as? Date
    private(set) var pendingWrites = 0
    /// Why the ship last refused a queued change (e.g. iCloud said no), so the screen can say so once.
    var refusal: String?
    private(set) var pendingMissionIds: Set<Int> = []
    /// The paid-work timer, kept on the phone so it starts and stops with no signal (Phase 2, slice G).
    private(set) var runningTimer: RunningTimer? = AppModel.loadTimer()
    private(set) var serverURL: URL?
    private var token: String?
    private var backgroundedAt: Date?
    private let requireUnlock: Bool
    private var isFlushing = false
    private let context: ModelContext

    static var defaultServer: String {
        (Bundle.main.object(forInfoDictionaryKey: "StarshipDefaultServer") as? String) ?? "http://127.0.0.1:8090"
    }

    init(container: ModelContainer, requireUnlock: Bool = true) {
        self.requireUnlock = requireUnlock
        context = container.mainContext
        let token = Keychain.read(Self.tokenAccount)
        let serverURL = UserDefaults.standard.string(forKey: Self.serverKey).flatMap(URL.init(string:))
        self.token = token
        self.serverURL = serverURL
        phase = (token == nil || serverURL == nil) ? .pairing : (requireUnlock ? .locked : .ready)
        refreshPendingState()
    }

    var api: APIClient? {
        guard let serverURL else { return nil }
        return APIClient(baseURL: serverURL, token: token)
    }

    // MARK: Pairing

    func pair(server: String, password: String) async throws {
        let trimmed = server.trimmingCharacters(in: .whitespacesAndNewlines).trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        guard let url = URL(string: trimmed), url.scheme == "http" || url.scheme == "https", url.host() != nil else {
            throw APIError.server(0, "That doesn't look like a server address.")
        }
        let response = try await APIClient(baseURL: url, token: nil).pair(password: password, deviceName: UIDevice.current.name)
        Keychain.save(response.token, for: Self.tokenAccount)
        UserDefaults.standard.set(url.absoluteString, forKey: Self.serverKey)
        token = response.token
        serverURL = url
        isOffline = false
        phase = .ready  // they've just proved who they are with the password
        Task { await flushQueue() }
    }

    /// Back to the pairing screen. Cached screens and unsent changes are kept: once the phone is paired
    /// again they show and sync as before, so a tick made in flight mode is never lost to a revoked token.
    func unpair() {
        Keychain.delete(Self.tokenAccount)
        token = nil
        phase = .pairing
    }

    var serverAddress: String { serverURL?.absoluteString ?? Self.defaultServer }

    func devices() async throws -> [PairedDevice] {
        guard let api else { throw APIError.unauthorized }
        return try await api.get("api/v2/devices")
    }

    func revoke(_ device: PairedDevice) async throws {
        guard let api else { throw APIError.unauthorized }
        _ = try await api.data("api/v2/devices/\(device.id)", method: "DELETE")
        if device.thisDevice { unpair() }
    }

    // MARK: Face ID lock

    func unlock() async {
        let context = LAContext()
        context.localizedCancelTitle = "Not now"
        var error: NSError?
        guard context.canEvaluatePolicy(.deviceOwnerAuthentication, error: &error) else {
            // No passcode on this device (e.g. a fresh simulator): there is nothing to unlock with.
            if (error as? LAError)?.code == .passcodeNotSet { phase = .ready }
            return
        }
        if (try? await context.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: "Unlock Starship")) == true {
            phase = .ready
        }
    }

    func scenePhaseChanged(_ scenePhase: ScenePhase) {
        switch scenePhase {
        case .background:
            backgroundedAt = .now
        case .active:
            if requireUnlock, phase == .ready, let backgroundedAt, Date.now.timeIntervalSince(backgroundedAt) > Self.lockAfter {
                phase = .locked
            }
            backgroundedAt = nil
            Task { await flushQueue(); await syncHealth(); await keepPhoneBackup() }
        default:
            break
        }
    }

    // MARK: Network + cache

    func fetch(_ path: String) async throws -> Data {
        guard let api else { throw APIError.unauthorized }
        do {
            let data = try await api.data(path)
            markReachable()
            return data
        } catch APIError.unreachable {
            isOffline = true
            throw APIError.unreachable
        } catch APIError.unauthorized {
            unpair()
            throw APIError.unauthorized
        }
    }

    private func noteAnswered() {
        lastAnswered = .now
        UserDefaults.standard.set(lastAnswered, forKey: "lastAnswered")
    }

    private func markReachable() {
        let wasOffline = isOffline
        isOffline = false
        noteAnswered()
        if wasOffline || pendingWrites > 0 { Task { await flushQueue() } }
    }

    func cached(_ key: String) -> CachedScreen? {
        try? context.fetch(FetchDescriptor<CachedScreen>(predicate: #Predicate { $0.key == key })).first
    }

    func store(_ key: String, body: Data) {
        if let row = cached(key) {
            row.body = body
            row.updatedAt = .now
        } else {
            context.insert(CachedScreen(key: key, body: body))
        }
        try? context.save()
    }

    // MARK: Offline write queue (decision D7)

    /// Tick a mission: shows as done at once, and syncs now or whenever the ship is next reachable.
    func tickMission(_ id: Int) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/tasks/\(id)/done", missionId: id))
        await flushQueue()
    }

    func updateRoom(_ key: String, _ change: RoomChange) async {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/rooms/\(key)", body: try? encoder.encode(change)))
        await flushQueue()
    }

    static func encode<T: Encodable>(_ value: T) -> Data? {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        return try? encoder.encode(value)
    }

    /// Quick capture: lands in the inbox now, or as soon as the ship is reachable. Never lost, never sent twice.
    func capture(_ text: String) async {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        enqueue(PendingWrite(method: "POST", path: "api/v2/inbox", body: Self.encode(CaptureBody(text: trimmed, clientId: UUID().uuidString))))
        await flushQueue()
    }

    /// Captures still waiting in the offline queue, oldest first.
    var pendingCaptures: [String] {
        _ = pendingWrites  // re-read when the queue changes
        let writes = (try? context.fetch(FetchDescriptor<PendingWrite>(sortBy: [SortDescriptor(\.createdAt)]))) ?? []
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return writes.filter { $0.path == "api/v2/inbox" && $0.method == "POST" }
            .compactMap { $0.body.flatMap { try? decoder.decode(CaptureBody.self, from: $0) }?.text }
    }

    /// Done, later or skip on one of the top three.
    func answer(_ item: TopItem, _ response: String) async {
        let body = SuggestionAnswer(key: item.key, kind: item.kind, response: response, missionId: item.missionId,
                                    commitmentId: item.commitmentId, inboxId: item.inboxId, opportunityId: item.opportunityId,
                                    invoiceId: item.invoiceId, questId: item.kind == "bill" ? item.questId : nil)
        enqueue(PendingWrite(method: "POST", path: "api/v2/suggestions/answer", body: Self.encode(body),
                             missionId: response == "done" ? item.missionId : nil))
        await flushQueue()
    }

    /// Tick off an inbox item, or sort it into a room.
    func changeInbox(_ id: Int, status: String? = nil, room: String? = nil) async {
        struct Change: Encodable { let status: String?; let room: String? }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/inbox/\(id)", body: Self.encode(Change(status: status, room: room))))
        await flushQueue()
    }

    /// Turn an inbox item into a mission in a project.
    func inboxToMission(_ id: Int, projectId: Int) async {
        struct Body: Encodable { let projectId: Int }
        enqueue(PendingWrite(method: "POST", path: "api/v2/inbox/\(id)/mission", body: Self.encode(Body(projectId: projectId))))
        await flushQueue()
    }

    /// Send a crew message. Queued, so it goes when the ship is reachable; the server answers each one once.
    func sendChat(_ text: String, to key: String) async {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        enqueue(PendingWrite(method: "POST", path: "api/v2/chat/\(key)", body: Self.encode(ChatSend(content: trimmed, clientId: UUID().uuidString))))
        await flushQueue()
    }

    /// Messages to this conversation still waiting to go (or waiting for the crew's reply).
    func pendingChat(_ key: String) -> [String] {
        _ = pendingWrites
        let writes = (try? context.fetch(FetchDescriptor<PendingWrite>(sortBy: [SortDescriptor(\.createdAt)]))) ?? []
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return writes.filter { $0.path == "api/v2/chat/\(key)" }
            .compactMap { $0.body.flatMap { try? decoder.decode(ChatSend.self, from: $0) }?.content }
    }

    /// Approve or decline what a crew member proposed.
    func answerProposal(_ messageId: Int, in key: String, approved: Bool) async {
        struct Body: Encodable { let approved: Bool }
        enqueue(PendingWrite(method: "POST", path: "api/v2/chat/\(key)/approvals/\(messageId)", body: Self.encode(Body(approved: approved))))
        await flushQueue()
    }

    /// Accept or skip a suggested work block. Accepting writes it to Apple Calendar on the ship.
    func answerBlock(_ id: Int, accept: Bool) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/blocks/\(id)/\(accept ? "accept" : "skip")", body: nil))
        await flushQueue()
    }

    /// Slide a suggested block to a new start; it keeps its length.
    func moveBlock(_ id: Int, to start: Date) async {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        encoder.dateEncodingStrategy = .iso8601
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/blocks/\(id)", body: try? encoder.encode(BlockMove(startAt: start))))
        await flushQueue()
    }

    /// Ask the planner (rules, no AI) for this week's suggested blocks. Needs the ship, so it isn't queued.
    func suggestBlocks() async throws -> PlanResult {
        guard let api else { throw APIError.unauthorized }
        let data = try await api.data("api/v2/blocks/plan", method: "POST", timeout: 30)
        return try APIClient.decoder.decode(PlanResult.self, from: data)
    }

    /// Say what kind of day it is (or nil to go back to the calendar). Queued, so it works offline too.
    func setDayType(_ key: String?, for date: String) async {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        enqueue(PendingWrite(method: "PUT", path: "api/v2/context/override", body: try? encoder.encode(DayTypeChange(dayType: key, forDate: date))))
        await flushQueue()
    }

    // MARK: Studio (slice E): missions and steps, all safe to queue offline

    /// A stand-in id for something added on the phone, until the ship gives it a real one.
    static func localId() -> Int { -Int.random(in: 1...999_999_999) }

    /// Add a mission to a project. The client id means a resend from the queue never makes a second one.
    func addMission(to projectId: Int, title: String, dueDate: String? = nil) async {
        struct Body: Encodable { let title: String; let clientId: String; let dueDate: String? }
        enqueue(PendingWrite(method: "POST", path: "api/v2/projects/\(projectId)/missions",
                             body: Self.encode(Body(title: title, clientId: UUID().uuidString, dueDate: dueDate))))
        await flushQueue()
    }

    func editMission(_ id: Int, _ change: MissionEdit) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/missions/\(id)", body: Self.encode(change)))
        await flushQueue()
    }

    func orderMissions(in projectId: Int, _ ids: [Int]) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/projects/\(projectId)/missions/order", body: Self.encode(Order(ids: ids.filter { $0 > 0 }))))
        await flushQueue()
    }

    func addStep(to missionId: Int, title: String) async {
        guard missionId > 0 else { return }
        enqueue(PendingWrite(method: "POST", path: "api/v2/missions/\(missionId)/steps",
                             body: Self.encode(NewStep(title: title, clientId: UUID().uuidString))))
        await flushQueue()
    }

    func editStep(_ id: Int, title: String? = nil, done: Bool? = nil) async {
        guard id > 0 else { return }
        struct Body: Encodable { let title: String?; let done: Bool? }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/steps/\(id)", body: Self.encode(Body(title: title, done: done))))
        await flushQueue()
    }

    func orderSteps(in missionId: Int, _ ids: [Int]) async {
        guard missionId > 0 else { return }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/missions/\(missionId)/steps/order", body: Self.encode(Order(ids: ids.filter { $0 > 0 }))))
        await flushQueue()
    }

    // MARK: Habits and routines (slice F): queued, keyed by the phone's own date so a late sync lands on the right day

    func setHabitDay(_ id: Int, done: Bool, on day: String = NavCalendar.key(.now)) async {
        guard id > 0 else { return }
        struct Body: Encodable { let done: Bool }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/habits/\(id)/days/\(day)", body: Self.encode(Body(done: done))))
        await flushQueue()
    }

    func addHabit(_ habit: HabitEdit) async {
        var body = habit
        body.clientId = UUID().uuidString
        enqueue(PendingWrite(method: "POST", path: "api/v2/habits", body: Self.encode(body)))
        await flushQueue()
    }

    func editHabit(_ id: Int, _ change: HabitEdit) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/habits/\(id)", body: Self.encode(change)))
        await flushQueue()
    }

    func addRoutine(_ routine: HabitEdit) async {
        var body = routine
        body.clientId = UUID().uuidString
        enqueue(PendingWrite(method: "POST", path: "api/v2/routines", body: Self.encode(body)))
        await flushQueue()
    }

    func editRoutine(_ id: Int, _ change: HabitEdit) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/routines/\(id)", body: Self.encode(change)))
        await flushQueue()
    }

    func setRoutineDay(_ id: Int, done: Bool, minutes: Int? = nil, on day: String = NavCalendar.key(.now)) async {
        guard id > 0 else { return }
        struct Body: Encodable { let done: Bool; let minutes: Int? }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/routines/\(id)/days/\(day)", body: Self.encode(Body(done: done, minutes: minutes))))
        await flushQueue()
    }

    /// Search needs the ship (it isn't daily use), so it isn't cached or queued.
    func search(_ query: String) async throws -> SearchResponse {
        guard let api else { throw APIError.unauthorized }
        let encoded = query.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed.subtracting(CharacterSet(charactersIn: "&+=?"))) ?? ""
        return try await api.get("api/v2/search?q=\(encoded)")
    }

    /// A crew member's look: shown everywhere at once, then sent to the ship. Saving the same look twice is harmless.
    func saveLook(_ id: Int, _ spec: AvatarSpec) async {
        LookBook.shared.set(spec, for: id)
        struct Body: Encodable { let spec: AvatarSpec }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/crew/\(id)/look", body: Self.encode(Body(spec: spec))))
        await flushQueue()
    }

    /// Rename a crew member. Queued, so it works offline and lands when the ship is back.
    func renameCrew(_ id: Int, _ name: String) async {
        LookBook.shared.rename(id, to: name)
        struct Body: Encodable { let name: String }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/crew/\(id)/name", body: Self.encode(Body(name: name))))
        await flushQueue()
    }

    // MARK: Comms (Phase 2, slice E): channels, ideas and the content calendar, all queued except a caption draft

    func addChannel(_ new: NewChannel) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/comms/channels", body: Self.encode(new)))
        await flushQueue()
    }

    /// Rename, change, pause, bring back or remove (hide) a channel.
    func editChannel(_ id: Int, _ change: ChannelEdit) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/comms/channels/\(id)", body: Self.encode(change)))
        await flushQueue()
    }

    func orderChannels(_ ids: [Int]) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/comms/channels/order", body: Self.encode(Order(ids: ids.filter { $0 > 0 }))))
        await flushQueue()
    }

    /// Flag something as post-worthy, from any room. It lands in the Comms ideas inbox.
    func addIdea(_ idea: NewIdea) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/comms/ideas", body: Self.encode(idea)))
        await flushQueue()
    }

    func planPost(_ id: Int, _ plan: PlanRequest) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "POST", path: "api/v2/comms/posts/\(id)/plan", body: Self.encode(plan)))
        await flushQueue()
    }

    func editPost(_ id: Int, _ edit: PostEdit) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/comms/posts/\(id)", body: Self.encode(edit)))
        await flushQueue()
    }

    /// Clara drafts a caption (AI, within the caps). Needs the ship, so it isn't queued.
    func writeCaption(_ id: Int) async throws -> CommsScreen {
        guard let api, id > 0 else { throw APIError.unauthorized }
        let data = try await api.data("api/v2/comms/posts/\(id)/caption", method: "POST", rawBody: nil, timeout: 90)
        return try APIClient.decoder.decode(CommsScreen.self, from: data)
    }

    // MARK: Vault (Phase 2, slice F): income streams, payments, invoices and the tax set-aside, all queued

    func addStream(_ new: NewStream) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/vault/streams", body: Self.encode(new)))
        await flushQueue()
    }

    /// Fill in, change, pause, bring back or remove (hide) an income stream.
    func editStream(_ id: Int, _ edit: StreamEdit) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/vault/streams/\(id)", body: Self.encode(edit)))
        await flushQueue()
    }

    func orderStreams(_ ids: [Int]) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/vault/streams/order", body: Self.encode(Order(ids: ids.filter { $0 > 0 }))))
        await flushQueue()
    }

    func logPayment(_ payment: NewPayment) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/vault/payments", body: Self.encode(payment)))
        await flushQueue()
    }

    func editPayment(_ id: Int, _ edit: PaymentEdit) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/vault/payments/\(id)", body: Self.encode(edit)))
        await flushQueue()
    }

    func removePayment(_ id: Int) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/vault/payments/\(id)", body: nil))
        await flushQueue()
    }

    func addInvoice(_ invoice: NewInvoice) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/vault/invoices", body: Self.encode(invoice)))
        await flushQueue()
    }

    func editInvoice(_ id: Int, _ edit: InvoiceEdit) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/vault/invoices/\(id)", body: Self.encode(edit)))
        await flushQueue()
    }

    /// "paid", "unpaid" or "chased". Paid logs the payment against the invoice's stream.
    func markInvoice(_ id: Int, _ action: String, on day: String? = nil) async {
        struct Body: Encodable { let receivedOn: String? }
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "POST", path: "api/v2/vault/invoices/\(id)/\(action)", body: Self.encode(Body(receivedOn: day))))
        await flushQueue()
    }

    func setTax(_ percent: Double?) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/vault/tax", body: Self.encode(TaxBody(percent: percent))))
        await flushQueue()
    }

    // MARK: Paid work (Phase 2, slice G): the timer, hours, pay, commissions and freedom, all queued

    private static let timerKey = "runningTimer"

    private static func loadTimer() -> RunningTimer? {
        UserDefaults.standard.data(forKey: timerKey).flatMap { try? JSONDecoder().decode(RunningTimer.self, from: $0) }
    }

    private func keepTimer(_ timer: RunningTimer?) {
        runningTimer = timer
        if let timer, let data = try? JSONEncoder().encode(timer) {
            UserDefaults.standard.set(data, forKey: Self.timerKey)
        } else {
            UserDefaults.standard.removeObject(forKey: Self.timerKey)
        }
    }

    /// Start the timer on a project or mission. Starting another stops the first, on the ship as here.
    func startTimer(projectId: Int, taskId: Int?, title: String, at moment: Date = .now) async {
        guard projectId > 0 else { return }
        let timer = RunningTimer(clientId: UUID().uuidString, projectId: projectId, taskId: (taskId ?? 0) > 0 ? taskId : nil,
                                 title: title, startedAt: moment)
        keepTimer(timer)
        enqueue(PendingWrite(method: "POST", path: "api/v2/work/start",
                             body: Self.encode(StartBody(projectId: projectId, taskId: timer.taskId, startedAt: PaidWork.iso(moment), clientId: timer.clientId))))
        await flushQueue()
    }

    func stopTimer(at moment: Date = .now) async {
        guard let timer = runningTimer else { return }
        keepTimer(nil)
        enqueue(PendingWrite(method: "POST", path: "api/v2/work/stop",
                             body: Self.encode(StopBody(clientId: timer.clientId, endedAt: PaidWork.iso(moment)))))
        await flushQueue()
    }

    /// The ship knows of a timer this phone doesn't (started before a reinstall, say): show it so it can be stopped.
    func adoptTimer(_ row: WorkLogRow?) {
        guard runningTimer == nil, let row, row.running, let clientId = row.clientId, !clientId.isEmpty,
              let started = row.startedAt.flatMap({ try? Date($0, strategy: .iso8601) }) else { return }
        keepTimer(RunningTimer(clientId: clientId, projectId: row.projectId, taskId: row.taskId,
                               title: row.mission ?? row.project, startedAt: started))
    }

    func addHours(_ hours: NewHours) async {
        guard hours.projectId > 0 else { return }
        enqueue(PendingWrite(method: "POST", path: "api/v2/work", body: Self.encode(hours)))
        await flushQueue()
    }

    func removeHours(_ id: Int) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/work/\(id)"))
        await flushQueue()
    }

    func setPay(projectId: Int, _ body: PayBody) async {
        guard projectId > 0 else { return }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/projects/\(projectId)/pay", body: Self.encode(body)))
        await flushQueue()
    }

    func setPay(missionId: Int, _ body: PayBody) async {
        guard missionId > 0 else { return }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/missions/\(missionId)/pay", body: Self.encode(body)))
        await flushQueue()
    }

    /// Turn a project's unbilled hours into an invoice draft.
    func billHours(projectId: Int) async {
        guard projectId > 0 else { return }
        enqueue(PendingWrite(method: "POST", path: "api/v2/projects/\(projectId)/bill"))
        await flushQueue()
    }

    func addMilestone(projectId: Int, _ milestone: NewMilestone) async {
        guard projectId > 0 else { return }
        enqueue(PendingWrite(method: "POST", path: "api/v2/projects/\(projectId)/milestones", body: Self.encode(milestone)))
        await flushQueue()
    }

    func setFreedom(_ body: FreedomBody) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/vault/freedom", body: Self.encode(body)))
        await flushQueue()
    }

    // MARK: Observatory (Phase 4, slice A): calm mode and check-ins, queued so they work offline

    /// Quiet the whole crew for an hour, tonight or all day.
    func startCalm(_ kind: String) async {
        struct Body: Encodable { let kind: String; let clientId: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/observatory/calm", body: Self.encode(Body(kind: kind, clientId: UUID().uuidString))))
        await flushQueue()
    }

    func endCalm() async {
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/observatory/calm", body: nil))
        await flushQueue()
    }

    /// A mood and energy check, stamped with when he tapped it (so a queued one keeps its time).
    func checkIn(mood: Int, energy: Int, note: String = "") async {
        struct Body: Encodable { let mood: Int; let energy: Int; let note: String; let at: String; let clientId: String }
        let at = ISO8601DateFormatter().string(from: .now)
        enqueue(PendingWrite(method: "POST", path: "api/v2/observatory/checkins",
                             body: Self.encode(Body(mood: mood, energy: energy, note: note, at: at, clientId: UUID().uuidString))))
        await flushQueue()
    }

    // MARK: Apple Health (Phase 4, slice C): daily totals only, queued like every other write

    static let healthConnectedKey = "healthConnected"
    static let healthSentKey = "healthLastSent"
    var healthConnected = UserDefaults.standard.bool(forKey: AppModel.healthConnectedKey) {
        didSet { UserDefaults.standard.set(healthConnected, forKey: Self.healthConnectedKey) }
    }
    /// When Health totals last went to the ship (stored, so Settings can show it).
    var healthLastSent = UserDefaults.standard.object(forKey: AppModel.healthSentKey) as? Date {
        didSet { UserDefaults.standard.set(healthLastSent, forKey: Self.healthSentKey) }
    }

    /// Ask Apple Health for read access, then send the last two weeks.
    func connectHealth() async throws {
        try await HealthBridge.requestAccess()
        healthConnected = true
        await syncHealth(force: true)
    }

    // MARK: Quietened suggestions (catch-up A)

    func quietened() async throws -> [QuietenedKind] {
        guard let api else { throw APIError.unauthorized }
        return try await api.get("api/v2/suggestions/quietened")
    }

    func bringBack(_ kind: QuietenedKind) async throws -> [QuietenedKind] {
        guard let api else { throw APIError.unauthorized }
        // The API client escapes the path itself; escaping here too sent "%253A" and a 404.
        return try APIClient.decoder.decode([QuietenedKind].self, from: try await api.data("api/v2/suggestions/quietened/\(kind.key)", method: "DELETE"))
    }

    // MARK: Bank statements (catch-up slice D)

    /// What the ship makes of a statement. Saves nothing. Needs the ship (the file is read there).
    func previewStatement(_ upload: StatementUpload) async throws -> StatementPreview {
        guard let api else { throw APIError.unauthorized }
        let data = try await api.data("api/v2/vault/bank/preview", method: "POST", body: upload, timeout: 60)
        return try APIClient.decoder.decode(StatementPreview.self, from: data)
    }

    /// Save the new lines. Lines already in are skipped by the ship, so saving twice never doubles up.
    func importStatement(_ upload: StatementUpload) async throws -> StatementSaved {
        guard let api else { throw APIError.unauthorized }
        let data = try await api.data("api/v2/vault/bank/import", method: "POST", body: upload, timeout: 90)
        return try APIClient.decoder.decode(StatementSaved.self, from: data)
    }

    /// Correct a line's category; teaching makes it the rule for that merchant. Queued, so it works offline.
    func recategorise(_ line: BankLine, to category: String, teach: Bool) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/vault/bank/transactions/\(line.id)/category",
                             body: Self.encode(CategoryChange(category: category, teach: teach))))
        await flushQueue()
    }

    // MARK: App-wide Settings (catch-up slice C)

    /// Daily notification budget and quiet hours. Queued, so it works offline.
    func saveNotifications(_ change: NotificationChange) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/settings/notifications", body: Self.encode(change)))
        await flushQueue()
    }

    /// Everything in the ship as one JSON file (no tokens or keys), saved to a temporary file to share.
    func exportEverything() async throws -> URL {
        guard let api else { throw APIError.unauthorized }
        let data = try await api.data("api/v2/export", timeout: 120)
        let day = Date.now.formatted(Date.ISO8601FormatStyle(timeZone: .current).year().month().day())  // his day, not UTC
        let url = FileManager.default.temporaryDirectory.appending(path: "starship-export-\(day).json")
        try data.write(to: url, options: [.atomic, .completeFileProtection])
        return url
    }

    // MARK: Evening wrap and Sunday planning (catch-up slice B): queued, so they work offline

    /// "Not tonight" on the evening card.
    func hideEvening() async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/evening/hide", body: nil))
        await flushQueue()
    }

    /// The week's focus goals and/or how last week felt.
    func saveWeekPlan(_ change: WeekPlanChange) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/week-plan", body: Self.encode(change)))
        await flushQueue()
    }

    func lockWeekPlan(_ weekStart: String) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/week-plan/\(weekStart)/lock", body: nil))
        await flushQueue()
    }

    // MARK: Backups

    func backupStatus() async throws -> BackupStatus {
        guard let api else { throw APIError.unauthorized }
        return try await api.get("api/v2/backups")
    }

    /// Keep the ship's newest backup on the phone. At most one check a day unless forced; downloads only a newer one.
    /// Quiet: a failure just tries again next time (Settings shows how old the phone's copy is).
    @discardableResult
    func keepPhoneBackup(force: Bool = false) async -> Bool {
        guard let api, force || PhoneBackups.isDue() else { return false }
        do {
            let status: BackupStatus = try await api.get("api/v2/backups")
            guard let latest = status.latest else { return false }
            let name = PhoneBackups.fileName(forSnapshot: latest.name)
            if !PhoneBackups.copies().contains(where: { $0.lastPathComponent == name }) {
                try PhoneBackups.save(try await api.data("api/v2/backups/latest", timeout: 90), name: name)
            }
            PhoneBackups.markChecked()
            return true
        } catch {
            return false
        }
    }

    /// "Save a copy now": a fresh snapshot on the ship, then straight onto the phone.
    func backupNow() async throws {
        guard let api else { throw APIError.unauthorized }
        _ = try await api.data("api/v2/backups/now", method: "POST", timeout: 60)
        guard await keepPhoneBackup(force: true) else { throw APIError.badResponse }
    }

    /// Send recent daily totals: two weeks the first time, then the last three days (today's totals keep growing).
    /// At most every 30 minutes unless forced. Does nothing if Health isn't connected.
    func syncHealth(force: Bool = false) async {
        guard healthConnected, HealthBridge.isAvailable else { return }
        let last = healthLastSent
        if !force, let last, Date.now.timeIntervalSince(last) < 30 * 60 { return }
        let rows = await HealthBridge.readDays(last == nil ? 14 : 3)
        healthLastSent = .now
        guard !rows.isEmpty else { return }
        sendHealth(rows, source: "health")
        await flushQueue()
    }

    /// Made-up days for the simulator, so the Kitchen, Gym and Observatory can be checked. Never covers real readings.
    func addSampleHealth() async {
        sendHealth(HealthSample.days(), source: "sample")
        await flushQueue()
    }

    func clearSampleHealth() async {
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/health/samples", body: nil))
        await flushQueue()
    }

    private func sendHealth(_ rows: [HealthDayRow], source: String) {
        struct Body: Encodable { let days: [HealthDayRow]; let source: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/health/days", body: Self.encode(Body(days: rows, source: source))))
    }

    // MARK: Kitchen (Phase 4, slice D): every log is queued, so food can be logged with no signal

    /// A food as the ship takes it (keys spelled out: "kj_100g" can't come from a Swift name).
    nonisolated struct FoodBody: Encodable, Sendable {
        let food: FoodRecord
        enum CodingKeys: String, CodingKey {
            case name, brand, code, source
            case kj = "kj_100g", protein = "protein_100g", carbs = "carbs_100g", fat = "fat_100g"
            case servingG = "serving_g", servingLabel = "serving_label"
        }
        func encode(to encoder: Encoder) throws {
            var box = encoder.container(keyedBy: CodingKeys.self)
            try box.encode(food.name, forKey: .name); try box.encode(food.brand, forKey: .brand)
            try box.encode(food.code, forKey: .code); try box.encode(food.source, forKey: .source)
            try box.encode(food.kj100g, forKey: .kj); try box.encode(food.protein100g, forKey: .protein)
            try box.encode(food.carbs100g, forKey: .carbs); try box.encode(food.fat100g, forKey: .fat)
            try box.encodeIfPresent(food.servingG, forKey: .servingG); try box.encode(food.servingLabel, forKey: .servingLabel)
        }
    }

    private struct MealLogBody: Encodable {
        let clientId: String
        let day: String
        let meal: String
        var foodId: Int?
        var food: FoodBody?
        var grams: Double?
        var recipeId: Int?
        var portion: Double?
        var name: String?
        var kj: Double?
        var proteinG: Double?
        var carbsG: Double?
        var fatG: Double?
    }

    private func logMeal(_ body: MealLogBody) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/kitchen/log", body: Self.encode(body)))
        await flushQueue()
    }

    func logFood(_ food: FoodRecord, grams: Double, meal: String) async {
        var body = MealLogBody(clientId: UUID().uuidString, day: Observatory.todayISO(.now), meal: meal, grams: grams)
        if let id = food.id { body.foodId = id } else { body.food = FoodBody(food: food) }
        await logMeal(body)
    }

    func logSavedMeal(_ id: Int, meal: String, portion: Double = 1) async {
        await logMeal(MealLogBody(clientId: UUID().uuidString, day: Observatory.todayISO(.now), meal: meal, recipeId: id, portion: portion))
    }

    func quickAdd(name: String, kj: Double, protein: Double?, carbs: Double?, fat: Double?, meal: String) async {
        await logMeal(MealLogBody(clientId: UUID().uuidString, day: Observatory.todayISO(.now), meal: meal,
                                  name: name, kj: kj, proteinG: protein, carbsG: carbs, fatG: fat))
    }

    func removeMealEntry(_ id: Int) async {
        struct Body: Encodable { let archived: Bool }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/kitchen/log/\(id)", body: Self.encode(Body(archived: true))))
        await flushQueue()
    }

    func setFavourite(_ foodId: Int, _ on: Bool) async {
        struct Body: Encodable { let favourite: Bool }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/kitchen/foods/\(foodId)", body: Self.encode(Body(favourite: on))))
        await flushQueue()
    }

    func saveMeal(from meal: String, name: String) async {
        struct Body: Encodable { let meal: String; let name: String; let day: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/kitchen/meals",
                             body: Self.encode(Body(meal: meal, name: name, day: Observatory.todayISO(.now)))))
        await flushQueue()
    }

    func removeSavedMeal(_ id: Int) async {
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/kitchen/meals/\(id)", body: nil))
        await flushQueue()
    }

    nonisolated struct EnergyProfileBody: Encodable, Sendable {
        var heightCm: Double?
        var weightKg: Double?
        var birthYear: Int?
        var body: String
        var activity: String
        var overrideKj: Int?
        var eveningCheck: Bool
        func encode(to encoder: Encoder) throws {  // nil fields are sent as null so they can be cleared
            var box = encoder.container(keyedBy: CodingKeys.self)
            try box.encode(heightCm, forKey: .heightCm); try box.encode(weightKg, forKey: .weightKg)
            try box.encode(birthYear, forKey: .birthYear); try box.encode(body, forKey: .body)
            try box.encode(activity, forKey: .activity); try box.encode(overrideKj, forKey: .overrideKj)
            try box.encode(eveningCheck, forKey: .eveningCheck)
        }
        enum CodingKeys: String, CodingKey { case heightCm, weightKg, birthYear, body, activity, overrideKj, eveningCheck }
    }

    func setEnergyProfile(_ body: EnergyProfileBody) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/kitchen/profile", body: Self.encode(body)))
        await flushQueue()
    }

    /// Search his own foods and Open Food Facts (through the ship). Needs a connection; the sheet falls back to recent foods.
    func searchFoods(_ query: String) async throws -> FoodSearchResult {
        guard let api else { throw APIError.unauthorized }
        let encoded = query.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed.subtracting(CharacterSet(charactersIn: "&+=?"))) ?? ""
        return try await api.get("api/v2/kitchen/foods/search?q=\(encoded)")
    }

    // MARK: Kitchen slice E: meal photos, the dinner plan and the grocery list (all queued)

    /// A meal photo becomes a suggestion the Cook reads on the ship. Kept on the phone so it shows before the ship has it.
    func logMealPhoto(_ photo: Data, meal: String, clientId: String) async {
        WardrobePhotos.keepLocal(photo, clientId: clientId)
        struct Body: Encodable { let clientId: String; let photo: String; let meal: String; let day: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/kitchen/photo",
                             body: Self.encode(Body(clientId: clientId, photo: photo.base64EncodedString(), meal: meal, day: Observatory.todayISO(.now)))))
        await flushQueue()
    }

    /// Accept the Cook's guess with his portion (or his own kJ). From now on it counts.
    func acceptMealPhoto(_ id: Int, portion: Double, name: String?, kj: Double?) async {
        guard id > 0 else { return }
        struct Body: Encodable { let accept = true; let portion: Double; let name: String?; let kj: Double? }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/kitchen/log/\(id)", body: Self.encode(Body(portion: portion, name: name, kj: kj))))
        await flushQueue()
    }

    /// Plan a day's dinner from a saved meal, or clear it (nil).
    func planDinner(day: String, recipeId: Int?, serves: Double = 1) async {
        struct Body: Encodable {
            let recipeId: Int?; let serves: Double
            func encode(to encoder: Encoder) throws {  // nil clears the day, so it's sent as null
                var box = encoder.container(keyedBy: CodingKeys.self)
                try box.encode(recipeId, forKey: .recipeId); try box.encode(serves, forKey: .serves)
            }
            enum CodingKeys: String, CodingKey { case recipeId, serves }
        }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/kitchen/plan/\(day)", body: Self.encode(Body(recipeId: recipeId, serves: serves))))
        await flushQueue()
    }

    func addGrocery(name: String, amount: String) async {
        struct Body: Encodable { let clientId: String; let name: String; let amount: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/kitchen/groceries",
                             body: Self.encode(Body(clientId: UUID().uuidString, name: name, amount: amount))))
        await flushQueue()
    }

    func changeGrocery(_ id: Int, ticked: Bool? = nil, archived: Bool? = nil) async {
        guard id > 0 else { return }
        struct Body: Encodable { let ticked: Bool?; let archived: Bool? }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/kitchen/groceries/\(id)", body: Self.encode(Body(ticked: ticked, archived: archived))))
        await flushQueue()
    }

    func clearTickedGroceries() async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/kitchen/groceries/clear-ticked", body: nil))
        await flushQueue()
    }

    // MARK: Gym (Phase 4, slice F): a workout is logged on the phone and sent once, so it works with no signal

    func pickStarterPlan(place: String, days: Int) async {
        struct Body: Encodable { let place: String; let days: Int }
        enqueue(PendingWrite(method: "POST", path: "api/v2/gym/plan/starter", body: Self.encode(Body(place: place, days: days))))
        await flushQueue()
    }

    func logWorkout(_ workout: ActiveWorkout, finishedAt: Date = .now) async {
        struct SetBody: Encodable { let exercise: String; let setNo: Int; let targetReps: Int; let reps: Int; let weightKg: Double; let done: Bool }
        struct Body: Encodable {
            let clientId: String; let day: String; let dayKey: String; let name: String; let kind: String; let shortened: Bool
            let startedAt: String; let finishedAt: String; let sets: [SetBody]
        }
        let iso = ISO8601DateFormatter()
        let sets = workout.exercises.flatMap { item in
            item.sets.map { SetBody(exercise: item.name, setNo: $0.setNo, targetReps: $0.targetReps, reps: $0.reps, weightKg: $0.weightKg, done: $0.done) }
        }
        let body = Body(clientId: workout.clientId, day: Observatory.todayISO(workout.startedAt), dayKey: workout.dayKey, name: workout.name,
                        kind: workout.kind, shortened: workout.shortened, startedAt: iso.string(from: workout.startedAt),
                        finishedAt: iso.string(from: finishedAt), sets: sets)
        enqueue(PendingWrite(method: "POST", path: "api/v2/gym/workouts", body: Self.encode(body)))
        await flushQueue()
    }

    func skipWorkout(dayKey: String) async {
        struct Body: Encodable { let clientId: String; let dayKey: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/gym/skip", body: Self.encode(Body(clientId: UUID().uuidString, dayKey: dayKey))))
        await flushQueue()
    }

    func removeWorkout(_ id: Int) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/gym/workouts/\(id)", body: nil))
        await flushQueue()
    }

    // MARK: Gym: the plan editor (his own edits act straight away; the old version is kept on the ship)

    func editPlan(_ draft: PlanDraft) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/gym/plan", body: Self.encode(draft)))
        await flushQueue()
    }

    func savePlace(_ place: GymPlaceRecord) async {
        struct Body: Encodable { let key: String; let name: String; let kind: String; let equipment: [String] }
        let body = Body(key: place.key, name: place.name, kind: place.kind, equipment: place.equipment)
        enqueue(PendingWrite(method: "PUT", path: "api/v2/gym/places", body: Self.encode(body)))
        await flushQueue()
    }

    func removePlace(_ key: String) async {
        let path = key.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? key
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/gym/places/\(path)", body: nil))
        await flushQueue()
    }

    /// Train somewhere else today only; nil goes back to the plan.
    func trainToday(at key: String?) async {
        struct Body: Encodable { let place: String? }
        enqueue(PendingWrite(method: "POST", path: "api/v2/gym/today", body: Self.encode(Body(place: key))))
        await flushQueue()
    }

    // MARK: Quarters (Phase 5): life admin

    func saveAdmin(_ row: AdminRecord) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/quarters/admin", body: Self.encode(row.body)))
        await flushQueue()
    }

    func adminDone(_ key: String) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/admin/\(key)/done", body: nil))
        await flushQueue()
    }

    func removeAdmin(_ key: String) async {
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/quarters/admin/\(key)", body: nil))
        await flushQueue()
    }

    // MARK: Quarters (Phase 5, slice B): the home

    /// Add or change a home job, project, wish or warranty: the whole record, matched on the ship by its client id.
    func saveQuarters<Record: Encodable>(_ kind: String, _ record: Record) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/quarters/\(kind)", body: Self.encode(record)))
        await flushQueue()
    }

    func removeQuarters(_ kind: String, _ key: String) async {
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/quarters/\(kind)/\(key)", body: nil))
        await flushQueue()
    }

    func homeJobDone(_ key: String) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/jobs/\(key)/done", body: nil))
        await flushQueue()
    }

    func saveForWish(_ key: String) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/wishes/\(key)/goal", body: nil))
        await flushQueue()
    }

    func addShopping(_ line: ShoppingLine) async {
        struct Body: Encodable { let clientId: String; let name: String; let amount: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/shopping",
                             body: Self.encode(Body(clientId: line.clientId, name: line.name, amount: line.amount))))
        await flushQueue()
    }

    func changeShopping(_ key: String, ticked: Bool? = nil, archived: Bool? = nil) async {
        struct Body: Encodable { let ticked: Bool?; let archived: Bool? }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/quarters/shopping/\(key)", body: Self.encode(Body(ticked: ticked, archived: archived))))
        await flushQueue()
    }

    func clearTickedShopping() async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/shopping/clear-ticked", body: nil))
        await flushQueue()
    }

    // MARK: Quarters (Phase 5, slice C): family and friends

    /// "In touch today", "sorted for this year" or "it happened": `kind` is people, dates or gatherings.
    /// Book a date night (`day` and `idea` optional), log one ("we had one"), or plan her a break day.
    func bookDateNight(day: String?, idea: String?, done: Bool = false) async {
        struct Body: Encodable { let day: String?; let idea: String?; let done: Bool }
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/partner/date-night", body: Self.encode(Body(day: day, idea: idea, done: done))))
        await flushQueue()
    }

    func planBreakDay() async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/partner/break-day", body: Self.encode([String: String]())))
        await flushQueue()
    }

    /// A routine from a child's card in the Quarters: an ordinary routine that belongs to them.
    func addKidRoutine(_ routine: HabitEdit, child: String) async {
        struct Body: Encodable {
            let title: String?; let cadence: String?; let timeSegment: String?; let steps: [RoutineStep]?; let clientId: String; let child: String
        }
        let body = Body(title: routine.title, cadence: routine.cadence, timeSegment: routine.timeSegment, steps: routine.steps,
                        clientId: UUID().uuidString, child: child)
        enqueue(PendingWrite(method: "POST", path: "api/v2/routines", body: Self.encode(body)))
        await flushQueue()
    }

    /// "We did it" on an activity idea: it goes to the back of the queue.
    func ideaUsed(_ key: String) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/ideas/\(key)/used", body: nil))
        await flushQueue()
    }

    /// Tick a trip booking or something packed. Sends the state, so a retry can't flip it back.
    func tickTripItem(_ key: String, done: Bool) async {
        struct Body: Encodable { let done: Bool }
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/tripitems/\(key)/tick", body: Self.encode(Body(done: done))))
        await flushQueue()
    }

    /// A trip action: "goal" (a Vault savings goal), "pack-usual" or "save-usual".
    func tripAction(_ key: String, _ action: String) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/trips/\(key)/\(action)", body: nil))
        await flushQueue()
    }

    func packOutfit(_ key: String, itemIds: [Int]) async {
        struct Body: Encodable { let itemIds: [Int] }
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/trips/\(key)/pack-outfit", body: Self.encode(Body(itemIds: itemIds))))
        await flushQueue()
    }

    func quartersTick(_ kind: String, _ key: String) async {
        let action = kind == "people" ? "in-touch" : "done"
        enqueue(PendingWrite(method: "POST", path: "api/v2/quarters/\(kind)/\(key)/\(action)", body: nil))
        await flushQueue()
    }

    // MARK: Rec Room (Phase 5, slice G)

    /// Add or change something on the list (the whole record, matched on the ship by its client id).
    func saveRec(_ row: RecItem) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/rec/items", body: Self.encode(row)))
        await flushQueue()
    }

    func finishRec(_ key: String, rating: Int?) async {
        struct Body: Encodable { let rating: Int? }
        enqueue(PendingWrite(method: "POST", path: "api/v2/rec/items/\(key)/finish", body: Self.encode(Body(rating: rating))))
        await flushQueue()
    }

    func removeRec(_ key: String) async {
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/rec/items/\(key)", body: nil))
        await flushQueue()
    }

    /// "Check now" on the release tracker (only with Marcus's own TMDB/RAWG keys on the ship).
    func checkReleases() async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/rec/releases/check", body: nil))
        await flushQueue()
    }

    /// "Add to list" or "Not for me" on something the release tracker found.
    func releaseAction(_ id: Int, _ action: String) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/rec/releases/\(id)/\(action)", body: nil))
        await flushQueue()
    }

    // MARK: Library (Phase 5, slice H)

    /// Add or change a skill, step, practice entry or learning item: `kind` is skills, steps, practice or learning.
    func saveLibrary<Record: Encodable>(_ kind: String, _ record: Record) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/library/\(kind)", body: Self.encode(record)))
        await flushQueue()
    }

    func removeLibrary(_ kind: String, _ key: String) async {
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/library/\(kind)/\(key)", body: nil))
        await flushQueue()
    }

    /// Tick a checklist step. Sends the state, so a retry can't flip it back.
    func tickStep(_ key: String, done: Bool) async {
        struct Body: Encodable { let done: Bool }
        enqueue(PendingWrite(method: "POST", path: "api/v2/library/steps/\(key)/tick", body: Self.encode(Body(done: done))))
        await flushQueue()
    }

    /// "ask-iris" (she writes the level checklist; it arrives as a card in her chat) or "find-time" (a practice ghost block).
    func skillAction(_ key: String, _ action: String) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/library/skills/\(key)/\(action)", body: nil))
        await flushQueue()
    }

    // MARK: Rewards (Phase 5, slice I)

    func rewardsSeen() async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/rewards/seen", body: nil))
        await flushQueue()
    }

    /// Put a decoration in a room ("" puts it away). Sends the room, so a retry lands the same.
    func placeDecor(_ key: String, room: String) async {
        struct Body: Encodable { let room: String }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/rewards/decor/\(key)", body: Self.encode(Body(room: room))))
        await flushQueue()
    }

    func setTreats(_ on: Bool) async {
        struct Body: Encodable { let on: Bool }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/rewards/treats-on", body: Self.encode(Body(on: on))))
        await flushQueue()
    }

    func saveTreat(_ body: TreatBody) async {
        enqueue(PendingWrite(method: "PUT", path: "api/v2/rewards/treats", body: Self.encode(body)))
        await flushQueue()
    }

    func removeTreat(_ key: String) async {
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/rewards/treats/\(key)", body: nil))
        await flushQueue()
    }

    // MARK: Gym (Phase 4, slice G): the build tracker

    func addMeasure(kind: String, value: Double, day: String, clientId: String = UUID().uuidString) async {
        struct Body: Encodable { let clientId: String; let kind: String; let value: Double; let day: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/gym/measures", body: Self.encode(Body(clientId: clientId, kind: kind, value: value, day: day))))
        await flushQueue()
    }

    func removeMeasure(_ id: Int) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/gym/measures/\(id)", body: nil))
        await flushQueue()
    }

    func setBody(heightCm: Double, body: String) async {
        struct Body: Encodable { let heightCm: Double; let body: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/gym/body", body: Self.encode(Body(heightCm: heightCm, body: body))))
        await flushQueue()
    }

    func addHealthGoal() async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/gym/goal", body: nil))
        await flushQueue()
    }

    // MARK: Observatory slice B: the captain's log, wins, the week, rest and wind-down (all queued)

    func addLogEntry(_ text: String) async {
        struct Body: Encodable { let text: String; let clientId: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/observatory/log", body: Self.encode(Body(text: text, clientId: UUID().uuidString))))
        await flushQueue()
    }

    func editLogEntry(_ id: Int, text: String? = nil, archived: Bool? = nil) async {
        struct Body: Encodable { let text: String?; let archived: Bool? }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/observatory/log/\(id)", body: Self.encode(Body(text: text, archived: archived))))
        await flushQueue()
    }

    func hideLogPrompt() async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/observatory/log/prompt/hide", body: nil))
        await flushQueue()
    }

    func addWin(_ title: String) async {
        struct Body: Encodable { let title: String; let clientId: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/observatory/wins", body: Self.encode(Body(title: title, clientId: UUID().uuidString))))
        await flushQueue()
    }

    func removeWin(_ id: Int) async {
        enqueue(PendingWrite(method: "DELETE", path: "api/v2/observatory/wins/\(id)", body: nil))
        await flushQueue()
    }

    /// Marcus's own tap, so it happens straight away (no approval card).
    func moveMission(_ taskId: Int, to day: String) async {
        struct Body: Encodable { let taskId: Int; let to: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/observatory/load/move", body: Self.encode(Body(taskId: taskId, to: day))))
        await flushQueue()
    }

    /// An evening off or a rest day, as a ghost block he confirms.
    func planRest(on day: String, kind: String) async {
        struct Body: Encodable { let day: String; let kind: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/observatory/rest", body: Self.encode(Body(day: day, kind: kind))))
        await flushQueue()
    }

    /// The wind-down time ("21:30", or "" for off), and optionally set up the wind-down routine.
    func setWindDown(time: String?, createRoutine: Bool = false) async {
        struct Body: Encodable { let time: String?; let createRoutine: Bool }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/observatory/winddown", body: Self.encode(Body(time: time, createRoutine: createRoutine))))
        await flushQueue()
    }

    // MARK: Wardrobe (Phase 3, slice A): the closet, all queued so it works offline

    /// Add a piece. Its photo rides in the same write, and is kept on the phone so it shows before the ship has it.
    func addWardrobeItem(_ item: NewWardrobeItem, photo: Data?) async {
        if let photo { WardrobePhotos.keepLocal(photo, clientId: item.clientId) }
        enqueue(PendingWrite(method: "POST", path: "api/v2/wardrobe/items", body: Self.encode(item)))
        await flushQueue()
    }

    /// Change tags, mark it in the wash, lent, needing repair or ready again, or remove (hide) it.
    func editWardrobeItem(_ id: Int, _ edit: WardrobeItemEdit) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/wardrobe/items/\(id)", body: Self.encode(edit)))
        await flushQueue()
    }

    func replaceWardrobePhoto(_ id: Int, clientId: String, photo: Data) async {
        guard id > 0 else { return }
        WardrobePhotos.keepLocal(photo, clientId: clientId)
        struct Body: Encodable { let photo: String }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/wardrobe/items/\(id)/photo", body: Self.encode(Body(photo: photo.base64EncodedString()))))
        await flushQueue()
    }

    /// Marcus changes one of the outfit engine's style rules himself (no approval: he's the captain).
    func setStyleRule(_ key: String, _ value: StyleValue) async {
        struct Body: Encodable { let value: StyleValue }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/wardrobe/style/rules/\(key)", body: Self.encode(Body(value: value))))
        await flushQueue()
    }

    /// Tag events with this title, or a whole calendar, casual … formal ("" clears it).
    func setDressLevel(title: String = "", calendar: String = "", level: String) async {
        struct Body: Encodable { let title: String; let calendarName: String; let level: String }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/wardrobe/style/dress", body: Self.encode(Body(title: title, calendarName: calendar, level: level))))
        await flushQueue()
    }

    /// "Wearing this": logged once even if the queue resends it.
    func wear(_ itemIds: [Int], date: String?, source: String, outfitId: Int? = nil) async {
        struct Body: Encodable { let itemIds: [Int]; let date: String?; let source: String; let outfitId: Int?; let clientId: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/wardrobe/wear",
                             body: Self.encode(Body(itemIds: itemIds, date: date, source: source, outfitId: outfitId, clientId: UUID().uuidString))))
        await flushQueue()
    }

    func saveOutfit(name: String, itemIds: [Int]) async {
        struct Body: Encodable { let name: String; let itemIds: [Int]; let clientId: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/wardrobe/outfits", body: Self.encode(Body(name: name, itemIds: itemIds, clientId: UUID().uuidString))))
        await flushQueue()
    }

    /// Rename a saved outfit, or remove it (hidden, never deleted).
    func changeOutfit(_ id: Int, name: String? = nil, archived: Bool? = nil) async {
        guard id > 0 else { return }
        struct Body: Encodable { let name: String?; let archived: Bool? }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/wardrobe/outfits/\(id)", body: Self.encode(Body(name: name, archived: archived))))
        await flushQueue()
    }

    /// The customiser's check needs the ship, so it isn't queued; offline the phone just says it can't check.
    func checkOutfit(_ itemIds: [Int], date: String?) async throws -> OutfitCheck {
        guard let api else { throw APIError.unauthorized }
        struct Body: Encodable { let itemIds: [Int]; let date: String? }
        return try APIClient.decoder.decode(OutfitCheck.self, from: try await api.data("api/v2/wardrobe/outfit/check", method: "POST",
                                                                                           body: Body(itemIds: itemIds, date: date), timeout: 6))
    }

    func addWish(name: String, link: String, note: String, gapKey: String = "") async {
        struct Body: Encodable { let name: String; let link: String; let note: String; let gapKey: String; let clientId: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/wardrobe/wishlist",
                             body: Self.encode(Body(name: name, link: link, note: note, gapKey: gapKey, clientId: UUID().uuidString))))
        await flushQueue()
    }

    /// Edit a wish, or mark it got or removed (kept on the ship, just off the list).
    func changeWish(_ id: Int, name: String? = nil, link: String? = nil, note: String? = nil, status: String? = nil) async {
        guard id > 0 else { return }
        struct Body: Encodable { let name: String?; let link: String?; let note: String?; let status: String? }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/wardrobe/wishlist/\(id)", body: Self.encode(Body(name: name, link: link, note: note, status: status))))
        await flushQueue()
    }

    /// "Not now" on a gap: quiet for six months.
    func hideGap(_ key: String) async {
        let safe = key.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed.subtracting(CharacterSet(charactersIn: "/"))) ?? key
        enqueue(PendingWrite(method: "POST", path: "api/v2/wardrobe/gaps/\(safe)/hide", body: nil))
        await flushQueue()
    }

    // MARK: Shuttle (Phase 2, slice A): the pipeline, all safe to queue offline

    func addOpportunity(_ new: NewOpportunity) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/shuttle/opportunities", body: Self.encode(new)))
        await flushQueue()
    }

    /// Put an opportunity in an open stage: found, shortlisted, drafting, sent or follow_up.
    func moveOpportunity(_ id: Int, to stage: String) async {
        guard id > 0 else { return }
        struct Body: Encodable { let to: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/shuttle/opportunities/\(id)/move", body: Self.encode(Body(to: stage))))
        await flushQueue()
    }

    /// Won (with what it paid, if known) or lost (rejected, no reply, withdrawn).
    func opportunityOutcome(_ id: Int, _ outcome: String, valueCents: Int? = nil, note: String = "") async {
        guard id > 0 else { return }
        struct Body: Encodable { let outcome: String; let valueCents: Int?; let note: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/shuttle/opportunities/\(id)/outcome",
                             body: Self.encode(Body(outcome: outcome, valueCents: valueCents, note: note))))
        await flushQueue()
    }

    /// Set aside, optionally until a date when it comes back to Found.
    func parkOpportunity(_ id: Int, until revisitOn: String?, reason: String = "") async {
        guard id > 0 else { return }
        struct Body: Encodable { let revisitOn: String?; let reason: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/shuttle/opportunities/\(id)/park",
                             body: Self.encode(Body(revisitOn: revisitOn, reason: reason))))
        await flushQueue()
    }

    func reopenOpportunity(_ id: Int) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "POST", path: "api/v2/shuttle/opportunities/\(id)/reopen"))
        await flushQueue()
    }

    /// Read a public link and suggest the details. Needs the ship (and the AI, within its caps), so it isn't queued.
    func extractOpportunity(from url: String) async throws -> ExtractedOpportunity {
        guard let api else { throw APIError.unauthorized }
        struct Body: Encodable { let sourceUrl: String }
        let data = try await api.data("api/v2/shuttle/extract", method: "POST", rawBody: Self.encode(Body(sourceUrl: url)), timeout: 60)
        return try APIClient.decoder.decode(ExtractedOpportunity.self, from: data)
    }

    // MARK: Contacts (Phase 2, slice B): all safe to queue offline

    func addContact(_ new: NewContact) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/contacts", body: Self.encode(new)))
        await flushQueue()
    }

    func editContact(_ id: Int, _ change: ContactEdit) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/contacts/\(id)", body: Self.encode(change)))
        await flushQueue()
    }

    /// "Contacted today": the time is the phone's, so a late sync still records the right day.
    func markContacted(_ id: Int, at date: Date = .now) async {
        guard id > 0 else { return }
        struct Body: Encodable { let at: String }
        enqueue(PendingWrite(method: "POST", path: "api/v2/contacts/\(id)/contacted",
                             body: Self.encode(Body(at: date.formatted(.iso8601)))))
        await flushQueue()
    }

    /// Who an opportunity is with; nil unlinks.
    func linkContact(_ contactId: Int?, to opportunityId: Int) async {
        guard opportunityId > 0, (contactId ?? 1) > 0 else { return }
        struct Body: Encodable { let contactId: Int? }
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        encoder.outputFormatting = []
        // Encode an explicit null when unlinking.
        let body = contactId.map { try? encoder.encode(Body(contactId: $0)) } ?? Data(#"{"contact_id":null}"#.utf8)
        enqueue(PendingWrite(method: "PUT", path: "api/v2/shuttle/opportunities/\(opportunityId)/contact", body: body))
        await flushQueue()
    }

    // MARK: Drafts and the bio library (Phase 2, slice C)

    /// The crew writes a pitch or cover letter. Needs the ship and the AI (within its caps), so it isn't queued.
    func writeDraft(_ id: Int, kind: DraftKind) async throws -> OpportunityDetail {
        guard let api, id > 0 else { throw APIError.unauthorized }
        struct Body: Encodable { let kind: String }
        let data = try await api.data("api/v2/shuttle/opportunities/\(id)/draft", method: "POST",
                                      rawBody: Self.encode(Body(kind: kind.rawValue)), timeout: 90)
        return try APIClient.decoder.decode(OpportunityDetail.self, from: data)
    }

    /// Marcus's own edits to a draft. Queued, so it works offline.
    func saveDraft(_ id: Int, kind: DraftKind, text: String) async {
        guard id > 0 else { return }
        struct Body: Encodable { let kind: String; let text: String }
        enqueue(PendingWrite(method: "PUT", path: "api/v2/shuttle/opportunities/\(id)/draft", body: Self.encode(Body(kind: kind.rawValue, text: text))))
        await flushQueue()
    }

    func editBio(_ change: BioChange) async {
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/bio", body: Self.encode(change)))
        await flushQueue()
    }

    func addCredit(_ new: NewCredit) async {
        enqueue(PendingWrite(method: "POST", path: "api/v2/bio/credits", body: Self.encode(new)))
        await flushQueue()
    }

    func editCredit(_ id: Int, _ edited: NewCredit) async {
        guard id > 0 else { return }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/bio/credits/\(id)", body: Self.encode(edited)))
        await flushQueue()
    }

    func useCreditInPitches(_ id: Int, _ use: Bool) async {
        guard id > 0 else { return }
        struct Body: Encodable { let useInPitches: Bool }
        enqueue(PendingWrite(method: "PATCH", path: "api/v2/bio/credits/\(id)", body: Self.encode(Body(useInPitches: use))))
        await flushQueue()
    }

    private struct Order: Encodable { let ids: [Int] }
    private struct NewStep: Encodable { let title: String; let clientId: String }

    private func enqueue(_ write: PendingWrite) {
        context.insert(write)
        try? context.save()
        refreshPendingState()
    }

    func flushQueue() async {
        guard !isFlushing, let api else { return }
        isFlushing = true
        defer { isFlushing = false; refreshPendingState() }
        let descriptor = FetchDescriptor<PendingWrite>(sortBy: [SortDescriptor(\.createdAt)])
        // Writes queued while this flush is sending (a second quick tap) go out in the same flush, not on the next one.
        var tried = Set<PersistentIdentifier>()
        while true {
            let batch = ((try? context.fetch(descriptor)) ?? []).filter { !tried.contains($0.persistentModelID) }
            if batch.isEmpty { return }
            for write in batch {
                tried.insert(write.persistentModelID)
                do {
                    // A crew reply can take a while (Claude), and a clothes photo a moment; everything else should be quick.
                    let timeout: TimeInterval = write.path.hasPrefix("api/v2/chat/") ? 120 : write.path.hasPrefix("api/v2/wardrobe/") ? 60 : 12
                    _ = try await api.data(write.path, method: write.method, rawBody: write.body, timeout: timeout)
                    context.delete(write)
                    try? context.save()
                    isOffline = false
                    noteAnswered()
                } catch APIError.unreachable {
                    isOffline = true
                    return  // keep it, and everything after it, for later
                } catch APIError.unauthorized {
                    unpair()
                    return
                } catch {
                    // The server refused it (e.g. the mission was deleted on the web): drop it rather than retry forever.
                    if let error = error as? APIError, case .server = error { refusal = error.message }
                    context.delete(write)
                    try? context.save()
                }
            }
        }
    }

    private func refreshPendingState() {
        let writes = (try? context.fetch(FetchDescriptor<PendingWrite>())) ?? []
        pendingWrites = writes.count
        pendingMissionIds = Set(writes.compactMap(\.missionId))
    }
}
