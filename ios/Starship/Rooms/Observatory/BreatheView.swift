import SwiftUI

/// A pre-made breathing pattern: the seconds for each step, in order. No AI and no network.
struct BreathPattern: Identifiable, Hashable {
    struct Step: Hashable { let word: String; let seconds: Double; let size: Double }  // size: 0 empty … 1 full

    let id: String
    let name: String
    let detail: String
    let steps: [Step]

    var cycle: Double { steps.reduce(0) { $0 + $1.seconds } }

    static let all: [BreathPattern] = [
        BreathPattern(id: "box", name: "Box breathing", detail: "In 4, hold 4, out 4, hold 4. Steadying.",
                      steps: [.init(word: "Breathe in", seconds: 4, size: 1), .init(word: "Hold", seconds: 4, size: 1),
                              .init(word: "Breathe out", seconds: 4, size: 0), .init(word: "Hold", seconds: 4, size: 0)]),
        BreathPattern(id: "478", name: "4-7-8", detail: "In 4, hold 7, out 8. Good before sleep.",
                      steps: [.init(word: "Breathe in", seconds: 4, size: 1), .init(word: "Hold", seconds: 7, size: 1),
                              .init(word: "Breathe out", seconds: 8, size: 0)]),
        BreathPattern(id: "exhale", name: "Slow exhale", detail: "In 4, out 6. Calms things down quickly.",
                      steps: [.init(word: "Breathe in", seconds: 4, size: 1), .init(word: "Breathe out", seconds: 6, size: 0)]),
    ]

    /// Where the breath is `elapsed` seconds in: the step's index, its word, how far through it, and the circle's size.
    func state(at elapsed: Double) -> (index: Int, word: String, size: Double) {
        var t = elapsed.truncatingRemainder(dividingBy: cycle)
        var previous = steps.last?.size ?? 0
        for (index, step) in steps.enumerated() {
            if t < step.seconds {
                let progress = t / step.seconds
                let eased = 0.5 - cos(progress * .pi) / 2
                return (index, step.word, previous + (step.size - previous) * eased)
            }
            t -= step.seconds
            previous = step.size
        }
        return (0, steps[0].word, previous)
    }
}

/// One breathing session: a circle that grows and shrinks with the breath, a soft tap on each change, and the time left.
struct BreatheView: View {
    @Environment(\.dismiss) private var dismiss
    let pattern: BreathPattern
    let minutes: Int
    @State private var start = Date.now
    @State private var step = 0
    @State private var finished = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        NavigationStack {
            TimelineView(.animation) { timeline in
                let elapsed = timeline.date.timeIntervalSince(start)
                let left = max(0, Double(minutes * 60) - elapsed)
                let state = pattern.state(at: elapsed)
                VStack(spacing: Theme.Space.l) {
                    Spacer()
                    ZStack {
                        Circle().fill(Theme.Palette.calm.opacity(0.15)).frame(width: 280, height: 280)
                        Circle()
                            .fill(RadialGradient(colors: [Theme.Palette.calmGlow, Theme.Palette.calm], center: .center, startRadius: 10, endRadius: 140))
                            .frame(width: 280, height: 280)
                            // With Reduce Motion the circle stays put and brightens and dims with the breath instead.
                            .scaleEffect(reduceMotion ? 0.8 : (finished ? 0.5 : 0.35 + 0.65 * state.size))
                            .opacity(reduceMotion && !finished ? 0.3 + 0.7 * state.size : 1)
                            .shadow(color: Theme.Palette.calm.opacity(0.6), radius: 30)
                        Text(finished ? "Done" : state.word).font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
                    }
                    Text(finished ? "Nicely done." : timeLeft(left))
                        .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary).monospacedDigit()
                    Spacer()
                }
                .frame(maxWidth: .infinity)
                .onChange(of: state.index) { _, index in if !finished { step = index } }
                .onChange(of: left <= 0) { _, over in if over { finished = true } }
            }
            .sensoryFeedback(.impact(weight: .light), trigger: step)
            .sensoryFeedback(.success, trigger: finished)
            .background(Theme.Palette.background.ignoresSafeArea())
            .navigationTitle(pattern.name)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) { Button(finished ? "Close" : "Stop") { dismiss() } }
            }
            .onAppear { start = .now; UIApplication.shared.isIdleTimerDisabled = true }
            .onDisappear { UIApplication.shared.isIdleTimerDisabled = false }
        }
    }

    private func timeLeft(_ seconds: Double) -> String {
        let whole = Int(seconds.rounded(.up))
        return String(format: "%d:%02d left", whole / 60, whole % 60)
    }
}
