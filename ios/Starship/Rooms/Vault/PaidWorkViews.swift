import SwiftUI

// Phase 2, slice G: the pieces for paid work, shared by the Vault, the project screen and the Bridge.

/// The running timer, with its clock and a Stop button. Shows nothing when no timer runs.
struct TimerBar: View {
    @Environment(AppModel.self) private var app
    var stopped: () -> Void = {}

    var body: some View {
        if let timer = app.runningTimer {
            Card(tint: Theme.Palette.surfaceRaised) {
                HStack(spacing: Theme.Space.m) {
                    Image(systemName: "timer").font(.system(size: 26, weight: .bold)).foregroundStyle(Theme.Palette.accent)
                        .symbolEffect(.pulse, options: .repeating)
                    VStack(alignment: .leading, spacing: 2) {
                        TimelineView(.periodic(from: .now, by: 1)) { context in
                            Text(PaidWork.clock(context.date.timeIntervalSince(timer.startedAt)))
                                .font(Theme.Font.heading).monospacedDigit()
                        }
                        Text(timer.title).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(1)
                    }
                    Spacer()
                    Button {
                        UINotificationFeedbackGenerator().notificationOccurred(.success)
                        Task { await app.stopTimer(); stopped() }
                    } label: {
                        Label("Stop", systemImage: "stop.fill").font(Theme.Font.bodyStrong)
                    }
                    .buttonStyle(.borderedProminent).tint(Theme.Palette.accent).foregroundStyle(Theme.Palette.background)
                }
            }
        }
    }
}

/// Add hours afterwards: tap a length and it's saved (two taps in all). Or set any length and day.
struct AddHoursSheet: View {
    @Environment(\.dismiss) private var dismiss
    let title: String
    let save: (Int, String) -> Void
    @State private var minutes = 60
    @State private var day = Date.now

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 88), spacing: Theme.Space.s)], spacing: Theme.Space.s) {
                        ForEach(PaidWork.quickMinutes, id: \.self) { length in
                            Button {
                                save(length, NavCalendar.key(day))
                                dismiss()
                            } label: {
                                Text(PaidWork.hours(length)).font(Theme.Font.bodyStrong).frame(maxWidth: .infinity, minHeight: 44)
                            }
                            .buttonStyle(.bordered).tint(Theme.Palette.accent)
                        }
                    }
                    .padding(.vertical, Theme.Space.xs)
                } header: {
                    Text(title)
                } footer: {
                    Text("Tap a length to add it for the day below.")
                }
                Section("Or exactly") {
                    Stepper(PaidWork.hours(minutes), value: $minutes, in: 15...(16 * 60), step: 15)
                    DatePicker("Day", selection: $day, in: ...Date.now, displayedComponents: .date)
                }
            }
            .navigationTitle("Add hours")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Add") { save(minutes, NavCalendar.key(day)); dismiss() }
                }
            }
        }
        .presentationDetents([.medium, .large])
    }
}

/// How a project or mission is paid: hourly with a rate, a fixed fee or a commission, into an income stream.
struct PayDraft: Identifiable, Hashable {
    var id = UUID()
    var kind = ""
    var rate = ""
    var fee = ""
    var streamId: Int?

    init(kind: String = "", rateCents: Int? = nil, feeCents: Int? = nil, streamId: Int? = nil) {
        self.kind = kind
        rate = Vault.text(rateCents)
        fee = Vault.text(feeCents)
        self.streamId = streamId
    }

    var body: PayBody {
        PayBody(paidKind: kind, rateCents: kind == "hourly" ? Vault.cents(from: rate) : nil,
                feeCents: kind == "fixed" || kind == "commission" ? Vault.cents(from: fee) : nil,
                streamId: kind.isEmpty ? nil : streamId)
    }
}

