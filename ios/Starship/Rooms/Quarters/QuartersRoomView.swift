import SwiftUI

/// The Quarters: home, family and life admin, one section at a time so none of it is overwhelming.
/// "Pressing" gathers what's due soon or overdue from every section. Opens from cache; every tap works offline.
struct QuartersRoomView: View {
    @Environment(AppModel.self) var app
    @State var loader = ScreenLoader<QuartersScreen>(key: "quarters", path: "api/v2/quarters")
    @State private var section: QuartersSection = .pressing
    @State private var editing: AdminRecord?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                sectionPicker
                if let screen = loader.value {
                    switch section {
                    case .pressing: pressingCard(screen)
                    case .admin: adminSection(screen)
                    case .people:
                        if let people = screen.people {
                            QuartersPeopleView(loader: loader, people: people)
                        } else {
                            Card { Text("Pull down to load family and friends.").foregroundStyle(Theme.Palette.textSecondary) }
                        }
                    case .partner:
                        if let partner = screen.partner {
                            QuartersPartnerView(loader: loader, partner: partner, dates: screen.people?.dates ?? [],
                                                catchup: screen.people?.catchup ?? [])
                        } else {
                            Card { Text("Pull down to load date nights.").foregroundStyle(Theme.Palette.textSecondary) }
                        }
                    case .kids:
                        if let kids = screen.kids {
                            QuartersKidsView(loader: loader, kids: kids, kinds: screen.kinds) { editing = $0 }
                        } else {
                            Card { Text("Pull down to load the kids.").foregroundStyle(Theme.Palette.textSecondary) }
                        }
                    case .trips:
                        if let trips = screen.trips {
                            QuartersTripsView(loader: loader, trips: trips)
                        } else {
                            Card { Text("Pull down to load trips.").foregroundStyle(Theme.Palette.textSecondary) }
                        }
                    case .home:
                        if let home = screen.home {
                            QuartersHomeView(loader: loader, home: home)
                        } else {
                            Card { Text("Pull down to load the home section.").foregroundStyle(Theme.Palette.textSecondary) }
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
        .task { await loader.load(using: app) }
        .navigationTitle("Quarters")
        .toolbarTitleDisplayMode(.large)
        .sheet(item: $editing) { row in editor(row) }
    }

    private func editor(_ row: AdminRecord) -> AdminEditorView {
        let saved = loader.value?.admin.contains { $0.key == row.key } ?? false
        let removing: ((AdminRecord) -> Void)? = saved ? { remove($0) } : nil
        return AdminEditorView(row: row, kinds: loader.value?.kinds ?? [], save: { save($0) }, remove: removing)
    }

    // MARK: Sections

    private var sectionPicker: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: Theme.Space.s) {
                ForEach(QuartersSection.allCases) { item in
                    Button { section = item } label: {
                        Label(item == .partner ? loader.value?.partner?.person?.name ?? item.title : item.title, systemImage: item.symbol)
                            .font(Theme.Font.caption)
                            .padding(.horizontal, 12).padding(.vertical, 8)
                            .foregroundStyle(section == item ? Theme.Palette.background : Theme.Palette.textPrimary)
                            .background(section == item ? Theme.Palette.accent : Theme.Palette.surface, in: Capsule())
                    }
                    .buttonStyle(.plain)
                    .accessibilityAddTraits(section == item ? .isSelected : [])
                }
            }
        }
    }

    private func pressingCard(_ screen: QuartersScreen) -> some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                SectionTitle(text: "Pressing")
                if screen.pressing.isEmpty {
                    Text(screen.admin.isEmpty && (screen.home?.jobs.isEmpty ?? true) && (screen.people?.people.isEmpty ?? true) ? "Nothing here yet. Add home jobs in Home, your people in People, and renewals, appointments and documents in Life admin."
                                              : "Nothing pressing. Enjoy it.")
                        .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                    if screen.admin.isEmpty && (screen.home?.jobs.isEmpty ?? true) && (screen.people?.people.isEmpty ?? true) {
                        HStack(spacing: Theme.Space.m) {
                            Button("Home") { section = .home }
                            Button("People") { section = .people }
                            Button("Life admin") { section = .admin }
                        }
                        .font(Theme.Font.bodyStrong).tint(Theme.Palette.accent)
                    }
                }
                ForEach(screen.pressing) { item in
                    HStack(alignment: .top, spacing: Theme.Space.s) {
                        Image(systemName: Self.symbol(item))
                            .foregroundStyle(item.overdue ? Theme.Palette.badge : Theme.Palette.accent)
                            .frame(width: 24)
                        VStack(alignment: .leading, spacing: 2) {
                            Button {
                                if item.section == "home" {
                                    section = .home
                                } else if item.section == "people" {
                                    section = .people
                                } else if item.section == "partner" {
                                    section = .partner
                                } else if item.section == "trips" {
                                    section = .trips
                                } else if let row = screen.admin.first(where: { $0.id == item.id }) {
                                    editing = row
                                }
                            } label: {
                                Text(item.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                                    .multilineTextAlignment(.leading)
                            }
                            .buttonStyle(.plain)
                            Text([item.when, item.person].filter { !$0.isEmpty }.joined(separator: " · "))
                                .font(Theme.Font.caption)
                                .foregroundStyle(item.overdue ? Theme.Palette.badge : Theme.Palette.textSecondary)
                        }
                        Spacer()
                        if item.kind != "warranty" && item.section != "trips" {
                        Button { pressingDone(item) } label: {
                            Label("Done", systemImage: "checkmark")
                                .font(Theme.Font.caption)
                                .padding(.horizontal, 10).padding(.vertical, 6)
                                .foregroundStyle(Theme.Palette.background)
                                .background(Theme.Palette.accent, in: Capsule())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Done: \(item.title)")
                        }
                    }
                }
            }
        }
    }

    @ViewBuilder
    private func adminSection(_ screen: QuartersScreen) -> some View {
        ForEach(screen.kinds) { kind in
            let rows = screen.admin.filter { $0.kind == kind.key }
            Card {
                VStack(alignment: .leading, spacing: Theme.Space.s) {
                    HStack {
                        SectionTitle(text: kind.label)
                        Spacer()
                        Button("Add", systemImage: "plus") { editing = .blank(kind: kind.key, warnDays: kind.warnDays) }
                            .font(Theme.Font.caption).tint(Theme.Palette.accent)
                            .accessibilityLabel("Add to \(kind.label)")
                    }
                    if rows.isEmpty {
                        Text(AdminRow.empty(kind.key)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                    ForEach(rows, id: \.key) { row in
                        Button { editing = row } label: { AdminRow(row: row) }
                            .buttonStyle(.plain)
                            .contextMenu {
                                if row.status == "open" && row.kind != "document" {
                                    Button("Done", systemImage: "checkmark") { done(row.key) }
                                }
                                Button("Remove", systemImage: "trash", role: .destructive) { remove(row) }
                            }
                    }
                }
            }
        }
    }

    // MARK: Actions (each is Marcus's own tap)

    private func save(_ row: AdminRecord) {
        loader.update { screen in
            var row = row
            row.pressing = QuartersDay.pressing(row)
            if let index = screen.admin.firstIndex(where: { $0.clientId == row.clientId && !row.clientId.isEmpty || ($0.id != nil && $0.id == row.id) }) {
                screen.admin[index] = row
            } else {
                screen.admin.append(row)
            }
        }
        Task { await app.saveAdmin(row); settle() }
    }

    private func done(_ key: String) {
        loader.update { screen in
            guard let index = screen.admin.firstIndex(where: { $0.key == key }) else { return }
            var row = screen.admin[index]
            if row.repeatMonths > 0, let due = row.due {
                row.due = QuartersDay.rolled(due, months: row.repeatMonths)
            } else {
                row.status = "done"
            }
            row.pressing = QuartersDay.pressing(row)
            screen.admin[index] = row
            screen.pressing.removeAll { String($0.id) == key || $0.id == row.id }
        }
        Task { await app.adminDone(key); settle() }
    }

    static func symbol(_ item: PressingItem) -> String {
        switch item.kind {
        case "job": "wrench.and.screwdriver.fill"
        case "warranty": "shield.lefthalf.filled"
        case "catchup": "person.fill"
        case "gathering": "fork.knife"
        case "datenight": "heart.fill"
        case "breakday": "sun.max.fill"
        case "trip": "airplane"
        case "packing": "suitcase.fill"
        case "birthday", "anniversary", "other": QuartersPeopleView.symbol(item.kind)
        default: AdminRow.symbol(item.kind)
        }
    }

    private func pressingDone(_ item: PressingItem) {
        if item.section == "people" { return peopleDone(item) }
        if item.section == "partner" { return partnerDone(item) }
        guard item.section == "home" else { return done(String(item.id)) }
        loader.update { screen in
            screen.pressing.removeAll { $0.key == item.key }
            if let index = screen.home?.jobs.firstIndex(where: { $0.id == item.id }) {
                screen.home?.jobs[index].pressing = false
                screen.home?.jobs[index].when = ""
            }
        }
        Task { await app.homeJobDone(String(item.id)); settle() }
    }

    /// Done from Pressing for people: in touch today, sorted for this year, or it happened.
    private func peopleDone(_ item: PressingItem) {
        let kind = item.kind == "catchup" ? "people" : item.kind == "gathering" ? "gatherings" : "dates"
        loader.update { screen in
            screen.pressing.removeAll { $0.key == item.key }
            guard var people = screen.people else { return }
            if let index = people.people.firstIndex(where: { $0.id == item.id }), kind == "people" {
                people.people[index].catchupDue = false
                people.people[index].inTouch = "In touch today"
            }
            if let index = people.dates.firstIndex(where: { $0.id == item.id }), kind == "dates" { people.dates[index].done = true }
            if let index = people.gatherings.firstIndex(where: { $0.id == item.id }), kind == "gatherings" { people.gatherings[index].status = "done" }
            screen.people = people
        }
        Task { await app.quartersTick(kind, String(item.id)); settle() }
    }

    /// Done from Pressing for her: a date night happened today, or a break day is planned on the next free weekend day.
    private func partnerDone(_ item: PressingItem) {
        loader.update { screen in
            screen.pressing.removeAll { $0.key == item.key }
            if item.kind == "datenight" {
                screen.partner?.dateDue = false
                screen.partner?.dateWords = "Last one today"
            } else {
                screen.partner?.breakDue = false
                screen.partner?.breakWords = "Planning it…"
            }
        }
        Task {
            if item.kind == "datenight" { await app.bookDateNight(day: nil, idea: nil, done: true) } else { await app.planBreakDay() }
            settle()
        }
    }

    private func remove(_ row: AdminRecord) {
        loader.update { screen in
            screen.admin.removeAll { $0.key == row.key }
            screen.pressing.removeAll { $0.id == row.id }
        }
        Task { await app.removeAdmin(row.key); settle() }
    }

    private func settle() {
        Task { if app.pendingWrites == 0 { await loader.refresh(using: app) } }
    }
}

enum QuartersSection: String, CaseIterable, Identifiable {
    case pressing, home, people, partner, kids, trips, admin
    var id: String { rawValue }
    var title: String {
        switch self {
        case .pressing: "Pressing"
        case .people: "People"
        case .partner: "Date night"
        case .kids: "Kids"
        case .trips: "Trips"
        case .home: "Home"
        case .admin: "Life admin"
        }
    }
    var symbol: String {
        switch self {
        case .pressing: "exclamationmark.circle"
        case .home: "house"
        case .people: "person.2"
        case .partner: "heart"
        case .kids: "figure.and.child.holdinghands"
        case .trips: "airplane"
        case .admin: "doc.text"
        }
    }
}

/// One life admin line: what, for whom, and when.
struct AdminRow: View {
    let row: AdminRecord

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: Self.symbol(row.kind))
                .foregroundStyle(row.pressing ? Theme.Palette.accent : Theme.Palette.textSecondary)
                .frame(width: 24)
            VStack(alignment: .leading, spacing: 2) {
                Text(row.title).font(Theme.Font.bodyStrong)
                    .foregroundStyle(row.status == "done" ? Theme.Palette.textSecondary : Theme.Palette.textPrimary)
                    .strikethrough(row.status == "done")
                    .multilineTextAlignment(.leading)
                Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(2)
            }
            Spacer(minLength: 0)
            Image(systemName: "chevron.right").font(.caption).foregroundStyle(Theme.Palette.textSecondary)
        }
        .contentShape(Rectangle())
    }

    private var detail: String {
        var bits: [String] = []
        if !row.person.isEmpty { bits.append(row.person) }
        if row.kind == "document" {
            bits.append(row.keptAt.isEmpty ? "Where is it kept?" : row.keptAt)
        } else if row.status == "done" {
            bits.append("Done")
        } else if !row.when.isEmpty {
            bits.append(row.when)
        } else if let due = QuartersDay.date(row.due) {
            bits.append(due.formatted(.dateTime.day().month(.abbreviated).year()))
        }
        if row.repeatMonths > 0 { bits.append(AdminEditorView.repeatLabel(row.repeatMonths)) }
        if row.kind == "appointment" && !row.place.isEmpty { bits.append(row.place) }
        return bits.joined(separator: " · ")
    }

    static func symbol(_ kind: String) -> String {
        switch kind {
        case "renewal": "arrow.clockwise.circle.fill"
        case "appointment": "stethoscope"
        case "enrolment": "graduationcap.fill"
        case "document": "doc.text.fill"
        default: "calendar"
        }
    }

    static func empty(_ kind: String) -> String {
        switch kind {
        case "renewal": "Car rego, insurance, licence, passports."
        case "appointment": "Doctor, dentist, the hairdresser."
        case "enrolment": "Kinder, school, swimming lessons."
        default: "Birth certificates, wills, the house papers: where each is kept."
        }
    }
}
