import SwiftUI

/// The Quarters' trips: each trip is kept like a goal (dates, a budget saved for in the Vault), with a booking checklist,
/// a packing list (his usual one, plus the Stylist's pick for the trip) and an itinerary whose timed items wait in
/// Navigation as ghost blocks he confirms. Every tap is his own; it all works offline and syncs later.
struct QuartersTripsView: View {
    @Environment(AppModel.self) var app
    let loader: ScreenLoader<QuartersScreen>
    let trips: QuartersTrips
    @State private var editingTrip: TripRecord?
    @State private var editingItem: TripItemRecord?

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.m) {
            if trips.trips.isEmpty {
                Card {
                    VStack(alignment: .leading, spacing: Theme.Space.s) {
                        SectionTitle(text: "Trips")
                        QuartersUI.hint("Plan a trip: dates, a budget to save for, what to book and pack, and the plan for each day.")
                        Button("Plan a trip", systemImage: "airplane") { editingTrip = .blank() }
                            .font(Theme.Font.bodyStrong).tint(Theme.Palette.accent)
                    }
                }
            }
            ForEach(trips.trips, id: \.key) { trip in tripCard(trip) }
            if !trips.trips.isEmpty {
                Button("Plan another trip", systemImage: "plus") { editingTrip = .blank() }
                    .font(Theme.Font.caption).tint(Theme.Palette.accent)
            }
            if !trips.past.isEmpty {
                Card {
                    DisclosureGroup("Past trips (\(trips.past.count))") {
                        ForEach(trips.past, id: \.key) { trip in
                            Button { editingTrip = trip } label: {
                                QuartersUI.line(symbol: "suitcase", title: trip.title, detail: trip.summary, lit: false)
                            }
                            .buttonStyle(.plain)
                        }
                    }
                    .font(Theme.Font.caption).tint(Theme.Palette.textSecondary)
                }
            }
        }
        .sheet(item: $editingTrip) { row in
            TripEditor(row: row, climates: trips.climates, isNew: !(trips.trips + trips.past).contains { $0.key == row.key },
                       save: saveTrip, remove: { removeTrip($0) })
        }
        .sheet(item: $editingItem) { row in
            TripItemEditor(row: row, isNew: !allItems.contains { $0.key == row.key }, save: saveItem, remove: { removeItem($0) })
        }
    }

    private var allItems: [TripItemRecord] {
        trips.trips.flatMap { $0.bookings + $0.packing + $0.itinerary }
    }

    // MARK: A trip

    private func tripCard(_ trip: TripRecord) -> some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                HStack(alignment: .firstTextBaseline) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(trip.title).font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
                        if !trip.summary.isEmpty {
                            Text(trip.summary).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        }
                    }
                    Spacer()
                    Button("Edit \(trip.title)", systemImage: "pencil") { editingTrip = trip }
                        .labelStyle(.iconOnly).tint(Theme.Palette.accent)
                }
                money(trip)

                QuartersKidsView.subhead("Bookings") { editingItem = .blank(kind: "booking", trip: trip.key) }
                ForEach(trip.bookings, id: \.key) { item in tickRow(item, detail: bookingDetail(item)) }

                QuartersKidsView.subhead(packingTitle(trip)) { editingItem = .blank(kind: "packing", trip: trip.key) }
                if trip.packing.isEmpty {
                    Button("Add my usual list", systemImage: "list.bullet") { action(trip, "pack-usual") }
                        .font(Theme.Font.caption).tint(Theme.Palette.accent)
                }
                ForEach(trip.packing, id: \.key) { item in tickRow(item, detail: "") }
                if let outfit = trip.outfit, !outfit.pieces.isEmpty {
                    stylist(trip, outfit)
                }
                if !trip.packing.isEmpty {
                    Button("Make this my usual list", systemImage: "square.and.arrow.down") { action(trip, "save-usual") }
                        .font(Theme.Font.caption).tint(Theme.Palette.textSecondary)
                }

                QuartersKidsView.subhead("Itinerary") { editingItem = .blank(kind: "itinerary", trip: trip.key, on: trip.starts) }
                if trip.itinerary.isEmpty {
                    QuartersUI.hint("Flights, check-in, a booked dinner. Anything with a time waits in Navigation for you to confirm.")
                }
                ForEach(trip.itinerary, id: \.key) { item in
                    Button { editingItem = item } label: {
                        QuartersUI.line(symbol: item.block == "approved" ? "calendar.badge.checkmark" : "calendar", title: item.title,
                                        detail: item.itineraryDetail, lit: item.block == "proposed")
                    }
                    .buttonStyle(.plain)
                }
            }
        }
    }

    @ViewBuilder
    private func money(_ trip: TripRecord) -> some View {
        if let budget = trip.budgetCents {
            HStack(spacing: Theme.Space.s) {
                let detail = [trip.spentCents > 0 ? "\(Dollars.label(trip.spentCents)) booked so far" : "",
                              trip.goalId == nil ? "" : "\(Dollars.label(trip.savedCents ?? 0)) saved"].filter { !$0.isEmpty }
                QuartersUI.line(symbol: "banknote", title: "Budget \(Dollars.label(budget))", detail: detail.joined(separator: " · "), lit: false)
                if trip.goalId == nil {
                    Button { saveFor(trip) } label: { QuartersUI.pill("Save for it") }
                        .buttonStyle(.plain).accessibilityLabel("Make a savings goal for \(trip.title)")
                }
            }
        }
    }

    private func stylist(_ trip: TripRecord, _ outfit: TripOutfit) -> some View {
        let missing = outfit.pieces.filter { piece in !trip.packing.contains { $0.title.lowercased() == piece.name.lowercased() } }
        return HStack(alignment: .top, spacing: Theme.Space.s) {
            QuartersUI.line(symbol: "tshirt", title: "From the Stylist" + (outfit.words.isEmpty ? "" : " · \(outfit.words)"),
                            detail: outfit.pieces.map(\.name).joined(separator: ", "), lit: false)
            if !missing.isEmpty {
                Button { packOutfit(trip, missing) } label: { QuartersUI.pill("Pack these") }
                    .buttonStyle(.plain).accessibilityLabel("Add the Stylist's pick to the packing list")
            }
        }
    }

    private func tickRow(_ item: TripItemRecord, detail: String) -> some View {
        HStack(spacing: Theme.Space.s) {
            Button { tick(item) } label: {
                Image(systemName: item.done ? "checkmark.circle.fill" : "circle")
                    .foregroundStyle(item.done ? Theme.Palette.accent : Theme.Palette.textSecondary)
                    .frame(width: 24)
            }
            .buttonStyle(.plain)
            .accessibilityLabel(item.done ? "\(item.title), done" : "Tick \(item.title)")
            Button { editingItem = item } label: {
                VStack(alignment: .leading, spacing: 2) {
                    Text(item.title).font(Theme.Font.body)
                        .foregroundStyle(item.done ? Theme.Palette.textSecondary : Theme.Palette.textPrimary)
                        .strikethrough(item.done)
                    if !detail.isEmpty { Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary) }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
        }
    }

    private func bookingDetail(_ item: TripItemRecord) -> String {
        [item.costCents.map(Dollars.label) ?? "", item.ref].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    private func packingTitle(_ trip: TripRecord) -> String {
        trip.packing.isEmpty ? "Packing" : "Packing (\(trip.packing.filter(\.done).count) of \(trip.packing.count))"
    }

    // MARK: Actions (each is Marcus's own tap)

    private func change(_ key: String, _ edit: (inout TripRecord) -> Void) {
        loader.update { screen in
            guard var trips = screen.trips, let index = trips.trips.firstIndex(where: { $0.key == key }) else { return }
            edit(&trips.trips[index])
            screen.trips = trips
        }
    }

    private func saveTrip(_ row: TripRecord) {
        loader.update { screen in
            guard var trips = screen.trips else { return }
            if let index = trips.trips.firstIndex(where: { $0.clientId == row.clientId || ($0.id != nil && $0.id == row.id) }) {
                trips.trips[index] = row
            } else if !trips.past.contains(where: { $0.key == row.key }) {
                var fresh = row
                fresh.bookings = ["Flights", "Stay", "Getting around", "Activities", "Travel insurance"].map {
                    var item = TripItemRecord.blank(kind: "booking", trip: row.key)
                    item.title = $0
                    return item
                }
                trips.trips.append(fresh)
            }
            screen.trips = trips
        }
        Task { await app.saveQuarters("trips", row); settle() }
    }

    private func removeTrip(_ row: TripRecord) {
        loader.update { screen in
            screen.trips?.trips.removeAll { $0.key == row.key }
            screen.trips?.past.removeAll { $0.key == row.key }
            screen.pressing.removeAll { $0.section == "trips" && $0.id == row.id }
        }
        Task { await app.removeQuarters("trips", row.key); settle() }
    }

    private func tripKey(of item: TripItemRecord) -> String? {
        if let trip = item.trip { return trip }
        return trips.trips.first { trip in (trip.bookings + trip.packing + trip.itinerary).contains { $0.key == item.key } }?.key
    }

    private func saveItem(_ row: TripItemRecord) {
        if let key = tripKey(of: row) {
            change(key) { trip in
                func put(_ list: inout [TripItemRecord]) {
                    if let index = list.firstIndex(where: { $0.key == row.key }) { list[index] = row } else { list.append(row) }
                }
                switch row.kind {
                case "booking": put(&trip.bookings)
                case "itinerary":
                    put(&trip.itinerary)
                    trip.itinerary.sort { ($0.on ?? "", $0.atTime) < ($1.on ?? "", $1.atTime) }
                default: put(&trip.packing)
                }
            }
        }
        Task { await app.saveQuarters("tripitems", row); settle() }
    }

    private func removeItem(_ row: TripItemRecord) {
        if let key = tripKey(of: row) {
            change(key) { trip in
                trip.bookings.removeAll { $0.key == row.key }
                trip.packing.removeAll { $0.key == row.key }
                trip.itinerary.removeAll { $0.key == row.key }
            }
        }
        Task { await app.removeQuarters("tripitems", row.key); settle() }
    }

    private func tick(_ item: TripItemRecord) {
        let done = !item.done
        if let key = tripKey(of: item) {
            change(key) { trip in
                if let index = trip.bookings.firstIndex(where: { $0.key == item.key }) { trip.bookings[index].done = done }
                if let index = trip.packing.firstIndex(where: { $0.key == item.key }) { trip.packing[index].done = done }
            }
        }
        Task { await app.tickTripItem(item.key, done: done); settle() }
    }

    private func saveFor(_ trip: TripRecord) {
        change(trip.key) { $0.goalId = 0; $0.savedCents = 0 }
        Task { await app.tripAction(trip.key, "goal"); settle() }
    }

    private func action(_ trip: TripRecord, _ name: String) {
        if name == "pack-usual" {
            change(trip.key) { row in
                let have = Set(row.packing.map { $0.title.lowercased() })
                for title in trips.usual where !have.contains(title.lowercased()) {
                    var item = TripItemRecord.blank(kind: "packing", trip: trip.key)
                    item.title = title
                    row.packing.append(item)
                }
            }
        }
        if name == "save-usual" {
            loader.update { $0.trips?.usual = trip.packing.map(\.title) }
        }
        Task { await app.tripAction(trip.key, name); settle() }
    }

    private func packOutfit(_ trip: TripRecord, _ pieces: [TripPiece]) {
        change(trip.key) { row in
            for piece in pieces {
                var item = TripItemRecord.blank(kind: "packing", trip: trip.key)
                item.title = piece.name
                row.packing.append(item)
            }
        }
        Task { await app.packOutfit(trip.key, itemIds: pieces.map(\.id)); settle() }
    }

    private func settle() {
        Task { if app.pendingWrites == 0 { await loader.refresh(using: app) } }
    }
}

/// A trip: where, when, the budget, and what the weather's likely to be (so the Stylist can pick what to pack).
struct TripEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: TripRecord
    let climates: [TripClimate]
    let isNew: Bool
    let save: (TripRecord) -> Void
    let remove: (TripRecord) -> Void
    @State private var budget: String
    @State private var hasDates: Bool

    init(row: TripRecord, climates: [TripClimate], isNew: Bool, save: @escaping (TripRecord) -> Void, remove: @escaping (TripRecord) -> Void) {
        _row = State(initialValue: row)
        self.climates = climates
        self.isNew = isNew
        self.save = save
        self.remove = remove
        _budget = State(initialValue: Dollars.text(row.budgetCents))
        _hasDates = State(initialValue: row.starts != nil)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Noosa", text: $row.title)
                    TextField("Where (optional)", text: $row.place)
                }
                Section {
                    Toggle("Dates set", isOn: $hasDates)
                    if hasDates {
                        DatePicker("Leave", selection: day(\.starts), displayedComponents: .date)
                        DatePicker("Back", selection: day(\.ends), in: (QuartersDay.date(row.starts) ?? .distantPast)..., displayedComponents: .date)
                    }
                }
                Section {
                    TextField("$0", text: $budget).keyboardType(.decimalPad)
                } header: {
                    Text("Budget (optional)")
                } footer: {
                    Text("Save for it from the trip card and it becomes a savings goal in the Vault.")
                }
                Section {
                    Picker("Weather there", selection: $row.climate) {
                        Text("Not sure").tag("")
                        ForEach(climates) { Text($0.label).tag($0.key) }
                    }
                    Toggle("Likely rain", isOn: $row.wet)
                    Toggle("Close to home", isOn: $row.nearHome)
                } footer: {
                    Text("The Stylist packs for this. Close to home uses the home forecast once it's in range. Nothing about the trip leaves the ship.")
                }
                Section("Notes") {
                    TextField("Who's coming, the address, the plan", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                if !isNew {
                    Section {
                        Toggle("Finished", isOn: Binding(get: { row.status == "done" }, set: { row.status = $0 ? "done" : "planning" }))
                        Button("Remove", role: .destructive) { remove(row); dismiss() }
                    }
                }
            }
            .editorChrome(isNew ? "New trip" : "Trip", canSave: filled(row.title)) {
                var out = row
                out.title = out.title.trimmingCharacters(in: .whitespaces)
                out.place = out.place.trimmingCharacters(in: .whitespaces)
                out.budgetCents = Dollars.cents(budget)
                if hasDates {
                    out.starts = out.starts ?? QuartersDay.string(.now)
                    out.ends = out.ends ?? out.starts
                    if let start = QuartersDay.date(out.starts), let end = QuartersDay.date(out.ends) {
                        if end < start { out.ends = out.starts }
                        out.nights = QuartersDay.calendar.dateComponents([.day], from: start, to: max(start, end)).day
                    }
                } else {
                    out.starts = nil
                    out.ends = nil
                    out.nights = nil
                }
                if let gap = QuartersDay.gap(out.starts) {
                    out.when = gap == 0 ? "Today" : gap == 1 ? "Tomorrow" : gap > 1 ? "In \(gap) days" : out.when
                }
                save(out)
            }
        }
    }

    private func day(_ path: WritableKeyPath<TripRecord, String?>) -> Binding<Date> {
        Binding(get: { QuartersDay.date(row[keyPath: path]) ?? QuartersDay.date(row.starts) ?? .now },
                set: { row[keyPath: path] = QuartersDay.string($0) })
    }
}

