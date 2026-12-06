import SwiftUI

/// Pushed onto the navigation stack as "project:<id>".
enum ProjectRoute {
    static func value(for id: Int) -> String { "project:\(id)" }
    static func id(from value: String) -> Int? { value.hasPrefix("project:") ? Int(value.dropFirst(8)) : nil }
}

/// One project in full: progress, deadline, key info, next actions, and its missions with their steps.
/// Every change shows at once and is queued, so it all works on the train with no signal.
struct ProjectDetailView: View {
    @Environment(AppModel.self) private var app
    let id: Int
    @State private var loader: ScreenLoader<ProjectDetail>
    @State private var expanded: Set<Int> = []
    @State private var newMission = ""
    @State private var newSteps: [Int: String] = [:]
    @State private var editing: MissionDetail?
    @State private var reordering = false
    @State private var flagging: NewIdea?
    @State private var editingPay: PayDraft?
    @State private var editingMissionPay: (MissionDetail, PayDraft)?
    @State private var addingHours: (title: String, taskId: Int?)?
    @State private var addingMilestone = false
    @FocusState private var missionFieldFocused: Bool

    init(id: Int) {
        self.id = id
        _loader = State(initialValue: ScreenLoader(key: "project.\(id)", path: "api/v2/projects/\(id)"))
    }

    var body: some View {
        Group {
            if reordering, let project = loader.value {
                MissionOrderList(missions: project.missions) { ids in
                    change { $0.reorderMissions(ids) }
                    Task { await app.orderMissions(in: id, ids); await settle() }
                }
            } else {
                ScrollView {
                    VStack(alignment: .leading, spacing: Theme.Space.m) {
                        OfflineBanner()
                        if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                        if let project = loader.value {
                            content(project)
                        } else if let message = loader.errorMessage {
                            Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                        } else {
                            ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                        }
                        UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
                    }
                    .padding(Theme.Space.m)
                }
                .refreshable { await loader.refresh(using: app) }
            }
        }
        .background(Theme.Palette.background.ignoresSafeArea())
        .navigationTitle(loader.value?.title ?? "Project")
        .toolbarTitleDisplayMode(.inline)
        .toolbar {
            if let project = loader.value, id > 0 {
                Button("Post-worthy", systemImage: "megaphone") { flagging = NewIdea(title: project.title, origin: "project:\(id)") }
            }
            if (loader.value?.missions.count ?? 0) > 1 {
                Button(reordering ? "Done" : "Reorder") { withAnimation { reordering.toggle() } }
            }
        }
        .sheet(isPresented: Binding(get: { flagging != nil }, set: { if !$0 { flagging = nil } })) {
            if let flagging { IdeaSheet(start: flagging) { idea in Task { await app.addIdea(idea) } } }
        }
        .sheet(item: $editing) { mission in
            MissionEditSheet(mission: mission) { edit, steps in save(mission, edit: edit, steps: steps) }
                .presentationDetents([.medium, .large])
        }
        .sheet(item: $editingPay) { draft in
            PaySheet(draft: draft, streams: loader.value?.pay?.streams ?? []) { saved in
                change { $0.pay?.kind = saved.kind; $0.pay?.rateCents = saved.body.rateCents; $0.pay?.feeCents = saved.body.feeCents
                         $0.pay?.streamId = saved.body.streamId }
                Task { await app.setPay(projectId: id, saved.body); await settle() }
            }
        }
        .sheet(isPresented: Binding(get: { editingMissionPay != nil }, set: { if !$0 { editingMissionPay = nil } })) {
            if let pair = editingMissionPay {
                PaySheet(draft: pair.1, streams: loader.value?.pay?.streams ?? [], forMission: true) { saved in
                    Task { await app.setPay(missionId: pair.0.id, saved.body); await settle() }
                }
            }
        }
        .sheet(isPresented: Binding(get: { addingHours != nil }, set: { if !$0 { addingHours = nil } })) {
            if let target = addingHours {
                AddHoursSheet(title: target.title) { minutes, day in
                    Task { await app.addHours(NewHours(projectId: id, taskId: target.taskId, minutes: minutes, workedOn: day)); await settle() }
                }
            }
        }
        .sheet(isPresented: $addingMilestone) {
            MilestoneSheet { milestone in Task { await app.addMilestone(projectId: id, milestone); await settle() } }
        }
        .task { await loader.load(using: app) }
    }

