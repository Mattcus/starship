import SwiftUI

/// The Observatory: a calm room for when Marcus wants it. Quiet the crew, check in on mood and energy, or breathe.
/// Plain rules, no AI. Opens from cache, and everything here works offline (breathing needs no network at all).
struct ObservatoryRoomView: View {
    @Environment(AppModel.self) var app
    @State var loader = ScreenLoader<ObservatoryScreen>(key: "observatory", path: "api/v2/observatory")
    @State private var mood: Int?
    @State private var energy: Int?
    @State private var breathing: BreathSession?
    @State private var minutes = 2
    // Slice B
    @State var logText = ""
    @State var newWin = ""
    @State var addingWin = false
    @State var showingLog = false
    @State var showingWins = false
    @State var restDay: LoadDay?

    struct BreathSession: Identifiable { let id = UUID(); let pattern: BreathPattern; let minutes: Int }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let screen = loader.value {
                    calmCard(screen)
                    checkInCard(screen)
                    if let load = screen.load { weekCard(screen, load: load) }
                    logCard(screen)
                    winsCard(screen)
                    breatheCard
                    windDownCard(screen)
                    if !screen.recent.isEmpty { recentCard(screen) }
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                    breatheCard  // breathing never needs the ship
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .refreshable { await loader.refresh(using: app) }
        .navigationTitle("Observatory")
        .toolbarTitleDisplayMode(.large)
        .fullScreenCover(item: $breathing) { session in BreatheView(pattern: session.pattern, minutes: session.minutes) }
        .sheet(isPresented: $showingLog) { CaptainsLogSheet(entries: loader.value?.log ?? []) { id in archiveEntry(id) } }
        .sheet(isPresented: $showingWins) { WinsSheet(weeks: loader.value?.wins ?? []) { id in removeWin(id) } }
        .confirmationDialog(restDay.map { "Rest on \(Observatory.dayName($0.date))" } ?? "", isPresented: restBinding, titleVisibility: .visible,
                            presenting: restDay) { day in
            ForEach(loader.value?.restOptions ?? [], id: \.key) { option in
                Button(option.label) { planRest(day, kind: option.key) }
            }
        } message: { _ in
            Text("It goes into Navigation as a ghost block. Once you confirm it, the crew stay quiet in it.")
        }
        .alert("Add a win", isPresented: $addingWin) {
            TextField("What went well?", text: $newWin)
            Button("Add") { saveWin() }
            Button("Cancel", role: .cancel) { newWin = "" }
        }
        .task { await loader.load(using: app) }
    }

    func settle() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    // MARK: Calm mode

    private func calmCard(_ screen: ObservatoryScreen) -> some View {
        Card(tint: screen.calm == nil ? Theme.Palette.surface : Theme.Palette.calm) {
            SectionTitle(text: "Calm mode")
            if let calm = screen.calm {
                Label(calm.label, systemImage: "moon.fill").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                Text("The crew won't message you. Your own reminders still come.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                if calm.canEnd != false {
                    Button("End now", systemImage: "sun.max") {
                        loader.update { $0.calm = nil }
                        Task { await app.endCalm(); await settle() }
                    }
                    .buttonStyle(.bordered).tint(Theme.Palette.textPrimary)
                }
            } else {
                Text("Quiet the whole crew for a while.").font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                HStack(spacing: Theme.Space.s) {
                    ForEach(screen.calmOptions, id: \.key) { option in
                        Button(option.label) { startCalm(option.key) }
                            .buttonStyle(.bordered).tint(Theme.Palette.calmGlow)
                    }
                }
                .font(Theme.Font.caption)
            }
        }
    }

    private func startCalm(_ kind: String) {
        UIImpactFeedbackGenerator(style: .soft).impactOccurred()
        let until = Observatory.calmEnd(kind)
        loader.update { $0.calm = CalmState(kind: kind, until: ISO8601DateFormatter().string(from: until), label: Observatory.calmLabel(until: until)) }
        Task { await app.startCalm(kind); await settle() }
    }

    // MARK: Check-in

