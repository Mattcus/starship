import SwiftUI

/// The Library: skills with levels 1–10, each level a short checklist he ticks (Iris can write them on a card he
/// approves), practice time this week against his goal, and the learning list. Opens from cache; every tap works
/// offline and syncs later. Levels move only when he ticks; the app never guesses.
struct LibraryRoomView: View {
    @Environment(AppModel.self) var app
    @State var loader = ScreenLoader<LibraryScreen>(key: "library", path: "api/v2/library")
    @State private var editingSkill: SkillRecord?
    @State private var editingStep: SkillStep?
    @State private var editingLearn: LearnRecord?
    @State private var logging: SkillRecord?
    @State private var asked: Set<String> = []

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let screen = loader.value {
                    if screen.skills.isEmpty {
                        Card {
                            SectionTitle(text: "Skills")
                            hint("Add something you're learning. \(screen.librarian?.name ?? "The Librarian") can map out levels 1 to 10 as a checklist you tick off.")
                            Button("Add a skill", systemImage: "plus") { editingSkill = .blank() }
                                .font(Theme.Font.bodyStrong).tint(Theme.Palette.accent)
                        }
                    }
                    ForEach(screen.skills, id: \.key) { skill in skillCard(skill, screen: screen) }
                    if !screen.skills.isEmpty {
                        Button("Add another skill", systemImage: "plus") { editingSkill = .blank() }
                            .font(Theme.Font.caption).tint(Theme.Palette.accent)
                    }
                    learningCard(screen)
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
        .task { await loader.load(using: app) }
        .navigationTitle("Library")
        .toolbarTitleDisplayMode(.large)
        .sheet(item: $editingSkill) { row in
            SkillEditor(row: row, isNew: !(loader.value?.skills ?? []).contains { $0.key == row.key }, save: saveSkill, remove: removeSkill)
        }
        .sheet(item: $editingStep) { row in
            StepEditor(row: row, isNew: !allSteps.contains { $0.key == row.key }, save: saveStep, remove: removeStep)
        }
        .sheet(item: $editingLearn) { row in
            LearnEditor(row: row, kinds: loader.value?.kinds ?? [], skills: loader.value?.skills ?? [],
                        isNew: !(loader.value?.learning ?? []).contains { $0.key == row.key }, save: saveLearn, remove: removeLearn)
        }
        .sheet(item: $logging) { skill in PracticeLogger(skill: skill, save: logPractice) }
    }

    private var allSteps: [SkillStep] {
        (loader.value?.skills ?? []).flatMap { $0.levels.flatMap(\.steps) }
    }

    // MARK: A skill

