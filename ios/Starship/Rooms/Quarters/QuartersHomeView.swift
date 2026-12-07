import SwiftUI

/// The Quarters' home section: jobs that come round, one shopping list (with the Kitchen's groceries),
/// projects, the house wishlist and warranties. Every tap is Marcus's own and works offline.
struct QuartersHomeView: View {
    @Environment(AppModel.self) var app
    let loader: ScreenLoader<QuartersScreen>
    let home: QuartersHome
    @State private var job: HomeJobRecord?
    @State private var project: HomeProjectRecord?
    @State private var wish: WishRecord?
    @State private var warranty: WarrantyRecord?
    @State private var newLine = ""

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.m) {
            jobsCard
            shoppingCard
            projectsCard
            wishesCard
            warrantiesCard
        }
        .sheet(item: $job) { row in
            HomeJobEditor(row: row, every: home.every, isNew: !home.jobs.contains { $0.key == row.key },
                          save: { save("jobs", $0) }, remove: { remove("jobs", $0.key) })
        }
        .sheet(item: $project) { row in
            ProjectEditor(row: row, isNew: !home.projects.contains { $0.key == row.key },
                          save: { save("projects", $0) }, remove: { remove("projects", $0.key) })
        }
        .sheet(item: $wish) { row in
            WishEditor(row: row, isNew: !home.wishes.contains { $0.key == row.key },
                       save: { save("wishes", $0) }, remove: { remove("wishes", $0.key) })
        }
        .sheet(item: $warranty) { row in
            WarrantyEditor(row: row, isNew: !home.warranties.contains { $0.key == row.key },
                           save: { save("warranties", $0) }, remove: { remove("warranties", $0.key) })
        }
    }

    // MARK: Cards

    private var jobsCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                header("Jobs", add: "Add a job") { job = .blank() }
                if home.jobs.isEmpty {
                    hint("Bin night, mowing, filters, gutters, smoke alarms. Done rolls each one on.")
                }
                ForEach(home.jobs, id: \.key) { row in
                    HStack(spacing: Theme.Space.s) {
                        Button { job = row } label: {
                            line(symbol: row.eveningBefore ? "trash.fill" : "wrench.and.screwdriver.fill", title: row.title,
                                 detail: [row.when, row.every].filter { !$0.isEmpty }.joined(separator: " · "), lit: row.pressing)
                        }
                        .buttonStyle(.plain)
                        if row.pressing {
                            Button { jobDone(row) } label: { pill("Done") }
                                .buttonStyle(.plain)
                                .accessibilityLabel("Done: \(row.title)")
                        }
                    }
                }
            }
        }
    }

    private var shoppingCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                HStack {
                    SectionTitle(text: "Shopping")
                    Spacer()
                    if home.shopping.contains(where: \.ticked) || home.groceries.contains(where: \.ticked) {
                        Button("Clear ticked") { clearTicked() }.font(Theme.Font.caption).tint(Theme.Palette.accent)
                    }
                }
                HStack {
                    TextField("Add to the house list", text: $newLine)
                        .submitLabel(.done)
                        .onSubmit(addLine)
                    Button("Add", systemImage: "plus.circle.fill", action: addLine)
                        .labelStyle(.iconOnly).font(.title3).tint(Theme.Palette.accent)
                        .disabled(newLine.trimmingCharacters(in: .whitespaces).isEmpty)
                }
                ForEach(home.shopping, id: \.key) { line in
                    tickRow(line.name, line.amount, ticked: line.ticked) { tickShopping(line) }
                }
                if !home.groceries.isEmpty {
                    Text("Groceries").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).padding(.top, Theme.Space.xs)
                    ForEach(home.groceries) { line in
                        tickRow(line.name, line.amount, ticked: line.ticked) { tickGrocery(line) }
                    }
                }
            }
        }
    }

    private var projectsCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                header("Projects", add: "Add a project") { project = .blank() }
                if home.projects.isEmpty {
                    hint("Painting, a new shelf, the garden: a few steps each.")
                }
                ForEach(home.projects, id: \.key) { row in
                    Button { project = row } label: {
                        line(symbol: row.status == "done" ? "checkmark.seal.fill" : "hammer.fill", title: row.title,
                             detail: projectDetail(row), lit: false, done: row.status == "done")
                    }
                    .buttonStyle(.plain)
                }
            }
        }
    }

    private var wishesCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                header("Wishlist", add: "Add to the wishlist") { wish = .blank() }
                if home.wishes.isEmpty {
                    hint("Things for the house, with a price. One tap makes a savings goal.")
                }
                ForEach(home.wishes, id: \.key) { row in
                    HStack(spacing: Theme.Space.s) {
                        Button { wish = row } label: {
                            line(symbol: row.status == "got" ? "checkmark.circle.fill" : "star.fill", title: row.title,
                                 detail: wishDetail(row), lit: false, done: row.status == "got")
                        }
                        .buttonStyle(.plain)
                        if row.goalId == nil, row.priceCents != nil, row.status == "wanted" {
                            Button { saveFor(row) } label: { pill("Save for it", prominent: false) }
                                .buttonStyle(.plain)
                                .accessibilityLabel("Make a savings goal for \(row.title)")
                        }
                    }
                }
            }
        }
    }

    private var warrantiesCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                header("Warranties and manuals", add: "Add a warranty") { warranty = .blank() }
                if home.warranties.isEmpty {
                    hint("The item, where it came from, when cover ends, and a link to the manual or receipt.")
                }
                ForEach(home.warranties, id: \.key) { row in
                    Button { warranty = row } label: {
                        line(symbol: "shield.lefthalf.filled", title: row.item,
                             detail: [row.boughtAt, row.when].filter { !$0.isEmpty }.joined(separator: " · "), lit: false, done: row.expired)
                    }
                    .buttonStyle(.plain)
                }
            }
        }
    }

    // MARK: Pieces

    private func header(_ title: String, add label: String, _ action: @escaping () -> Void) -> some View {
        HStack {
            SectionTitle(text: title)
            Spacer()
            Button("Add", systemImage: "plus", action: action)
                .font(Theme.Font.caption).tint(Theme.Palette.accent)
                .accessibilityLabel(label)
        }
    }

    private func hint(_ text: String) -> some View {
        Text(text).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
    }

    private func line(symbol: String, title: String, detail: String, lit: Bool, done: Bool = false) -> some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: symbol)
                .foregroundStyle(lit ? Theme.Palette.accent : Theme.Palette.textSecondary)
                .frame(width: 24)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(Theme.Font.bodyStrong)
                    .foregroundStyle(done ? Theme.Palette.textSecondary : Theme.Palette.textPrimary)
                    .strikethrough(done)
                    .multilineTextAlignment(.leading)
                if !detail.isEmpty {
                    Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(2)
                }
            }
            Spacer(minLength: 0)
        }
        .contentShape(Rectangle())
    }

    private func pill(_ title: String, prominent: Bool = true) -> some View {
        Text(title)
            .font(Theme.Font.caption)
            .padding(.horizontal, 10).padding(.vertical, 6)
            .foregroundStyle(prominent ? Theme.Palette.background : Theme.Palette.textPrimary)
            .background(prominent ? Theme.Palette.accent : Theme.Palette.surface, in: Capsule())
    }

    private func tickRow(_ name: String, _ amount: String, ticked: Bool, _ toggle: @escaping () -> Void) -> some View {
        Button(action: toggle) {
            HStack(spacing: Theme.Space.s) {
                Image(systemName: ticked ? "checkmark.circle.fill" : "circle")
                    .foregroundStyle(ticked ? Theme.Palette.accent : Theme.Palette.textSecondary)
                Text(name).strikethrough(ticked)
                    .foregroundStyle(ticked ? Theme.Palette.textSecondary : Theme.Palette.textPrimary)
                Spacer()
                if !amount.isEmpty {
                    Text(amount).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(ticked ? .isSelected : [])
    }

    private func projectDetail(_ row: HomeProjectRecord) -> String {
        var bits: [String] = []
        if !row.steps.isEmpty { bits.append("\(row.doneSteps) of \(row.steps.count) steps") }
        if row.status != "done", !row.nextStep.isEmpty { bits.append("Next: \(row.nextStep)") }
        if let budget = row.budgetCents { bits.append(Dollars.label(budget)) }
        return bits.joined(separator: " · ")
    }

    private func wishDetail(_ row: WishRecord) -> String {
        var bits: [String] = []
        if let price = row.priceCents { bits.append(Dollars.label(price)) }
        if row.goalId != nil { bits.append("Saving: \(Dollars.label(row.savedCents ?? 0)) so far") }
        if row.status == "got" { bits.append("Got it") }
        return bits.joined(separator: " · ")
    }

    // MARK: Actions

    private func change(_ edit: (inout QuartersHome) -> Void) {
        loader.update { screen in
            guard var home = screen.home else { return }
            edit(&home)
            screen.home = home
        }
    }

    private func save<Record: Encodable & Identifiable>(_ kind: String, _ record: Record) {
        change { home in
            switch record {
            case let row as HomeJobRecord: Self.upsert(&home.jobs, row)
            case let row as HomeProjectRecord: Self.upsert(&home.projects, row)
            case let row as WishRecord: Self.upsert(&home.wishes, row)
            case let row as WarrantyRecord: Self.upsert(&home.warranties, row)
            default: break
            }
        }
        Task { await app.saveQuarters(kind, record); settle() }
    }

    static func upsert<Row: Identifiable>(_ rows: inout [Row], _ row: Row) where Row: HasClientId {
        if let index = rows.firstIndex(where: { $0.clientId == row.clientId || ($0.rowId != nil && $0.rowId == row.rowId) }) {
            rows[index] = row
        } else {
            rows.append(row)
        }
    }

    private func remove(_ kind: String, _ key: String) {
        change { home in
            home.jobs.removeAll { kind == "jobs" && $0.key == key }
            home.projects.removeAll { kind == "projects" && $0.key == key }
            home.wishes.removeAll { kind == "wishes" && $0.key == key }
            home.warranties.removeAll { kind == "warranties" && $0.key == key }
        }
        Task { await app.removeQuarters(kind, key); settle() }
    }

    private func jobDone(_ row: HomeJobRecord) {
        change { home in
            guard let index = home.jobs.firstIndex(where: { $0.key == row.key }) else { return }
            home.jobs[index].pressing = false
            home.jobs[index].when = ""
        }
        loader.update { $0.pressing.removeAll { $0.section == "home" && $0.kind == "job" && $0.id == row.id } }
        Task { await app.homeJobDone(row.key); settle() }
    }

    private func saveFor(_ row: WishRecord) {
        change { home in
            guard let index = home.wishes.firstIndex(where: { $0.key == row.key }) else { return }
            home.wishes[index].goalId = -1  // shows as saving until the ship says which goal
            home.wishes[index].savedCents = 0
        }
        Task { await app.saveForWish(row.key); settle() }
    }

    private func addLine() {
        let name = newLine.trimmingCharacters(in: .whitespaces)
        guard !name.isEmpty else { return }
        let line = ShoppingLine(id: nil, clientId: UUID().uuidString, name: name, amount: "", ticked: false)
        newLine = ""
        change { $0.shopping.insert(line, at: 0) }
        Task { await app.addShopping(line); settle() }
    }

    private func tickShopping(_ line: ShoppingLine) {
        change { home in
            guard let index = home.shopping.firstIndex(where: { $0.key == line.key }) else { return }
            home.shopping[index].ticked.toggle()
        }
        Task { await app.changeShopping(line.key, ticked: !line.ticked); settle() }
    }

    private func tickGrocery(_ line: GroceryLine) {
        change { home in
            guard let index = home.groceries.firstIndex(where: { $0.id == line.id }) else { return }
            home.groceries[index].ticked.toggle()
        }
        Task { await app.changeGrocery(line.id, ticked: !line.ticked); settle() }
    }

    private func clearTicked() {
        let groceries = home.groceries.contains(where: \.ticked)
        change { home in
            home.shopping.removeAll(where: \.ticked)
            home.groceries.removeAll(where: \.ticked)
        }
        Task {
            await app.clearTickedShopping()
            if groceries { await app.clearTickedGroceries() }
            settle()
        }
    }

    private func settle() {
        Task { if app.pendingWrites == 0 { await loader.refresh(using: app) } }
    }
}

/// Records matched by the id the phone made (works offline) or the ship's row id.
protocol HasClientId {
    var clientId: String { get }
    var rowId: Int? { get }
}

extension HomeJobRecord: HasClientId { var rowId: Int? { id } }
extension HomeProjectRecord: HasClientId { var rowId: Int? { id } }
extension WishRecord: HasClientId { var rowId: Int? { id } }
extension WarrantyRecord: HasClientId { var rowId: Int? { id } }
