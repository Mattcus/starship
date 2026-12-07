import Charts
import SwiftUI

/// The build tracker card in the Gym: the scale, the trend, the parts behind it, and the tape and weigh-ins.
struct BuildCard: View {
    let build: BuildTracker
    let addMeasure: () -> Void
    let setBody: () -> Void
    let remove: (BuildMeasure) -> Void
    let addGoal: () -> Void

    var body: some View {
        Card {
            SectionTitle(text: "Build")
            if let score = build.score, let tier = build.tier {
                HStack(alignment: .firstTextBaseline) {
                    Text(tier).font(Theme.Font.title).foregroundStyle(Theme.Palette.textPrimary)
                    Spacer()
                    Label(build.direction == "new" ? "First reading" : build.direction.capitalized,
                          systemImage: Build.directionSymbol(build.direction))
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.gym)
                }
                BuildScale(score: score, tiers: build.tiers)
            }
            Text(build.words).font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            if build.trend.count >= 2 { trendChart }
            ForEach(build.parts) { part in
                HStack(alignment: .firstTextBaseline) {
                    Text(part.label).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                    Spacer()
                    Text(part.value).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).multilineTextAlignment(.trailing)
                }
            }
            estimate
            if let line = Build.needsLine(build.needs) {
                Text(line).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
            if !build.measures.isEmpty {
                SectionTitle(text: "Tape and scales")
                ForEach(build.measures) { measure in measureRow(measure) }
            }
            HStack(spacing: Theme.Space.s) {
                Button(action: addMeasure) {
                    Label("Measure", systemImage: "ruler").font(Theme.Font.bodyStrong).frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent).tint(Theme.Palette.gym).foregroundStyle(Theme.Palette.background)
                if build.needs.contains("height") || build.needs.contains("body") {
                    Button("Height", systemImage: "person.fill", action: setBody).buttonStyle(.bordered).tint(Theme.Palette.gym)
                }
            }
            .controlSize(.large)
            if !build.goalOnBridge {
                Button("Show my weekly workouts on the Bridge", systemImage: "flag.fill", action: addGoal)
                    .font(Theme.Font.caption).tint(Theme.Palette.gym)
            }
        }
    }

    private var trendChart: some View {
        Chart(build.trend) { point in
            LineMark(x: .value("Week", point.day), y: .value("Score", point.score))
                .interpolationMethod(.monotone)
                .foregroundStyle(Theme.Palette.gym)
            PointMark(x: .value("Week", point.day), y: .value("Score", point.score))
                .foregroundStyle(Theme.Palette.gym).symbolSize(20)
        }
        .chartYScale(domain: 0...100)
        .chartXAxis(.hidden)
        .chartYAxis {
            AxisMarks(values: build.tiers.map(\.floor)) { _ in AxisGridLine().foregroundStyle(Theme.Palette.track) }
        }
        .frame(height: 70)
        .accessibilityLabel("Trend over \(build.trend.count) weeks, \(build.direction)")
    }

    @ViewBuilder private var estimate: some View {
        let parts = [
            build.estimate.bodyFat.map { "body fat about \(Build.number($0))%" },
            build.estimate.leanKg.map { "lean mass \(Build.number($0)) kg" },
        ].compactMap { $0 }
        if !parts.isEmpty {
            VStack(alignment: .leading, spacing: 2) {
                Text("A guess: " + parts.joined(separator: ", ") + ".").font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                Text("US Navy tape method, from waist, neck and height. Tape is rough; watch the trend, not one number.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
    }

    private func measureRow(_ measure: BuildMeasure) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(measure.label).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
            Spacer()
            VStack(alignment: .trailing, spacing: 0) {
                Text("\(Build.number(measure.value)) \(measure.unit)").font(Theme.Font.body).monospacedDigit().foregroundStyle(Theme.Palette.textPrimary)
                if let change = Build.change(measure) {
                    Text(change).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
            }
        }
        .contentShape(Rectangle())
        .contextMenu {
            if measure.lastId != nil {
                Button("Remove the last one", systemImage: "trash", role: .destructive) { remove(measure) }
            }
        }
    }
}

/// Average → athletic → muscular, with a marker where he sits.
struct BuildScale: View {
    let score: Int
    let tiers: [BuildTier]

    var body: some View {
        VStack(spacing: Theme.Space.xs) {
            GeometryReader { proxy in
                ZStack(alignment: .leading) {
                    Capsule().fill(LinearGradient(colors: [Theme.Palette.track, Theme.Palette.gym.opacity(0.6), Theme.Palette.gym],
                                                  startPoint: .leading, endPoint: .trailing))
                    Circle().fill(Theme.Palette.textPrimary)
                        .frame(width: 18, height: 18)
                        .shadow(color: Theme.Palette.roomShadow.opacity(0.5), radius: 3)
                        .offset(x: max(0, min(proxy.size.width - 18, proxy.size.width * CGFloat(score) / 100 - 9)))
                }
            }
            .frame(height: 18)
            HStack {
                ForEach(tiers, id: \.floor) { tier in
                    Text(tier.label).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        .frame(maxWidth: .infinity, alignment: tier.floor == 0 ? .leading : tier.floor >= 66 ? .trailing : .center)
                }
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Build scale: \(score) of 100")
    }
}

/// Add a tape measurement or a weigh-in.
struct MeasureSheet: View {
    let kinds: [MeasureKind]
    let last: [String: Double]
    let save: (MeasureKind, Double) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var kind = "waist"
    @State private var text = ""
    @FocusState private var focused: Bool

    private var chosen: MeasureKind? { kinds.first { $0.key == kind } }
    private var value: Double? { Double(text.replacingOccurrences(of: ",", with: ".")) }

    var body: some View {
        NavigationStack {
            Form {
                Picker("What", selection: $kind) {
                    ForEach(kinds) { Text($0.label).tag($0.key) }
                }
                HStack {
                    TextField(last[kind].map { Build.number($0) } ?? "0", text: $text)
                        .keyboardType(.decimalPad).focused($focused).font(Theme.Font.title)
                    Text(chosen?.unit ?? "").foregroundStyle(Theme.Palette.textSecondary)
                }
                Section {
                    Text(tip).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
            }
            .navigationTitle("Measure")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        if let chosen, let value { save(chosen, value) }
                        dismiss()
                    }
                    .disabled(value == nil)
                }
            }
            .onAppear { focused = true }
            .onChange(of: kind) { text = "" }
        }
        .presentationDetents([.medium])
    }

    private var tip: String {
        switch kind {
        case "waist": "Around the belly button, relaxed, after breathing out."
        case "neck": "Just below the Adam's apple, tape sloping slightly down at the front."
        case "hips": "Around the widest part of the hips."
        case "weight": "Same time of day each time, ideally in the morning."
        default: "Same spot each time, relaxed."
        }
    }
}

/// Height and which formula, shared with the Kitchen's energy budget.
struct BodySheet: View {
    let estimate: BuildEstimate
    let save: (Double, String) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var height = ""
    @State private var body_ = "male"

    var body: some View {
        NavigationStack {
            Form {
                HStack {
                    TextField("Height", text: $height).keyboardType(.decimalPad).font(Theme.Font.title)
                    Text("cm").foregroundStyle(Theme.Palette.textSecondary)
                }
                Picker("Formula", selection: $body_) {
                    Text("Male").tag("male")
                    Text("Female").tag("female")
                }
                .pickerStyle(.segmented)
                Text("Also used by the Kitchen's energy budget.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            .navigationTitle("Height")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        if let cm = Double(height.replacingOccurrences(of: ",", with: ".")) { save(cm, body_) }
                        dismiss()
                    }
                    .disabled(Double(height.replacingOccurrences(of: ",", with: ".")).map { !(100...250).contains($0) } ?? true)
                }
            }
            .onAppear {
                if let cm = estimate.heightCm { height = Build.number(cm) }
                if !estimate.body.isEmpty { body_ = estimate.body }
            }
        }
        .presentationDetents([.medium])
    }
}