    private func skillCard(_ skill: SkillRecord, screen: LibraryScreen) -> some View {
        Card {
            HStack(alignment: .firstTextBaseline) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(skill.title).font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
                    if !skill.area.isEmpty {
                        Text(skill.area).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                }
                Spacer()
                Button("Edit \(skill.title)", systemImage: "pencil") { editingSkill = skill }
                    .labelStyle(.iconOnly).tint(Theme.Palette.accent)
            }
            LevelBar(level: skill.level)
            checklist(skill, screen: screen)
            Divider().overlay(Theme.Palette.displayEdge)
            practice(skill)
        }
    }

    @ViewBuilder
    private func checklist(_ skill: SkillRecord, screen: LibraryScreen) -> some View {
        let name = screen.librarian?.name ?? "Iris"
        if skill.checklist == "waiting" || (asked.contains(skill.key) && skill.levels.isEmpty) {
            HStack(spacing: Theme.Space.s) {
                Image(systemName: "text.badge.checkmark").foregroundStyle(Theme.Palette.accent).frame(width: 24)
                if let librarian = screen.librarian, skill.checklist == "waiting" {
                    NavigationLink(value: ChatRoute.value(for: String(librarian.id))) {
                        Text("\(name)'s checklist is waiting in your chat").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.accent)
                    }
                    .buttonStyle(.plain)
                } else {
                    hint("\(name) is writing the levels. Her card will be in your chat.")
                }
            }
        }
        if let next = skill.next {
            SectionTitle(text: "To reach level \(next.level)")
            ForEach(next.steps, id: \.key) { step in stepRow(step, skill: skill) }
        } else if skill.level == 10 {
            hint("Level 10. Mastered.")
        } else if skill.checklist == "none" && !asked.contains(skill.key) {
            hint("No checklist yet. \(name) can write one for every level, or add your own steps.")
            HStack(spacing: Theme.Space.m) {
                if screen.librarian != nil {
                    Button("Ask \(name)", systemImage: "sparkles") { askIris(skill) }
                }
                Button("Add a step", systemImage: "plus") { editingStep = .blank(skill: skill.key, level: skill.level + 1) }
            }
            .font(Theme.Font.caption).tint(Theme.Palette.accent)
        } else if !skill.levels.isEmpty {
            hint("Add steps for level \(skill.level + 1) to keep going.")
        }
        if !skill.levels.isEmpty {
            DisclosureGroup("All levels") {
                ForEach(skill.levels, id: \.level) { group in
                    VStack(alignment: .leading, spacing: Theme.Space.xs) {
                        HStack {
                            Text("Level \(group.level)").font(Theme.Font.bodyStrong)
                                .foregroundStyle(group.done ? Theme.Palette.accent : Theme.Palette.textPrimary)
                            Spacer()
                            Button("Add a step to level \(group.level)", systemImage: "plus") {
                                editingStep = .blank(skill: skill.key, level: group.level)
                            }
                            .labelStyle(.iconOnly).tint(Theme.Palette.accent)
                        }
                        ForEach(group.steps, id: \.key) { step in stepRow(step, skill: skill) }
                    }
                    .padding(.top, Theme.Space.xs)
                }
                HStack(spacing: Theme.Space.m) {
                    if let librarian = screen.librarian, skill.checklist != "waiting" {
                        Button("Ask \(librarian.name) to rewrite", systemImage: "sparkles") { askIris(skill) }
                    }
                    Button("Add a step", systemImage: "plus") { editingStep = .blank(skill: skill.key, level: min(10, skill.level + 1)) }
                }
                .font(Theme.Font.caption).tint(Theme.Palette.accent)
                .padding(.top, Theme.Space.xs)
            }
            .font(Theme.Font.caption).tint(Theme.Palette.textSecondary)
        }
    }

    private func stepRow(_ step: SkillStep, skill: SkillRecord) -> some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Button { tick(step, skill: skill) } label: {
                Image(systemName: step.done ? "checkmark.circle.fill" : "circle")
                    .foregroundStyle(step.done ? Theme.Palette.accent : Theme.Palette.textSecondary)
                    .frame(width: 24)
            }
            .buttonStyle(.plain)
            .accessibilityLabel(step.done ? "\(step.title), done" : "Tick \(step.title)")
            Button { editingStep = step } label: {
                Text(step.title).font(Theme.Font.body)
                    .foregroundStyle(step.done ? Theme.Palette.textSecondary : Theme.Palette.textPrimary)
                    .multilineTextAlignment(.leading)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            .buttonStyle(.plain)
        }
    }

    private func practice(_ skill: SkillRecord) -> some View {
        VStack(alignment: .leading, spacing: Theme.Space.s) {
            HStack {
                SectionTitle(text: "Practice")
                Spacer()
                Text(skill.practiceWords).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            if skill.minutesWeek > 0 {
                ProgressView(value: skill.practiceProgress).tint(Theme.Palette.accent)
            }
            if let block = skill.block {
                HStack(spacing: Theme.Space.s) {
                    Image(systemName: "calendar.badge.clock").foregroundStyle(Theme.Palette.accent).frame(width: 24)
                    Text(block.words).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
            }
            HStack(spacing: Theme.Space.m) {
                Button("Log practice", systemImage: "plus.circle") { logging = skill }
                if skill.block == nil {
                    Button("Find a time", systemImage: "calendar.badge.plus") { findTime(skill) }
                }
            }
            .font(Theme.Font.caption).tint(Theme.Palette.accent)
        }
    }

    // MARK: The learning list

    private func learningCard(_ screen: LibraryScreen) -> some View {
        Card {
            HStack {
                SectionTitle(text: "Learning list")
                Spacer()
                Button("Add", systemImage: "plus") { editingLearn = .blank() }
                    .font(Theme.Font.caption).tint(Theme.Palette.accent)
                    .accessibilityLabel("Add to the learning list")
            }
            if screen.learning.isEmpty { hint("Courses, books, tutorials and videos, with how far through you are.") }
            ForEach(screen.learning, id: \.key) { row in
                Button { editingLearn = row } label: {
                    HStack(alignment: .top, spacing: Theme.Space.s) {
                        Image(systemName: row.symbol)
                            .foregroundStyle(row.status == "doing" ? Theme.Palette.accent : Theme.Palette.textSecondary)
                            .frame(width: 24)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(row.title).font(Theme.Font.bodyStrong)
                                .foregroundStyle(row.status == "done" ? Theme.Palette.textSecondary : Theme.Palette.textPrimary)
                                .multilineTextAlignment(.leading)
                            Text(row.detail(kinds: screen.kinds, skills: screen.skills))
                                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        }
                        Spacer(minLength: 0)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
    }

    private func hint(_ text: String) -> some View {
        Text(text).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
    }

    // MARK: Changes (optimistic, then the queue)

    private func change(_ key: String, _ edit: (inout SkillRecord) -> Void) {
        loader.update { screen in
            if let index = screen.skills.firstIndex(where: { $0.key == key }) { edit(&screen.skills[index]) }
        }
    }

    private func skillKey(of step: SkillStep) -> String? {
        if let skill = step.skill { return skill }
        return loader.value?.skills.first { $0.id == step.skillId }?.key
    }

    private func saveSkill(_ row: SkillRecord) {
        var out = row
        out.title = out.title.trimmingCharacters(in: .whitespaces)
        loader.update { screen in
            if let index = screen.skills.firstIndex(where: { $0.key == out.key }) { screen.skills[index] = out } else { screen.skills.append(out) }
        }
        Task { await app.saveLibrary("skills", out); settle() }
    }

    private func removeSkill(_ row: SkillRecord) {
        loader.update { $0.skills.removeAll { $0.key == row.key } }
        Task { await app.removeLibrary("skills", row.key); settle() }
    }

    private func tick(_ step: SkillStep, skill: SkillRecord) {
        change(skill.key) { $0.tick(step, done: !step.done) }
        Task { await app.tickStep(step.key, done: !step.done); settle() }
    }

    private func saveStep(_ row: SkillStep) {
        var out = row
        out.title = out.title.trimmingCharacters(in: .whitespaces)
        if let key = skillKey(of: out) {
            change(key) { skill in
                for index in skill.levels.indices { skill.levels[index].steps.removeAll { $0.key == out.key } }
                if let index = skill.levels.firstIndex(where: { $0.level == out.level }) {
                    skill.levels[index].steps.append(out)
                } else {
                    skill.levels.append(SkillLevelGroup(level: out.level, done: false, steps: [out]))
                    skill.levels.sort { $0.level < $1.level }
                }
                skill.levels.removeAll { $0.steps.isEmpty }
                for index in skill.levels.indices { skill.levels[index].done = skill.levels[index].steps.allSatisfy(\.done) }
                skill.level = SkillRecord.level(of: skill.levels)
                skill.next = skill.levels.first { $0.level == skill.level + 1 }
                skill.checklist = skill.checklist == "waiting" ? "waiting" : "set"
            }
        }
        Task { await app.saveLibrary("steps", out); settle() }
    }

    private func removeStep(_ row: SkillStep) {
        if let key = skillKey(of: row) {
            change(key) { skill in
                for index in skill.levels.indices { skill.levels[index].steps.removeAll { $0.key == row.key } }
                skill.levels.removeAll { $0.steps.isEmpty }
                skill.level = SkillRecord.level(of: skill.levels)
                skill.next = skill.levels.first { $0.level == skill.level + 1 }
            }
        }
        Task { await app.removeLibrary("steps", row.key); settle() }
    }

    private func logPractice(_ body: PracticeBody) {
        change(body.skill) { skill in
            skill.practice.week += body.minutes
            skill.practice.total += body.minutes
            skill.practice.recent.insert(PracticeEntry(id: nil, clientId: body.clientId, on: body.on, minutes: body.minutes, note: body.note, from: "log"), at: 0)
        }
        Task { await app.saveLibrary("practice", body); settle() }
    }

    private func askIris(_ skill: SkillRecord) {
        asked.insert(skill.key)
        Task {
            await app.skillAction(skill.key, "ask-iris")
            // She takes a little while (longer on the local model); look again until her card is waiting.
            for _ in 0..<8 {
                try? await Task.sleep(for: .seconds(15))
                await loader.refresh(using: app)
                if loader.value?.skills.first(where: { $0.key == skill.key })?.checklist != "none" { break }
            }
        }
    }

    private func findTime(_ skill: SkillRecord) {
        Task { await app.skillAction(skill.key, "find-time"); settle() }
    }

    private func saveLearn(_ row: LearnRecord) {
        var out = row
        out.title = out.title.trimmingCharacters(in: .whitespaces)
        if out.status == "done" { out.percent = 100 }
        loader.update { screen in
            if let index = screen.learning.firstIndex(where: { $0.key == out.key }) { screen.learning[index] = out } else { screen.learning.append(out) }
        }
        Task { await app.saveLibrary("learning", out); settle() }
    }

    private func removeLearn(_ row: LearnRecord) {
        loader.update { $0.learning.removeAll { $0.key == row.key } }
        Task { await app.removeLibrary("learning", row.key); settle() }
    }

    private func settle() {
        Task { if app.pendingWrites == 0 { await loader.refresh(using: app) } }
    }
}

/// Ten segments, lit up to his level.
struct LevelBar: View {
    let level: Int

    var body: some View {
        HStack(spacing: Theme.Space.s) {
            Text(level == 0 ? "Starting out" : "Level \(level)")
                .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.accent)
            HStack(spacing: 3) {
                ForEach(1...10, id: \.self) { number in
                    Capsule().fill(number <= level ? Theme.Palette.accent : Theme.Palette.track).frame(height: 8)
                }
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(level == 0 ? "Starting out, level 0 of 10" : "Level \(level) of 10")
    }
}

// MARK: Editors

struct SkillEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: SkillRecord
    let isNew: Bool
    let save: (SkillRecord) -> Void
    let remove: (SkillRecord) -> Void

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Piano", text: $row.title)
                    TextField("Area (optional): Music", text: $row.area)
                    TextField("Why (optional): to play at a birthday", text: $row.why, axis: .vertical).lineLimit(1...3)
                } footer: {
                    Text("Iris uses the area and why to pitch the levels.")
                }
                Section {
                    Stepper(row.minutesWeek == 0 ? "No weekly goal" : "\(row.minutesWeek) min a week", value: $row.minutesWeek, in: 0...1200, step: 15)
                } footer: {
                    Text("When you're behind, a practice slot waits in Navigation for you to confirm.")
                }
                Section("Notes") {
                    TextField("Teacher, gear, where you're up to", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                if !isNew {
                    Section { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "New skill" : row.title, canSave: filled(row.title)) { save(row) }
        }
    }
}

struct StepEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: SkillStep
    let isNew: Bool
    let save: (SkillStep) -> Void
    let remove: (SkillStep) -> Void

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Play C, F and G chords cleanly", text: $row.title, axis: .vertical).lineLimit(1...3)
                    Stepper("Level \(row.level)", value: $row.level, in: 1...10)
                    Toggle("Done", isOn: $row.done)
                } footer: {
                    Text(row.by.isEmpty ? "Something you can do or show, that you'll tick yourself." : "Written by \(row.by).")
                }
                if !isNew {
                    Section { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "New step" : "Step", canSave: filled(row.title)) { save(row) }
        }
    }
}

struct PracticeLogger: View {
    @Environment(\.dismiss) private var dismiss
    let skill: SkillRecord
    let save: (PracticeBody) -> Void
    @State private var minutes = 30
    @State private var day = Date.now
    @State private var note = ""

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Stepper("\(minutes) min", value: $minutes, in: 5...600, step: 5)
                    DatePicker("Day", selection: $day, in: ...Date.now, displayedComponents: .date)
                    TextField("What you worked on (optional)", text: $note)
                }
            }
            .editorChrome("Practise \(skill.title)", canSave: true) {
                save(PracticeBody(clientId: UUID().uuidString, skill: skill.key, on: QuartersDay.string(day), minutes: minutes, note: note))
            }
        }
        .presentationDetents([.medium])
    }
}