    private var tint: Color { TrackColour.of(loader.value?.track ?? "creative") }

    // MARK: Sections

    @ViewBuilder private func content(_ project: ProjectDetail) -> some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            HStack(alignment: .firstTextBaseline) {
                Text(project.title).font(Theme.Font.title)
                Spacer()
                if project.questType == "main" { Text("MAIN").font(Theme.Font.badge).foregroundStyle(tint) }
            }
            ProgressView(value: Double(project.shownProgress), total: 100).tint(tint)
            Text(summary(project)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            if let description = project.description, !description.isEmpty {
                Text(description).font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary).lineLimit(4)
            }
        }
        if !project.keyInfo.isEmpty {
            Card {
                SectionTitle(text: "Key info")
                ForEach(project.keyInfo, id: \.self) { row in
                    HStack {
                        Text(row.label).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                        Spacer()
                        Text(row.value).font(Theme.Font.body)
                    }
                }
            }
        }
        TimerBar { Task { await settle() } }
        if let pay = project.pay, id > 0 { payCard(project, pay) }
        if !project.nextActions.isEmpty {
            Card {
                SectionTitle(text: "Next up")
                ForEach(project.nextActions, id: \.self) { action in
                    HStack(alignment: .top, spacing: Theme.Space.s) {
                        Image(systemName: "arrow.right.circle.fill").foregroundStyle(tint)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(action.title).font(Theme.Font.bodyStrong)
                            let detail = [action.mission, action.dueDate.map { "due \(ProjectDates.short($0))" } ?? ""].filter { !$0.isEmpty }
                            if !detail.isEmpty {
                                Text(detail.joined(separator: " · ")).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                            }
                        }
                    }
                }
            }
        }
        Card {
            SectionTitle(text: "Missions")
            if project.missions.isEmpty {
                Text("No missions yet. Add the first one below.").foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(project.missions) { mission in missionRow(mission) }
            HStack(spacing: Theme.Space.s) {
                Image(systemName: "plus.circle.fill").foregroundStyle(tint)
                TextField("Add a mission", text: $newMission)
                    .focused($missionFieldFocused)
                    .submitLabel(.done)
                    .onSubmit(addMission)
            }
            .padding(.top, Theme.Space.xs)
        }
    }

    @ViewBuilder private func missionRow(_ mission: MissionDetail) -> some View {
        let open = expanded.contains(mission.id)
        VStack(alignment: .leading, spacing: Theme.Space.s) {
            HStack(alignment: .top, spacing: Theme.Space.m) {
                TickButton(done: mission.isDone, label: mission.title) { tickMission(mission) }
                    .disabled(mission.isLocal)
                Button {
                    withAnimation(.snappy) { if open { expanded.remove(mission.id) } else { expanded.insert(mission.id) } }
                } label: {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(mission.title).font(Theme.Font.body).strikethrough(mission.isDone)
                            .foregroundStyle(mission.isDone ? Theme.Palette.textFaint : Theme.Palette.textPrimary)
                            .multilineTextAlignment(.leading)
                        let detail = missionDetail(mission)
                        if !detail.isEmpty {
                            Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                Image(systemName: "chevron.down").font(.system(size: 12, weight: .bold))
                    .foregroundStyle(Theme.Palette.textFaint).rotationEffect(.degrees(open ? 0 : -90))
                    .padding(.top, 6)
            }
            if open {
                VStack(alignment: .leading, spacing: Theme.Space.s) {
                    ForEach(mission.steps) { step in
                        HStack(spacing: Theme.Space.s) {
                            TickButton(done: step.done, label: step.title, size: 20) { tickStep(step, in: mission) }
                                .disabled(step.isLocal)
                            Text(step.title).font(Theme.Font.body).strikethrough(step.done)
                                .foregroundStyle(step.done ? Theme.Palette.textFaint : Theme.Palette.textPrimary)
                        }
                    }
                    if mission.isLocal {
                        Text("Steps can be added once this mission reaches the ship.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                    } else {
                        HStack(spacing: Theme.Space.s) {
                            Image(systemName: "plus").font(.system(size: 13, weight: .bold)).foregroundStyle(tint).frame(width: 20)
                            TextField("Add a step", text: Binding(get: { newSteps[mission.id, default: ""] }, set: { newSteps[mission.id] = $0 }))
                                .submitLabel(.done)
                                .onSubmit { addStep(to: mission) }
                        }
                        HStack(spacing: Theme.Space.m) {
                            Button("Edit mission") { editing = mission }
                            if timed(mission) {
                                if app.runningTimer?.taskId != mission.id {
                                    Button("Start timer", systemImage: "play.fill") { startTimer(mission) }
                                }
                                Button("Add hours", systemImage: "plus") { addingHours = (mission.title, mission.id) }
                            }
                        }
                        .font(Theme.Font.caption).foregroundStyle(tint)
                    }
                }
                .padding(.leading, 42)
                .transition(.opacity.combined(with: .move(edge: .top)))
            }
        }
        .padding(.vertical, Theme.Space.xs)
        .contextMenu {
            if !mission.isLocal {
                Button("Edit mission", systemImage: "pencil") { editing = mission }
                Button("Post-worthy", systemImage: "megaphone") { flagging = NewIdea(title: mission.title, origin: "mission:\(mission.id)") }
                if let pay = loader.value?.pay {
                    let own = pay.forMission(mission.id)
                    Button("How it's paid", systemImage: "dollarsign.circle") {
                        editingMissionPay = (mission, own?.own == true ? PayDraft(kind: own?.kind ?? "", rateCents: own?.rateCents, feeCents: own?.feeCents)
                                                                       : PayDraft())
                    }
                }
            }
        }
    }

    // MARK: Pay (slice G)

    private func timed(_ mission: MissionDetail) -> Bool {
        !mission.isLocal && !mission.isDone && loader.value?.pay?.forMission(mission.id)?.kind == "hourly"
    }

    private func startTimer(_ mission: MissionDetail) {
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        Task { await app.startTimer(projectId: id, taskId: mission.id, title: mission.title) }
    }

    @ViewBuilder private func payCard(_ project: ProjectDetail, _ pay: ProjectPay) -> some View {
        Card {
            HStack {
                SectionTitle(text: "How it's paid")
                Spacer()
                Button(pay.kind.isEmpty ? "Set it" : "Change") {
                    editingPay = PayDraft(kind: pay.kind, rateCents: pay.rateCents, feeCents: pay.feeCents, streamId: pay.streamId)
                }
                .font(Theme.Font.caption).foregroundStyle(tint).buttonStyle(.plain)
            }
            Text(PaidWork.summary(kind: pay.kind, rateCents: pay.rateCents, feeCents: pay.feeCents, stream: pay.stream))
                .font(Theme.Font.bodyStrong)
            if !pay.kind.isEmpty && pay.streamId == nil {
                Text("Choose which income stream it pays into, so it can be invoiced.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
            }
            if pay.kind == "hourly" {
                HStack(spacing: Theme.Space.m) {
                    if !(app.runningTimer?.projectId == id && app.runningTimer?.taskId == nil) {  // the timer bar above stops it
                        Button {
                            UIImpactFeedbackGenerator(style: .medium).impactOccurred()
                            Task { await app.startTimer(projectId: id, taskId: nil, title: project.title) }
                        } label: { Label("Start timer", systemImage: "play.fill") }
                        .buttonStyle(.borderedProminent).tint(tint).foregroundStyle(Theme.Palette.background)
                    }
                    Button { addingHours = (project.title, nil) } label: { Label("Add hours", systemImage: "plus") }
                        .buttonStyle(.bordered).tint(tint)
                }
                if pay.loggedMinutes > 0 {
                    Text("\(PaidWork.hours(pay.loggedMinutes)) logged" + (pay.unbilledMinutes > 0 ? " · \(PaidWork.hours(pay.unbilledMinutes)) unbilled, \(Vault.money(pay.unbilledCents))" : ""))
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
                if pay.unbilledCents > 0 {
                    Button("Make invoice draft", systemImage: "doc.badge.plus") {
                        change { $0.pay?.unbilledMinutes = 0; $0.pay?.unbilledCents = 0 }
                        Task { await app.billHours(projectId: id); await settle() }
                    }
                    .font(Theme.Font.caption).foregroundStyle(tint).disabled(pay.streamId == nil)
                }
            }
            if let commission = pay.commission {
                if let fee = commission.feeCents, fee > 0 {
                    ProgressView(value: Double(min(commission.paidCents, fee)), total: Double(fee)).tint(Theme.Palette.success)
                    Text("\(Vault.money(commission.paidCents)) of \(Vault.money(fee)) paid").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
                ForEach(commission.milestones) { invoice in
                    HStack {
                        Image(systemName: Vault.stateSymbol(invoice.state)).foregroundStyle(invoice.state == "paid" ? Theme.Palette.success : tint)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(invoice.title).font(Theme.Font.body)
                            Text(Vault.when(invoice, today: NavCalendar.key(.now))).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                        }
                        Spacer()
                        Text(Vault.money(invoice.amountCents)).font(Theme.Font.bodyStrong)
                    }
                }
                Button("Add a milestone", systemImage: "plus") { addingMilestone = true }
                    .font(Theme.Font.caption).foregroundStyle(tint).disabled(pay.streamId == nil)
                if !commission.milestones.isEmpty {
                    NavigationLink(value: "vault") { Text("Send or mark them paid in the Vault") }
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                }
            }
        }
    }

    private func summary(_ project: ProjectDetail) -> String {
        var parts = ["\(project.missionsDone) of \(project.missionsDone + project.missionsOpen) missions done"]
        if let deadline = project.deadline { parts.append(ProjectDates.deadline(deadline)) }
        return parts.joined(separator: " · ")
    }

    private func missionDetail(_ mission: MissionDetail) -> String {
        var parts: [String] = []
        if !mission.steps.isEmpty { parts.append("\(mission.steps.filter(\.done).count)/\(mission.steps.count) steps") }
        if let due = mission.dueDate { parts.append("due \(ProjectDates.short(due))") }
        if mission.status == "in_progress" { parts.append("under way") }
        if mission.status == "blocked" { parts.append("blocked") }
        if mission.isLocal { parts.append("waiting to sync") }
        return parts.joined(separator: " · ")
    }

    // MARK: Changes: shown now, saved to the cache, queued for the ship

    private func change(_ edit: (inout ProjectDetail) -> Void) {
        loader.update(edit)
        if let value = loader.value, let body = ProjectDetail.cacheBody(value) { app.store(loader.key, body: body) }
    }

    /// Once the queue is empty the ship's copy is the truth (real ids, server-side effects); while offline, keep ours.
    private func settle() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    private func addMission() {
        let title = newMission.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !title.isEmpty else { return }
        newMission = ""
        missionFieldFocused = true
        change { $0.appendMission(MissionDetail.local(title)) }
        Task { await app.addMission(to: id, title: title); await settle() }
    }

    private func tickMission(_ mission: MissionDetail) {
        UINotificationFeedbackGenerator().notificationOccurred(mission.isDone ? .warning : .success)
        let status = mission.isDone ? "todo" : "done"
        change { $0.setMission(mission.id) { $0.status = status } }
        Task {
            if status == "done" { await app.tickMission(mission.id) } else { await app.editMission(mission.id, MissionEdit(status: "todo")) }
            await settle()
        }
    }

    private func addStep(to mission: MissionDetail) {
        let title = newSteps[mission.id, default: ""].trimmingCharacters(in: .whitespacesAndNewlines)
        guard !title.isEmpty else { return }
        newSteps[mission.id] = ""
        change { $0.setMission(mission.id) { $0.steps.append(StepRow(id: AppModel.localId(), title: title, done: false, position: nil)) } }
        Task { await app.addStep(to: mission.id, title: title); await settle() }
    }

    private func tickStep(_ step: StepRow, in mission: MissionDetail) {
        let done = !step.done
        if done { UIImpactFeedbackGenerator(style: .light).impactOccurred() }
        change { project in
            project.setMission(mission.id) { row in
                if let index = row.steps.firstIndex(where: { $0.id == step.id }) { row.steps[index].done = done }
                if done, row.status == "todo" { row.status = "in_progress" }  // as the ship does
            }
        }
        Task { await app.editStep(step.id, done: done); await settle() }
    }

    private func save(_ mission: MissionDetail, edit: MissionEdit, steps: [StepRow]) {
        let reordered = steps.map(\.id) != mission.steps.map(\.id)
        let renamed = steps.filter { step in mission.steps.first { $0.id == step.id }?.title != step.title }
        change { project in
            project.setMission(mission.id) { row in
                if let title = edit.title { row.title = title }
                if let status = edit.status { row.status = status }
                if edit.clearDueDate == true { row.dueDate = nil } else if let due = edit.dueDate { row.dueDate = due }
                row.steps = steps
            }
        }
        Task {
            if edit != MissionEdit() { await app.editMission(mission.id, edit) }
            for step in renamed { await app.editStep(step.id, title: step.title) }
            if reordered { await app.orderSteps(in: mission.id, steps.map(\.id)) }
            await settle()
        }
    }
}

// MARK: - Pieces

private struct TickButton: View {
    let done: Bool
    let label: String
    var size: CGFloat = 26
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Image(systemName: done ? "checkmark.circle.fill" : "circle")
                .font(.system(size: size))
                .foregroundStyle(done ? Theme.Palette.success : Theme.Palette.textSecondary)
                .contentTransition(.symbolEffect(.replace))
        }
        .buttonStyle(.plain)
        .accessibilityLabel(done ? "\(label), done" : "Tick \(label)")
    }
}

/// Drag missions into the order Marcus wants to do them. The planner follows this order too.
private struct MissionOrderList: View {
    @State var missions: [MissionDetail]
    let commit: ([Int]) -> Void

    var body: some View {
        List {
            Section {
                ForEach(missions) { mission in
                    Text(mission.title).foregroundStyle(mission.isDone ? Theme.Palette.textFaint : Theme.Palette.textPrimary)
                }
                .onMove { source, destination in
                    missions.move(fromOffsets: source, toOffset: destination)
                    commit(missions.map(\.id))
                }
            } footer: {
                Text("Drag to set the order. Suggested work blocks follow it.")
            }
        }
        .environment(\.editMode, .constant(.active))
        .scrollContentBackground(.hidden)
    }
}

/// Rename a mission, set its due date or status, and rename or reorder its steps.
private struct MissionEditSheet: View {
    @Environment(\.dismiss) private var dismiss
    let mission: MissionDetail
    let save: (MissionEdit, [StepRow]) -> Void
    @State private var title: String
    @State private var status: String
    @State private var hasDue: Bool
    @State private var due: Date
    @State private var steps: [StepRow]

    init(mission: MissionDetail, save: @escaping (MissionEdit, [StepRow]) -> Void) {
        self.mission = mission
        self.save = save
        _title = State(initialValue: mission.title)
        _status = State(initialValue: mission.status)
        _hasDue = State(initialValue: mission.dueDate != nil)
        _due = State(initialValue: mission.dueDate.flatMap(NavCalendar.date) ?? .now)
        _steps = State(initialValue: mission.steps)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Mission") {
                    TextField("Title", text: $title)
                    Picker("Status", selection: $status) {
                        Text("To do").tag("todo")
                        Text("Under way").tag("in_progress")
                        Text("Blocked").tag("blocked")
                        Text("Done").tag("done")
                    }
                    Toggle("Due date", isOn: $hasDue.animation())
                    if hasDue { DatePicker("Due", selection: $due, displayedComponents: .date) }
                }
                if !steps.isEmpty {
                    Section {
                        ForEach($steps) { $step in TextField("Step", text: $step.title) }
                            .onMove { steps.move(fromOffsets: $0, toOffset: $1) }
                    } header: {
                        Text("Steps")
                    } footer: {
                        Text("Drag to reorder.")
                    }
                }
            }
            .environment(\.editMode, .constant(.active))
            .navigationTitle("Edit mission")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        save(edit, steps.map { step in
                            var step = step
                            let trimmed = step.title.trimmingCharacters(in: .whitespacesAndNewlines)
                            if trimmed.isEmpty { step.title = mission.steps.first { $0.id == step.id }?.title ?? step.title } else { step.title = trimmed }
                            return step
                        })
                        dismiss()
                    }
                    .disabled(title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
        }
    }

    private var edit: MissionEdit {
        var edit = MissionEdit()
        let trimmed = title.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed != mission.title { edit.title = trimmed }
        if status != mission.status { edit.status = status }
        let dueKey = NavCalendar.key(due)
        if hasDue, dueKey != mission.dueDate { edit.dueDate = dueKey }
        if !hasDue, mission.dueDate != nil { edit.clearDueDate = true }
        return edit
    }
}