    private func checkInCard(_ screen: ObservatoryScreen) -> some View {
        Card {
            SectionTitle(text: "Check in")
            if let today = screen.today, mood == nil, energy == nil {
                HStack(spacing: Theme.Space.m) {
                    Label(today.moodWord, systemImage: Observatory.moodSymbols[today.mood] ?? "circle")
                    Label("Energy \(today.energyWord.lowercased())", systemImage: Observatory.energySymbols[today.energy] ?? "battery.50percent")
                }
                .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                Text("Checked in today. Tap below to check in again.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            if let health = screen.health, health.sleep != nil || health.restingHr != nil {
                HStack(spacing: Theme.Space.m) {
                    if let sleep = health.sleep { Label("Slept \(sleep)", systemImage: "bed.double.fill") }
                    if let heart = health.restingHr { Label("Resting \(heart) bpm", systemImage: "heart.fill") }
                }
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                if health.poorSleep {
                    Text("A short night. Go easy on yourself today.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.calmGlow)
                }
            }
            scaleRow("Mood", value: $mood, symbols: Observatory.moodSymbols, words: Observatory.moodWords)
            scaleRow("Energy", value: $energy, symbols: Observatory.energySymbols, words: Observatory.energyWords)
            if let mood, let energy {
                Button { saveCheckIn(mood: mood, energy: energy) } label: {
                    Label("Check in", systemImage: "checkmark").frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent).tint(Theme.Palette.calm)
            }
            if screen.suggestLowEnergy, screen.today != nil {
                Divider().overlay(Theme.Palette.displayEdge)
                Text("Low on energy. Make today a low-energy day? The Bridge will ease off.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                Button("Make it a low-energy day", systemImage: "leaf") {
                    loader.update { $0.suggestLowEnergy = false }
                    Task { await app.setDayType("low_energy", for: screen.date); await settle() }
                }
                .buttonStyle(.bordered).tint(Theme.Palette.calmGlow)
            }
        }
    }

    private func scaleRow(_ title: String, value: Binding<Int?>, symbols: [Int: String], words: [Int: String]) -> some View {
        VStack(alignment: .leading, spacing: Theme.Space.xs) {
            HStack {
                Text(title).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                Spacer()
                Text(value.wrappedValue.flatMap { words[$0] } ?? "").font(Theme.Font.caption).foregroundStyle(Theme.Palette.calmGlow)
            }
            HStack(spacing: Theme.Space.s) {
                ForEach(1...5, id: \.self) { level in
                    let on = value.wrappedValue == level
                    Button { value.wrappedValue = level } label: {
                        Image(systemName: symbols[level] ?? "circle")
                            .font(.title3)
                            .frame(maxWidth: .infinity, minHeight: 44)
                            .foregroundStyle(on ? Theme.Palette.textPrimary : Theme.Palette.textSecondary)
                            .background(on ? Theme.Palette.calm : Theme.Palette.track,
                                        in: RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("\(title): \(words[level] ?? "\(level)")")
                    .accessibilityAddTraits(on ? .isSelected : [])
                }
            }
            .sensoryFeedback(.selection, trigger: value.wrappedValue)
        }
    }

    private func saveCheckIn(mood: Int, energy: Int) {
        UINotificationFeedbackGenerator().notificationOccurred(.success)
        let record = CheckInRecord(id: AppModel.localId(), mood: mood, energy: energy, note: "",
                                   moodWord: Observatory.moodWords[mood] ?? "", energyWord: Observatory.energyWords[energy] ?? "",
                                   createdAt: ISO8601DateFormatter().string(from: .now))
        loader.update { screen in
            screen.today = record
            screen.recent.insert(record, at: 0)
            screen.suggestLowEnergy = energy <= Observatory.lowEnergy
        }
        self.mood = nil
        self.energy = nil
        Task { await app.checkIn(mood: mood, energy: energy); await settle() }
    }

    // MARK: Breathe

    private var breatheCard: some View {
        Card {
            SectionTitle(text: "Breathe and reset")
            Picker("Length", selection: $minutes) {
                ForEach([2, 5, 10], id: \.self) { Text("\($0) min").tag($0) }
            }
            .pickerStyle(.segmented)
            ForEach(BreathPattern.all) { pattern in
                Button { breathing = BreathSession(pattern: pattern, minutes: minutes) } label: {
                    HStack(spacing: Theme.Space.m) {
                        Image(systemName: "wind").font(.title3).foregroundStyle(Theme.Palette.calmGlow).frame(width: 32)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(pattern.name).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                            Text(pattern.detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        }
                        Spacer()
                        Image(systemName: "play.fill").foregroundStyle(Theme.Palette.calmGlow)
                    }
                    .padding(.vertical, Theme.Space.xs)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
    }

    // MARK: Recent

    private func recentCard(_ screen: ObservatoryScreen) -> some View {
        Card {
            SectionTitle(text: "Lately")
            if let week = screen.week {
                Text("This week: mood \(week.mood.formatted(.number.precision(.fractionLength(1)))) and energy \(week.energy.formatted(.number.precision(.fractionLength(1)))) out of 5, from \(week.count) check-in\(week.count == 1 ? "" : "s").")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(screen.recent.prefix(7)) { row in
                HStack(spacing: Theme.Space.s) {
                    Image(systemName: Observatory.moodSymbols[row.mood] ?? "circle").foregroundStyle(Theme.Palette.calmGlow).frame(width: 24)
                    Text("\(row.moodWord) · energy \(row.energyWord.lowercased())").font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                    Spacer()
                    Text(Self.when(row.createdAt)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                }
            }
        }
    }

    static func when(_ iso: String?) -> String {
        guard let iso, let date = ISO8601DateFormatter.flexible(iso) else { return "" }
        return date.formatted(.relative(presentation: .named))
    }
}

extension ISO8601DateFormatter {
    /// Reads the ship's ISO times with or without fractional seconds.
    static func flexible(_ text: String) -> Date? {
        let plain = ISO8601DateFormatter()
        if let date = plain.date(from: text) { return date }
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return fractional.date(from: text)
    }
}
