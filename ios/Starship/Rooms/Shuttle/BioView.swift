import SwiftUI

/// The bio library: who Marcus is, how he sounds, and past credits. Pitches and cover letters are written from it.
/// Opens from cache; every edit shows at once and is queued for the ship.
struct BioView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<BioLibrary>(key: "bio", path: "api/v2/bio")
    @State private var editingProfile = false
    @State private var addingCredit = false
    @State private var editingCredit: CreditRow?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let library = loader.value {
                    about(library.profile)
                    credits(library.credits)
                    Text("Drafts use only what's here. Anything missing shows as a [gap] for you to fill. Hidden credits are kept, just left out.")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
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
        .background(Theme.Palette.background.ignoresSafeArea())
        .navigationTitle("Bio library")
        .toolbarTitleDisplayMode(.large)
        .sheet(isPresented: $editingProfile) {
            if let profile = loader.value?.profile {
                ProfileEditSheet(start: profile) { edited in saveProfile(from: profile, to: edited) }
            }
        }
        .sheet(isPresented: $addingCredit) {
            CreditEditSheet(title: "Add a credit", start: NewCredit()) { new in addCredit(new) }
        }
        .sheet(item: $editingCredit) { row in
            CreditEditSheet(title: "Edit credit", start: NewCredit(row)) { edited in saveCredit(row.id, edited) }
        }
        .task { await loader.load(using: app) }
    }

    // MARK: Sections

    private func about(_ profile: BioProfile) -> some View {
        Card {
            HStack {
                SectionTitle(text: "About you")
                Spacer()
                Button("Edit") { editingProfile = true }
                    .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
            }
            field("Name", profile.name)
            field("Short bio", profile.bio)
            field("Skills and experience", profile.skills)
            field("Projects and ventures", profile.portfolioLinks)
            field("How you sound", profile.tonePreferences)
        }
    }

    private func field(_ label: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(label).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            let text = value.trimmingCharacters(in: .whitespacesAndNewlines)
            Text(text.isEmpty ? "Not set yet" : text)
                .font(Theme.Font.body)
                .foregroundStyle(text.isEmpty ? Theme.Palette.textFaint : Theme.Palette.textPrimary)
                .lineLimit(6).fixedSize(horizontal: false, vertical: true)
        }
    }

    private func credits(_ rows: [CreditRow]) -> some View {
        Card {
            HStack {
                SectionTitle(text: "Past credits")
                Spacer()
                Button("Add", systemImage: "plus") { addingCredit = true }
                    .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
            }
            if rows.isEmpty {
                Text("No credits yet. Add past jobs, releases and shows so drafts can point to real work.")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(Array(rows.enumerated()), id: \.element.id) { index, row in
                if index > 0 { Divider().overlay(Theme.Palette.textFaint) }
                creditRow(row)
            }
        }
    }

    private func creditRow(_ row: CreditRow) -> some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Button { if row.id > 0 { editingCredit = row } } label: {
                VStack(alignment: .leading, spacing: 2) {
                    Text(row.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                    let line = CreditWords.subtitle(row)
                    if !line.isEmpty { Text(line).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(1) }
                    Text(row.useInPitches ? CreditWords.kind(row.kind) : "\(CreditWords.kind(row.kind)) · Hidden from pitches")
                        .font(Theme.Font.caption).foregroundStyle(row.useInPitches ? Theme.Palette.accent : Theme.Palette.textFaint)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            Button { toggle(row) } label: {
                Image(systemName: row.useInPitches ? "eye" : "eye.slash")
                    .foregroundStyle(row.useInPitches ? Theme.Palette.textSecondary : Theme.Palette.textFaint)
                    .frame(width: 36, height: 36)
            }
            .buttonStyle(.plain)
            .disabled(row.id < 0)
            .accessibilityLabel(row.useInPitches ? "Hide from pitches" : "Use in pitches")
        }
        .opacity(row.id < 0 ? 0.6 : (row.useInPitches ? 1 : 0.7))
    }

    // MARK: Changes

    private func settle() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    private func saveProfile(from before: BioProfile, to after: BioProfile) {
        let change = BioChange.between(before, after)
        guard !change.isEmpty else { return }
        withAnimation(.snappy) { loader.update { $0.profile = after } }
        Task { await app.editBio(change); await settle() }
    }

    private func addCredit(_ new: NewCredit) {
        withAnimation(.snappy) { loader.update { $0 = $0.adding(new, localId: AppModel.localId()) } }
        Task { await app.addCredit(new); await settle() }
    }

    private func saveCredit(_ id: Int, _ edited: NewCredit) {
        withAnimation(.snappy) {
            loader.update { library in
                guard let index = library.credits.firstIndex(where: { $0.id == id }) else { return }
                library.credits[index] = CreditRow(id: id, title: edited.title, role: edited.role, kind: edited.kind,
                                                   organisation: edited.organisation, year: edited.year, link: edited.link,
                                                   notes: edited.notes, useInPitches: edited.useInPitches)
            }
        }
        Task { await app.editCredit(id, edited); await settle() }
    }

    private func toggle(_ row: CreditRow) {
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        let use = !row.useInPitches
        withAnimation(.snappy) {
            loader.update { library in
                if let index = library.credits.firstIndex(where: { $0.id == row.id }) { library.credits[index].useInPitches = use }
            }
        }
        Task { await app.useCreditInPitches(row.id, use); await settle() }
    }
}

private struct ProfileEditSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var start: BioProfile
    var save: (BioProfile) -> Void

    var body: some View {
        NavigationStack {
            Form {
                Section("Name") { TextField("Your name as it goes on a pitch", text: $start.name) }
                Section("Short bio") { TextField("Two or three sentences", text: $start.bio, axis: .vertical).lineLimit(3...10) }
                Section("Skills and experience") { TextField("What you do, and for how long", text: $start.skills, axis: .vertical).lineLimit(3...10) }
                Section("Projects and ventures") {
                    TextField("What you've made and run, with links", text: $start.portfolioLinks, axis: .vertical).lineLimit(2...10)
                }
                Section {
                    TextField("e.g. warm, concise, confident", text: $start.tonePreferences, axis: .vertical).lineLimit(1...4)
                } header: {
                    Text("How you sound")
                } footer: {
                    Text("The web app's opportunity profile is the same; edits show in both.")
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle("About you")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { save(start); dismiss() }
                }
            }
        }
    }
}