// MARK: - Local edits (pure, so they're tested)

enum ProjectDates {
    static func short(_ key: String) -> String {
        NavCalendar.date(key).map { NavCalendar.format($0, "d MMM") } ?? key
    }

    static func deadline(_ key: String, today: Date = .now) -> String {
        guard let date = NavCalendar.date(key) else { return "due \(key)" }
        let days = NavCalendar.calendar.dateComponents([.day], from: NavCalendar.calendar.startOfDay(for: today), to: date).day ?? 0
        switch days {
        case ..<0: return "was due \(short(key))"
        case 0: return "due today"
        case 1: return "due tomorrow"
        default: return "due \(short(key)) · \(days) days"
        }
    }
}

extension MissionDetail {
    static func local(_ title: String) -> MissionDetail {
        MissionDetail(id: AppModel.localId(), title: title, status: "todo", kind: nil, description: nil, dueDate: nil,
                      estimateMinutes: nil, position: nil, steps: [])
    }
}

extension ProjectDetail {
    /// Progress from the missions when the project itself doesn't track it.
    var shownProgress: Int {
        if let progress, progress > 0 { return progress }
        let total = missionsOpen + missionsDone
        return total == 0 ? 0 : missionsDone * 100 / total
    }

    mutating func appendMission(_ mission: MissionDetail) {
        missions.append(mission)
        recount()
    }

    mutating func setMission(_ id: Int, _ change: (inout MissionDetail) -> Void) {
        guard let index = missions.firstIndex(where: { $0.id == id }) else { return }
        change(&missions[index])
        recount()
    }

    mutating func reorderMissions(_ ids: [Int]) {
        let rank = Dictionary(ids.enumerated().map { ($1, $0) }, uniquingKeysWith: { first, _ in first })
        missions = missions.enumerated().sorted { (rank[$0.element.id] ?? Int.max, $0.offset) < (rank[$1.element.id] ?? Int.max, $1.offset) }.map(\.element)
    }

    private mutating func recount() {
        missionsDone = missions.filter(\.isDone).count
        missionsOpen = missions.count - missionsDone
        nextActions = missions.filter { !$0.isDone }.prefix(3).map { mission in
            let step = mission.steps.first { !$0.done }
            return NextAction(missionId: mission.id, title: step?.title ?? mission.title, mission: step == nil ? "" : mission.title, dueDate: mission.dueDate)
        }
    }

    /// The edited copy in the same shape the ship sends, so the cache shows it next time even with no signal.
    static func cacheBody(_ value: ProjectDetail) -> Data? {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        return try? encoder.encode(value)
    }
}