struct PaySheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var draft: PayDraft
    let streams: [StreamChoice]
    var forMission = false
    let save: (PayDraft) -> Void

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Picker("Paid", selection: $draft.kind) {
                        ForEach(forMission ? PaidWork.missionKinds : PaidWork.kinds, id: \.key) { Text($0.label).tag($0.key) }
                    }
                    if draft.kind == "hourly" { AmountField(title: "Hourly rate", text: $draft.rate, placeholder: "Not set") }
                    if draft.kind == "fixed" || draft.kind == "commission" {
                        AmountField(title: draft.kind == "fixed" ? "Fee" : "Commission fee", text: $draft.fee, placeholder: "Not set")
                    }
                    if !draft.kind.isEmpty, !streams.isEmpty {
                        Picker("Pays into", selection: $draft.streamId) {
                            Text(forMission ? "The project's stream" : "Choose a stream").tag(Int?.none)
                            ForEach(streams) { Text($0.name).tag(Int?.some($0.id)) }
                        }
                    }
                } footer: {
                    Text(footer)
                }
            }
            .navigationTitle(forMission ? "How this mission is paid" : "How it's paid")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) { Button("Save") { save(draft); dismiss() } }
            }
        }
        .presentationDetents([.medium, .large])
    }

    private var footer: String {
        switch draft.kind {
        case "hourly": "Start a timer or add hours. Unbilled hours turn into an invoice draft for you to check and send."
        case "commission": "Add the deposit and payment milestones. Each one is an invoice you send when it's due."
        case "fixed": "Add the payment as a milestone, so it shows when it's due."
        default: forMission ? "Paid the same way as its project." : "Not paid work. Time can still be logged."
        }
    }
}

/// A commission's deposit or payment step.
struct MilestoneSheet: View {
    @Environment(\.dismiss) private var dismiss
    let save: (NewMilestone) -> Void
    @State private var title = "Deposit"
    @State private var amount = ""
    @State private var hasDue = true
    @State private var due = Date.now

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Deposit, first draft, final mix…", text: $title)
                    AmountField(title: "Amount", text: $amount)
                    Toggle("Due date", isOn: $hasDue.animation()).tint(Theme.Palette.accent)
                    if hasDue { DatePicker("Due", selection: $due, displayedComponents: .date) }
                } footer: {
                    Text("It's kept as an invoice draft. Send it yourself when it's due, then mark it sent.")
                }
            }
            .navigationTitle("Add a milestone")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Add") {
                        guard let cents = Vault.cents(from: amount), cents > 0 else { return }
                        save(NewMilestone(title: title.trimmingCharacters(in: .whitespacesAndNewlines), amountCents: cents,
                                          dueOn: hasDue ? NavCalendar.key(due) : nil))
                        dismiss()
                    }
                    .disabled(title.trimmingCharacters(in: .whitespaces).isEmpty || (Vault.cents(from: amount) ?? 0) <= 0)
                }
            }
        }
        .presentationDetents([.medium, .large])
    }
}

// MARK: Freedom

/// The bar to the replacement target, with a tick at 25, 50, 75 and 100%.
struct FreedomMeter: View {
    let freedom: FreedomInfo

    var body: some View {
        GeometryReader { box in
            let fraction = CGFloat(min(100, freedom.percent ?? 0)) / 100
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.Palette.track)
                Capsule().fill(Theme.Palette.accent).frame(width: max(fraction > 0 ? 10 : 0, box.size.width * fraction))
                ForEach(freedom.milestones.filter { $0.percent < 100 }) { mark in
                    Rectangle().fill(mark.reached ? Theme.Palette.background.opacity(0.6) : Theme.Palette.textFaint)
                        .frame(width: 2, height: 14)
                        .offset(x: box.size.width * CGFloat(mark.percent) / 100 - 1)
                }
            }
        }
        .frame(height: 14)
        .accessibilityElement()
        .accessibilityLabel("\(freedom.percent ?? 0)% of the way to replacing the day job")
    }
}

struct FreedomMarks: View {
    let freedom: FreedomInfo

    var body: some View {
        HStack {
            ForEach(freedom.milestones) { mark in
                Label("\(mark.percent)%", systemImage: mark.reached ? "star.fill" : "star")
                    .font(Theme.Font.caption)
                    .foregroundStyle(mark.reached ? Theme.Palette.accent : Theme.Palette.textFaint)
                if mark.percent < 100 { Spacer() }
            }
        }
    }
}