struct LearnEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: LearnRecord
    let kinds: [LearnKind]
    let skills: [SkillRecord]
    let isNew: Bool
    let save: (LearnRecord) -> Void
    let remove: (LearnRecord) -> Void

    private static let statuses = [("want", "Up next"), ("doing", "Doing it"), ("done", "Done")]

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Picker("Kind", selection: $row.kind) {
                        ForEach(kinds) { Text($0.label).tag($0.key) }
                    }
                    TextField("Title", text: $row.title)
                    Picker("For", selection: Binding(get: { row.skill ?? row.skillId.map(String.init) ?? "" }, set: { row.skill = $0 })) {
                        Text("No skill").tag("")
                        ForEach(skills, id: \.key) { skill in Text(skill.title).tag(skill.id.map(String.init) ?? skill.clientId) }
                    }
                    TextField("Link (optional)", text: $row.link).keyboardType(.URL).textInputAutocapitalization(.never)
                }
                Section {
                    Picker("Where it's at", selection: $row.status) {
                        ForEach(Self.statuses, id: \.0) { Text($0.1).tag($0.0) }
                    }
                    if row.status == "doing" {
                        Stepper("\(row.percent ?? 0)% through", value: Binding(get: { row.percent ?? 0 }, set: { row.percent = $0 }), in: 0...100, step: 5)
                    }
                }
                Section("Notes") {
                    TextField("Who recommended it, what to watch for", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                if !isNew {
                    Section { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "Add to the learning list" : row.title, canSave: filled(row.title)) {
                var out = row
                out.skill = out.skill ?? out.skillId.map(String.init) ?? ""
                out.skillId = Int(out.skill ?? "") ?? skills.first { $0.clientId == out.skill }?.id
                save(out)
            }
        }
    }
}