private struct CreditEditSheet: View {
    @Environment(\.dismiss) private var dismiss
    let title: String
    @State var start: NewCredit
    var save: (NewCredit) -> Void
    @State private var year = ""

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Title", text: $start.title)
                    TextField("Your role", text: $start.role)
                    TextField("Who it was for", text: $start.organisation)
                    Picker("Kind", selection: $start.kind) {
                        ForEach(CreditWords.kinds, id: \.key) { Text($0.label).tag($0.key) }
                    }
                    TextField("Year", text: $year).keyboardType(.numberPad)
                }
                Section {
                    TextField("Link (optional)", text: $start.link).keyboardType(.URL)
                        .textInputAutocapitalization(.never).autocorrectionDisabled()
                    TextField("Notes (optional)", text: $start.notes, axis: .vertical).lineLimit(2...6)
                }
                Section {
                    Toggle("Use in pitches", isOn: $start.useInPitches)
                } footer: {
                    Text("Turn off to keep it here but leave it out of drafts.")
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle(title)
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        var credit = start
                        credit.title = credit.title.trimmingCharacters(in: .whitespacesAndNewlines)
                        credit.year = Self.year(year)
                        save(credit)
                        dismiss()
                    }
                    .disabled(start.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
            .onAppear { year = start.year.map(String.init) ?? "" }
        }
    }

    /// A plausible year, or none.
    static func year(_ text: String) -> Int? {
        guard let value = Int(text.trimmingCharacters(in: .whitespaces)), (1950...2100).contains(value) else { return nil }
        return value
    }
}