/// Savings, the target and monthly expenses.
struct FreedomSheet: View {
    @Environment(\.dismiss) private var dismiss
    let freedom: FreedomInfo
    let save: (FreedomBody) -> Void
    @State private var savings: String
    @State private var target: String
    @State private var expenses: String

    init(freedom: FreedomInfo, save: @escaping (FreedomBody) -> Void) {
        self.freedom = freedom
        self.save = save
        _savings = State(initialValue: Vault.text(freedom.savingsCents))
        _target = State(initialValue: Vault.text(freedom.targetCents))
        _expenses = State(initialValue: Vault.text(freedom.monthlyExpensesCents))
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    AmountField(title: "Target a month", text: $target, placeholder: "Not set")
                } footer: {
                    Text("What you'd need each month from outside the day job to replace it.")
                }
                Section {
                    AmountField(title: "Savings", text: $savings, placeholder: "Not set")
                    AmountField(title: "Expenses a month", text: $expenses, placeholder: "Not set")
                } footer: {
                    Text("The runway is your savings divided by your monthly expenses: how long you could go with no income.")
                }
            }
            .navigationTitle("Freedom")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) { Button("Save") { save(body(for: freedom)); dismiss() } }
            }
        }
        .presentationDetents([.medium, .large])
    }

    /// Only what changed is sent; an emptied field sends null.
    private func body(for old: FreedomInfo) -> FreedomBody {
        func change(_ text: String, _ before: Int?) -> Int?? {
            let value = Vault.cents(from: text)
            return value == before ? nil : .some(value)
        }
        return FreedomBody(savingsCents: change(savings, old.savingsCents), targetCents: change(target, old.targetCents),
                           monthlyExpensesCents: change(expenses, old.monthlyExpensesCents))
    }
}

/// A small celebration the first time a freedom milestone is reached.
struct MilestoneCelebration: View {
    let milestone: FreedomMilestone
    let close: () -> Void
    @State private var shown = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        ZStack {
            Color.black.opacity(0.55).ignoresSafeArea().onTapGesture(perform: close)
            VStack(spacing: Theme.Space.m) {
                Image(systemName: milestone.percent == 100 ? "trophy.fill" : "star.circle.fill")
                    .font(.system(size: 72, weight: .bold)).foregroundStyle(Theme.Palette.accent)
                    .symbolEffect(.bounce, value: reduceMotion ? false : shown)
                Text("\(milestone.percent)% of the way").font(Theme.Font.title)
                Text(message).font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary).multilineTextAlignment(.center)
                Button("Onwards", action: close)
                    .buttonStyle(.borderedProminent).tint(Theme.Palette.accent).foregroundStyle(Theme.Palette.background)
            }
            .padding(Theme.Space.l)
            .background(Theme.Palette.surfaceRaised, in: RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
            .padding(Theme.Space.l)
            .scaleEffect(shown || reduceMotion ? 1 : 0.8).opacity(shown ? 1 : 0)
        }
        .onAppear {
            UINotificationFeedbackGenerator().notificationOccurred(.success)
            withAnimation(Theme.Motion.celebrate(reduced: reduceMotion)) { shown = true }
        }
    }

    private var message: String {
        let amount = milestone.cents.map { "\(Vault.money($0)) a month" } ?? "this much"
        return milestone.percent == 100
            ? "Your outside income now replaces the day job: \(amount) on average over three months."
            : "Your outside income has reached \(amount) on average over three months. Freedom milestone reached."
    }
}

/// Which milestones this phone has celebrated, so each is celebrated once.
enum Celebrated {
    private static let key = "celebratedFreedom"
    static var seen: Set<Int> { Set(UserDefaults.standard.array(forKey: key) as? [Int] ?? []) }
    static func mark(_ percent: Int) {
        UserDefaults.standard.set(Array(seen.union([percent])), forKey: key)
    }
}
