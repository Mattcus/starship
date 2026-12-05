import Contacts
import ContactsUI
import SwiftUI

/// The contact book, shared by the Shuttle and Comms. Opens from cache; adding works offline.
struct ContactsView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<ContactBook>(key: "contacts", path: "api/v2/contacts")
    @State private var query = ""
    @State private var adding = false
    @State private var picking = false
    @State private var broughtIn: Int?

    private var shown: [ContactRow] {
        let all = loader.value?.contacts ?? []
        let words = query.trimmingCharacters(in: .whitespaces)
        guard !words.isEmpty else { return all }
        return all.filter { row in
            [row.name, row.organisation, row.role, row.field].compactMap { $0 }.contains { $0.localizedCaseInsensitiveContains(words) }
        }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let broughtIn {
                    Label(broughtIn == 1 ? "1 person brought in" : "\(broughtIn) people brought in", systemImage: "checkmark.circle.fill")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.success)
                }
                if let book = loader.value {
                    if book.contacts.isEmpty {
                        Card {
                            Text("No contacts yet").font(Theme.Font.heading)
                            Text("Add clients, collaborators, press and peers by hand, or bring them in from your iPhone's Contacts. Notes you add here stay in Starship.")
                                .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                            Button { picking = true } label: { Label("Bring in from Contacts", systemImage: "person.crop.circle.badge.plus") }
                                .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
                        }
                    } else {
                        Card {
                            ForEach(Array(shown.enumerated()), id: \.element.id) { index, row in
                                if index > 0 { Divider().overlay(Theme.Palette.textFaint) }
                                ContactRowView(row: row)
                            }
                            if shown.isEmpty { Text("No one matches.").foregroundStyle(Theme.Palette.textSecondary) }
                        }
                    }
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
        .searchable(text: $query, prompt: "Name, organisation or role")
        .navigationTitle("Contacts")
        .toolbarTitleDisplayMode(.large)
        .toolbar {
            Menu {
                Button("Add by hand", systemImage: "square.and.pencil") { adding = true }
                Button("Bring in from Contacts", systemImage: "person.crop.circle.badge.plus") { picking = true }
            } label: {
                Label("Add", systemImage: "plus")
            }
        }
        .sheet(isPresented: $adding) {
            ContactEditSheet(title: "Add contact", start: NewContact()) { new in add([new]) }
        }
        .background(AppleContactPicker(isPresented: $picking) { people in
            add(people)
            broughtIn = people.count
        })
        .task { await loader.load(using: app) }
    }

    private func add(_ people: [NewContact]) {
        for person in people {
            loader.update { $0 = $0.adding(person, localId: AppModel.localId()) }
        }
        Task {
            for person in people { await app.addContact(person) }
            if app.pendingWrites == 0 { await loader.refresh(using: app) }
        }
    }
}

struct ContactRowView: View {
    let row: ContactRow