/// A booking, something to pack, or an itinerary item (with a day and maybe a time).
struct TripItemEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: TripItemRecord
    let isNew: Bool
    let save: (TripItemRecord) -> Void
    let remove: (TripItemRecord) -> Void
    @State private var cost: String
    @State private var timed: Bool
    @State private var hasEnd: Bool

    init(row: TripItemRecord, isNew: Bool, save: @escaping (TripItemRecord) -> Void, remove: @escaping (TripItemRecord) -> Void) {
        _row = State(initialValue: row)
        self.isNew = isNew
        self.save = save
        self.remove = remove
        _cost = State(initialValue: Dollars.text(row.costCents))
        _timed = State(initialValue: !row.atTime.isEmpty)
        _hasEnd = State(initialValue: !row.endTime.isEmpty)
    }

    private var noun: String {
        switch row.kind {
        case "booking": "booking"
        case "itinerary": "plan"
        default: "thing to pack"
        }
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField(row.kind == "booking" ? "Flights" : row.kind == "itinerary" ? "Fly out" : "Swimmers", text: $row.title)
                    if row.kind != "itinerary" {
                        Toggle(row.kind == "booking" ? "Booked" : "Packed", isOn: $row.done)
                    }
                }
                if row.kind == "itinerary" {
                    Section {
                        DatePicker("Day", selection: Binding(get: { QuartersDay.date(row.on) ?? .now }, set: { row.on = QuartersDay.string($0) }),
                                   displayedComponents: .date)
                        Toggle("At a set time", isOn: $timed)
                        if timed {
                            DatePicker("From", selection: time(\.atTime, fallback: "09:00"), displayedComponents: .hourAndMinute)
                            Toggle("Until", isOn: $hasEnd)
                            if hasEnd {
                                DatePicker("Until", selection: time(\.endTime, fallback: "10:00"), displayedComponents: .hourAndMinute)
                                    .labelsHidden()
                            }
                        }
                    } footer: {
                        Text(timed ? "It waits in Navigation as a ghost block until you confirm it." : "All day: it stays in the itinerary.")
                    }
                    Section { TextField("Where (optional)", text: $row.place) }
                }
                if row.kind != "packing" {
                    Section("Details (optional)") {
                        TextField("Cost", text: $cost).keyboardType(.decimalPad)
                        TextField("Booking reference", text: $row.ref)
                    }
                    Section("Notes") {
                        TextField("Check-in from 3, the shuttle number", text: $row.notes, axis: .vertical).lineLimit(2...6)
                    }
                }
                if !isNew {
                    Section { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "New \(noun)" : noun.prefix(1).uppercased() + noun.dropFirst(), canSave: filled(row.title)) {
                var out = row
                out.title = out.title.trimmingCharacters(in: .whitespaces)
                out.costCents = Dollars.cents(cost)
                if out.kind == "itinerary" {
                    out.on = out.on ?? QuartersDay.string(.now)
                    if timed {
                        out.atTime = out.atTime.isEmpty ? "09:00" : out.atTime
                        out.endTime = hasEnd ? (out.endTime.isEmpty ? "10:00" : out.endTime) : ""
                    } else {
                        out.atTime = ""
                        out.endTime = ""
                    }
                }
                save(out)
            }
        }
    }

    private func time(_ path: WritableKeyPath<TripItemRecord, String>, fallback: String) -> Binding<Date> {
        Binding(get: { TripTime.date(row[keyPath: path]) ?? TripTime.date(fallback) ?? .now },
                set: { row[keyPath: path] = TripTime.string($0) })
    }
}
