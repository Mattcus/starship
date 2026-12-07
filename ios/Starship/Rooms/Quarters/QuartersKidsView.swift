import SwiftUI

/// The Quarters' section for the kids: a card per child (age, kinder or school, their routines, milestones,
/// appointments and enrolments), and activity ideas for the next day off that suit its weather. Every tap is his own.
/// A child's routines are ordinary routines, so they also run from the Bridge.
struct QuartersKidsView: View {
    @Environment(AppModel.self) var app
    let loader: ScreenLoader<QuartersScreen>
    let kids: QuartersKids
    let kinds: [AdminKind]
    let editAdmin: (AdminRecord) -> Void
    @State private var editingKid: PersonRecord?
    @State private var routine: RoutineSheet?
    @State private var milestone: MilestoneRecord?
    @State private var idea: IdeaRecord?

    /// Which routine sheet is open: a new one for a child, or one of theirs to edit.
    struct RoutineSheet: Identifiable {
        let child: String
        let row: RoutineRow?
        var id: String { row.map { "routine-\($0.id)" } ?? "new-\(child)" }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.m) {
            if kids.children.isEmpty {
                Card {
                    VStack(alignment: .leading, spacing: Theme.Space.s) {
                        SectionTitle(text: "The kids")
                        QuartersUI.hint("Add a child to keep their routines, milestones, kinder or school details and appointments together.")
                        Button("Add a child", systemImage: "figure.and.child.holdinghands") { editingKid = .blank(circle: "child") }
                            .font(Theme.Font.bodyStrong).tint(Theme.Palette.accent)
                    }
                }
            }
            ForEach(kids.children) { kid in kidCard(kid) }
            activitiesCard
            if !kids.children.isEmpty {
                Button("Add another child", systemImage: "plus") { editingKid = .blank(circle: "child") }
                    .font(Theme.Font.caption).tint(Theme.Palette.accent)
            }
        }
        .sheet(item: $editingKid) { row in
            PersonEditor(row: row, catchup: [], isNew: !kids.children.contains { $0.id == row.key },
                         save: saveKid, inTouch: { _ in }, remove: { removeKid($0) })
        }
        .sheet(item: $routine) { sheet in
            HabitEditor(kind: .routine, routine: sheet.row) { edit in saveRoutine(edit, sheet) }
        }
        .sheet(item: $milestone) { row in
            MilestoneEditor(row: row, isNew: !kids.children.contains { $0.milestones.contains { $0.key == row.key } },
                            save: saveMilestone, remove: { removeMilestone($0) })
        }
        .sheet(item: $idea) { row in
            IdeaEditor(row: row, isNew: !kids.ideas.contains { $0.key == row.key }, save: saveIdea, remove: { removeIdea($0) })
        }
    }

    // MARK: Cards

    private func kidCard(_ kid: KidRecord) -> some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                HStack(alignment: .firstTextBaseline) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(kid.person.name).font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
                        let line = [kid.age, kid.person.nextBirthday.isEmpty ? "" : "Birthday \(kid.person.nextBirthday.lowercased())"]
                            .filter { !$0.isEmpty }.joined(separator: " · ")
                        if !line.isEmpty { Text(line).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary) }
                    }
                    Spacer()
                    Button("Edit \(kid.person.name)", systemImage: "pencil") { editingKid = kid.person }
                        .labelStyle(.iconOnly).tint(Theme.Palette.accent)
                }
                if let school = kid.person.school, !school.isEmpty {
                    QuartersUI.line(symbol: "graduationcap", title: school, detail: kid.person.schoolInfo ?? "", lit: false)
                }

                Self.subhead("Routines") { routine = RoutineSheet(child: kid.person.key, row: nil) }
                if kid.routines.isEmpty {
                    QuartersUI.hint("A morning or bedtime routine. It runs from the Bridge like your own.")
                }
                ForEach(kid.routines) { row in
                    HStack(spacing: Theme.Space.s) {
                        Button { routine = RoutineSheet(child: kid.person.key, row: row) } label: {
                            QuartersUI.line(symbol: row.timeSegment == "morning" ? "sunrise" : "moon.zzz", title: row.title,
                                            detail: "\(row.steps.count) step\(row.steps.count == 1 ? "" : "s") · \(row.minutes) min", lit: false,
                                            done: row.doneToday)
                        }
                        .buttonStyle(.plain)
                        if !row.doneToday {
                            Button { routineDone(row, of: kid) } label: { QuartersUI.pill("Done") }
                                .buttonStyle(.plain).accessibilityLabel("\(row.title) done today")
                        }
                    }
                }

                Self.subhead("Milestones") { milestone = .blank(for: kid.person.key) }
                ForEach(kid.milestones.prefix(5), id: \.key) { row in
                    Button { milestone = row } label: {
                        QuartersUI.line(symbol: "star", title: row.title, detail: row.when, lit: false)
                    }
                    .buttonStyle(.plain)
                }
                if kid.milestones.isEmpty {
                    QuartersUI.hint("First steps, first day of kinder, the first swim on their own.")
                }

                Self.subhead("Appointments and enrolments") {
                    var row = AdminRecord.blank(kind: "appointment", warnDays: kinds.first { $0.key == "appointment" }?.warnDays ?? 2)
                    row.person = kid.person.name
                    editAdmin(row)
                }
                ForEach(kid.admin, id: \.key) { row in
                    Button { editAdmin(row) } label: { AdminRow(row: row) }.buttonStyle(.plain)
                }
                if kid.admin.isEmpty {
                    QuartersUI.hint("Anything in Life admin for \(kid.person.name) shows here too.")
                }
            }
        }
    }

    private var activitiesCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                QuartersUI.header("Things to do with the kids", add: "Add an activity idea") { idea = .blank(for: "kids") }
                if let day = kids.day {
                    QuartersUI.line(symbol: day.outdoor == false ? "cloud.rain" : "sun.max", title: "\(day.words) is free",
                                    detail: day.weather, lit: false)
                } else {
                    QuartersUI.hint("No free day off in the next week.")
                }
                if kids.ideas.isEmpty {
                    QuartersUI.hint("Add a few (the playground, story time at the library, a bake) and the ship picks ones that suit the day.")
                } else if kids.picks.isEmpty {
                    QuartersUI.hint("Nothing suits that day's weather. Add an indoor one.")
                }
                ForEach(kids.picks, id: \.key) { pick in
                    HStack(spacing: Theme.Space.s) {
                        Button { idea = pick } label: {
                            QuartersUI.line(symbol: QuartersPartnerView.symbol(pick.setting), title: pick.text, detail: pick.costLabel, lit: false)
                        }
                        .buttonStyle(.plain)
                        Button { didIt(pick) } label: { QuartersUI.pill("We did it") }
                            .buttonStyle(.plain).accessibilityLabel("We did \(pick.text)")
                    }
                }
                if !kids.ideas.isEmpty {
                    DisclosureGroup(kids.ideas.count == 1 ? "1 idea" : "All \(kids.ideas.count) ideas") {
                        ForEach(kids.ideas, id: \.key) { row in
                            Button { idea = row } label: {
                                QuartersUI.line(symbol: QuartersPartnerView.symbol(row.setting), title: row.text, detail: row.costLabel, lit: false)
                            }
                            .buttonStyle(.plain)
                        }
                    }
                    .font(Theme.Font.caption).tint(Theme.Palette.textSecondary)
                }
            }
        }
    }

    static func subhead(_ title: String, add: @escaping () -> Void) -> some View {
        HStack {
            Text(title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
            Spacer()
            Button("Add to \(title.lowercased())", systemImage: "plus", action: add)
                .labelStyle(.iconOnly).tint(Theme.Palette.accent)
        }
        .padding(.top, Theme.Space.s)
    }

    // MARK: Actions

    private func change(_ edit: (inout QuartersKids) -> Void) {
        loader.update { screen in
            guard var kids = screen.kids else { return }
            edit(&kids)
            screen.kids = kids
        }
    }

    private func changeKid(_ key: String, _ edit: (inout KidRecord) -> Void) {
        change { kids in
            if let index = kids.children.firstIndex(where: { $0.id == key }) { edit(&kids.children[index]) }
        }
    }

    private func saveKid(_ row: PersonRecord) {
        change { kids in
            if let index = kids.children.firstIndex(where: { $0.person.clientId == row.clientId || ($0.person.id != nil && $0.person.id == row.id) }) {
                kids.children[index].person = row
            } else {
                kids.children.append(KidRecord(person: row))
            }
        }
        Task { await app.saveQuarters("people", row); settle() }
    }

    private func removeKid(_ row: PersonRecord) {
        change { $0.children.removeAll { $0.id == row.key } }
        Task { await app.removeQuarters("people", row.key); settle() }
    }

    private func saveRoutine(_ edit: HabitEdit, _ sheet: RoutineSheet) {
        if let row = sheet.row {
            changeKid(sheet.child) { kid in
                guard let index = kid.routines.firstIndex(where: { $0.id == row.id }) else { return }
                if let title = edit.title { kid.routines[index].title = title }
                if let steps = edit.steps { kid.routines[index].steps = steps }
            }
            Task { await app.editRoutine(row.id, edit); settle() }
        } else {
            Task { await app.addKidRoutine(edit, child: sheet.child); settle() }
        }
    }

    private func routineDone(_ row: RoutineRow, of kid: KidRecord) {
        changeKid(kid.id) { kid in
            if let index = kid.routines.firstIndex(where: { $0.id == row.id }) { kid.routines[index].doneToday = true }
        }
        Task { await app.setRoutineDay(row.id, done: true); settle() }
    }

    private func saveMilestone(_ row: MilestoneRecord) {
        changeKid(kids.children.first { $0.id == row.person || $0.person.clientId == row.person }?.id ?? row.person) { kid in
            if let index = kid.milestones.firstIndex(where: { $0.clientId == row.clientId || ($0.id != nil && $0.id == row.id) }) {
                kid.milestones[index] = row
            } else {
                kid.milestones.insert(row, at: 0)
            }
        }
        Task { await app.saveQuarters("milestones", row); settle() }
    }

    private func removeMilestone(_ row: MilestoneRecord) {
        change { kids in
            for index in kids.children.indices { kids.children[index].milestones.removeAll { $0.key == row.key } }
        }
        Task { await app.removeQuarters("milestones", row.key); settle() }
    }

    private func didIt(_ pick: IdeaRecord) {
        change { kids in
            kids.picks.removeAll { $0.key == pick.key }
            if let index = kids.ideas.firstIndex(where: { $0.key == pick.key }) { kids.ideas[index].lastUsed = QuartersDay.string(.now) }
        }
        Task { await app.ideaUsed(pick.key); settle() }
    }

    private func saveIdea(_ row: IdeaRecord) {
        change { kids in
            if let index = kids.ideas.firstIndex(where: { $0.clientId == row.clientId || ($0.id != nil && $0.id == row.id) }) {
                kids.ideas[index] = row
            } else {
                kids.ideas.append(row)
            }
        }
        Task { await app.saveQuarters("ideas", row); settle() }
    }

    private func removeIdea(_ row: IdeaRecord) {
        change { kids in
            kids.ideas.removeAll { $0.key == row.key }
            kids.picks.removeAll { $0.key == row.key }
        }
        Task { await app.removeQuarters("ideas", row.key); settle() }
    }

    private func settle() {
        Task { if app.pendingWrites == 0 { await loader.refresh(using: app) } }
    }
}

/// A milestone: what happened and when.
struct MilestoneEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: MilestoneRecord
    let isNew: Bool
    let save: (MilestoneRecord) -> Void
    let remove: (MilestoneRecord) -> Void

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("First steps", text: $row.title)
                    DatePicker("When", selection: Binding(get: { QuartersDay.date(row.on) ?? .now }, set: { row.on = QuartersDay.string($0) }),
                               in: ...Date.now, displayedComponents: .date)
                }
                Section("Notes") {
                    TextField("Where, who saw it", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                if !isNew {
                    Section { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "New milestone" : "Milestone", canSave: filled(row.title)) {
                var out = row
                out.title = out.title.trimmingCharacters(in: .whitespaces)
                if let day = QuartersDay.date(out.on) { out.when = day.formatted(.dateTime.day().month(.abbreviated).year()) }
                save(out)
            }
        }
    }
}