    var body: some View {
        let content = HStack(spacing: Theme.Space.s) {
            Initials(name: row.name)
            VStack(alignment: .leading, spacing: 2) {
                Text(row.name).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                if let line = ContactWords.subtitle(organisation: row.organisation, role: row.role) {
                    Text(line).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(1)
                }
                Text(ContactWords.lastInTouch(row.lastContacted)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
            Spacer(minLength: 0)
            if let count = row.opportunities, count > 0 {
                Label("\(count)", systemImage: "airplane.departure").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    .accessibilityLabel("\(count) opportunities")
            }
        }
        .contentShape(Rectangle())

        if row.id > 0 {
            NavigationLink(value: ContactRoute.value(row.id)) { content }.buttonStyle(.plain)
        } else {
            content.opacity(0.6).accessibilityHint("Waiting to reach the ship")
        }
    }
}

/// A round badge with someone's initials.
struct Initials: View {
    let name: String
    var size: CGFloat = 40

    var body: some View {
        let letters = Self.letters(name)
        Text(letters.isEmpty ? "?" : letters)
            .font(.system(size: size * 0.38, weight: .bold, design: .rounded))
            .foregroundStyle(Theme.Palette.textPrimary)
            .frame(width: size, height: size)
            .background(Theme.Palette.surfaceRaised, in: Circle())
            .accessibilityHidden(true)
    }

    /// First and last name ("Hank M. Zakroff" → "HZ"); one word gives one letter.
    static func letters(_ name: String) -> String {
        let words = name.split(separator: " ").filter { $0.first?.isLetter == true }
        let picked = words.count > 1 ? [words.first!, words.last!] : words
        return picked.compactMap(\.first).map(String.init).joined().uppercased()
    }
}

/// Add or edit a person. Only the fields shown are kept in Starship; nothing goes back to Apple Contacts.
struct ContactEditSheet: View {
    @Environment(\.dismiss) private var dismiss
    let title: String
    @State var start: NewContact
    var save: (NewContact) -> Void

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Name", text: $start.name).textContentType(.name)
                    TextField("Organisation", text: $start.organisation).textContentType(.organizationName)
                    TextField("Role", text: $start.role).textContentType(.jobTitle)
                    TextField("Field (e.g. games, film, music)", text: $start.field)
                    Picker("Kind", selection: $start.contactType) {
                        ForEach(ContactWords.kinds, id: \.key) { Text($0.label).tag($0.key) }
                    }
                }
                Section {
                    TextField("Email", text: $start.email)
                        .keyboardType(.emailAddress).textInputAutocapitalization(.never).autocorrectionDisabled()
                }
                Section("Notes") {
                    TextField("How you know them, what they're working on", text: $start.notes, axis: .vertical).lineLimit(2...8)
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
                        var person = start
                        person.name = person.name.trimmingCharacters(in: .whitespacesAndNewlines)
                        save(person)
                        dismiss()
                    }
                    .disabled(start.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
        }
    }
}

/// Apple's contact picker: Marcus picks people, and only those are shared with the app. No Contacts permission is needed.
struct AppleContactPicker: UIViewControllerRepresentable {
    @Binding var isPresented: Bool
    var picked: ([NewContact]) -> Void

    func makeCoordinator() -> Coordinator { Coordinator(self) }
    func makeUIViewController(context: Context) -> UIViewController { UIViewController() }

    func updateUIViewController(_ host: UIViewController, context: Context) {
        context.coordinator.parent = self
        guard isPresented, host.presentedViewController == nil else { return }
        let picker = CNContactPickerViewController()
        picker.delegate = context.coordinator
        DispatchQueue.main.async { host.present(picker, animated: true) }
    }

    final class Coordinator: NSObject, CNContactPickerDelegate {
        var parent: AppleContactPicker
        init(_ parent: AppleContactPicker) { self.parent = parent }

        func contactPickerDidCancel(_ picker: CNContactPickerViewController) {
            parent.isPresented = false
        }

        func contactPicker(_ picker: CNContactPickerViewController, didSelect contacts: [CNContact]) {
            parent.isPresented = false
            let people = contacts.compactMap(Self.person)
            if !people.isEmpty { parent.picked(people) }
        }

        static func person(_ contact: CNContact) -> NewContact? {
            let name = CNContactFormatter.string(from: contact, style: .fullName)
                ?? [contact.givenName, contact.familyName].filter { !$0.isEmpty }.joined(separator: " ")
            let shown = name.isEmpty ? contact.organizationName : name
            guard !shown.trimmingCharacters(in: .whitespaces).isEmpty else { return nil }
            var person = NewContact()
            person.name = shown
            person.organisation = name.isEmpty ? "" : contact.organizationName
            person.role = contact.jobTitle
            person.email = (contact.emailAddresses.first?.value as String?) ?? ""
            person.links = contact.urlAddresses.map { $0.value as String }
            person.clientId = "apple:\(contact.identifier)"
            return person
        }
    }
}
