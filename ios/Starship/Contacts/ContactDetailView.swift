import SwiftUI

/// One person: who they are, when you were last in touch, notes, and their opportunities.
struct ContactDetailView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.openURL) private var openURL
    let id: Int
    @State private var loader: ScreenLoader<ContactDetail>
    @State private var editing = false

    init(id: Int) {
        self.id = id
        _loader = State(initialValue: ScreenLoader(key: "contact.\(id)", path: "api/v2/contacts/\(id)"))
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let person = loader.value {
                    content(person)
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
        .navigationTitle(loader.value?.name ?? "Contact")
        .toolbarTitleDisplayMode(.inline)
        .toolbar { Button("Edit") { editing = true }.disabled(loader.value == nil) }
        .sheet(isPresented: $editing) {
            if let person = loader.value {
                ContactEditSheet(title: "Edit contact", start: Self.form(person)) { edited in save(person, edited) }
            }
        }
        .task { await loader.load(using: app) }
    }

    @ViewBuilder private func content(_ person: ContactDetail) -> some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            HStack(spacing: Theme.Space.m) {
                Initials(name: person.name, size: 56)
                VStack(alignment: .leading, spacing: 3) {
                    Text(person.name).font(Theme.Font.title).fixedSize(horizontal: false, vertical: true)
                    if let line = ContactWords.subtitle(organisation: person.organisation, role: person.role) {
                        Text(line).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                    HStack(spacing: Theme.Space.s) {
                        Text(ContactWords.kind(person.kind)).font(Theme.Font.badge).foregroundStyle(Theme.Palette.accent)
                        if let field = person.field, !field.isEmpty { Text(field).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary) }
                        if person.fromApple == true {
                            Label("From Contacts", systemImage: "person.crop.circle").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                        }
                    }
                }
            }
            Text(ContactWords.lastInTouch(person.lastContacted)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            if let email = person.email, !email.isEmpty, let url = URL(string: "mailto:\(email)") {
                Button { openURL(url) } label: { Label(email, systemImage: "envelope") }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).buttonStyle(.plain)
            }
            ForEach(person.links ?? [], id: \.self) { link in
                if let url = URL(string: link), url.scheme?.hasPrefix("http") == true {
                    Button { openURL(url) } label: { Label(url.host() ?? link, systemImage: "link") }
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).buttonStyle(.plain)
                }
            }
        }

        Button {
            UINotificationFeedbackGenerator().notificationOccurred(.success)
            let now = Date.now
            withAnimation(.snappy) { loader.update { $0.lastContacted = now.formatted(.iso8601) } }
            Task { await app.markContacted(id, at: now); await settle() }
        } label: {
            Label("In touch today", systemImage: "hand.wave.fill")
                .font(Theme.Font.bodyStrong).frame(maxWidth: .infinity).padding(.vertical, 12)
                .foregroundStyle(Theme.Palette.background)
                .background(Theme.Palette.accent, in: RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
        }
        .buttonStyle(.plain)

        if let notes = person.notes, !notes.isEmpty {
            Card {
                SectionTitle(text: "Notes")
                Text(notes).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary).textSelection(.enabled)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }

        if let list = person.opportunityList, !list.isEmpty {
            Card {
                SectionTitle(text: "Opportunities")
                ForEach(list) { item in
                    NavigationLink(value: OpportunityRoute.value(item.id)) {
                        HStack {
                            Image(systemName: Pipeline.symbol(item.phoneStage)).foregroundStyle(Theme.Palette.accent).frame(width: 24)
                            Text(item.title).font(Theme.Font.body).lineLimit(2)
                            Spacer()
                            Text(item.stageLabel).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                }
            }
        }
    }

    private func settle() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    static func form(_ person: ContactDetail) -> NewContact {
        var form = NewContact()
        form.name = person.name
        form.organisation = person.organisation ?? ""
        form.role = person.role ?? ""
        form.field = person.field ?? ""
        form.contactType = person.kind ?? "other"
        form.email = person.email ?? ""
        form.notes = person.notes ?? ""
        return form
    }

    /// Only what changed goes to the ship.
    static func changes(from before: NewContact, to after: NewContact) -> ContactEdit {
        ContactEdit(name: after.name != before.name ? after.name : nil,
                    organisation: after.organisation != before.organisation ? after.organisation : nil,
                    role: after.role != before.role ? after.role : nil,
                    field: after.field != before.field ? after.field : nil,
                    contactType: after.contactType != before.contactType ? after.contactType : nil,
                    email: after.email != before.email ? after.email : nil,
                    notes: after.notes != before.notes ? after.notes : nil)
    }

    private func save(_ person: ContactDetail, _ edited: NewContact) {
        let change = Self.changes(from: Self.form(person), to: edited)
        withAnimation(.snappy) {
            loader.update { shown in
                shown.name = edited.name
                shown.organisation = edited.organisation
                shown.role = edited.role
                shown.field = edited.field
                shown.kind = edited.contactType
                shown.email = edited.email
                shown.notes = edited.notes
            }
        }
        Task { await app.editContact(id, change); await settle() }
    }
}

/// Pick who an opportunity is with, from the contact book.
struct ContactChooser: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State private var loader = ScreenLoader<ContactBook>(key: "contacts", path: "api/v2/contacts")
    @State private var query = ""
    let current: Int?
    var choose: (ContactRow?) -> Void

    private var shown: [ContactRow] {
        let all = (loader.value?.contacts ?? []).filter { $0.id > 0 }
        let words = query.trimmingCharacters(in: .whitespaces)
        return words.isEmpty ? all : all.filter { $0.name.localizedCaseInsensitiveContains(words) || ($0.organisation ?? "").localizedCaseInsensitiveContains(words) }
    }

    var body: some View {
        NavigationStack {
            List {
                if current != nil {
                    Button("No one", systemImage: "person.crop.circle.badge.xmark") { choose(nil); dismiss() }
                        .foregroundStyle(Theme.Palette.warning)
                }
                ForEach(shown) { row in
                    Button {
                        choose(row)
                        dismiss()
                    } label: {
                        HStack {
                            Initials(name: row.name, size: 32)
                            VStack(alignment: .leading) {
                                Text(row.name).foregroundStyle(Theme.Palette.textPrimary)
                                if let line = ContactWords.subtitle(organisation: row.organisation, role: row.role) {
                                    Text(line).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                                }
                            }
                            Spacer()
                            if row.id == current { Image(systemName: "checkmark").foregroundStyle(Theme.Palette.accent) }
                        }
                    }
                }
                if loader.value != nil, shown.isEmpty {
                    Text("No contacts yet. Add them from Contacts in the Shuttle.").foregroundStyle(Theme.Palette.textSecondary)
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .searchable(text: $query)
            .navigationTitle("Who's it with?")
            .toolbarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
            .task { await loader.load(using: app) }
        }
    }
}
