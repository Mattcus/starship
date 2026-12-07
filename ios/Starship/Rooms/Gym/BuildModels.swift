import Foundation

/// The build tracker (Phase 4, slice G): where tape, weigh-ins, lifts and consistency place him on the scale.
/// Worked out on the ship by plain formulas and always shown as a guess.
nonisolated struct BuildTracker: Codable, Hashable, Sendable {
    var score: Int?
    var tier: String?
    let tiers: [BuildTier]
    var direction: String  // new, up, steady or down
    var words: String
    var parts: [BuildPart]
    var lifts: [BuildLift]
    var estimate: BuildEstimate
    var trend: [BuildPoint]
    var measures: [BuildMeasure]
    let kinds: [MeasureKind]
    var needs: [String]
    var goalOnBridge: Bool
}

nonisolated struct BuildTier: Codable, Hashable, Sendable {
    let floor: Int
    let label: String
}

nonisolated struct BuildPart: Codable, Hashable, Sendable, Identifiable {
    let key: String
    let label: String
    let value: String
    let position: Int
    var id: String { key }
}

nonisolated struct BuildLift: Codable, Hashable, Sendable, Identifiable {
    let key: String
    let label: String
    let maxKg: Double
    let ratio: Double
    let day: String
    let position: Int
    var id: String { key }
}

nonisolated struct BuildEstimate: Codable, Hashable, Sendable {
    var bodyFat: Double?
    var leanKg: Double?
    var ffmi: Double?
    var weightKg: Double?
    var heightCm: Double?
    var body: String
}

nonisolated struct BuildPoint: Codable, Hashable, Sendable, Identifiable {
    let day: String
    let score: Int
    var id: String { day }
}

nonisolated struct BuildMeasure: Codable, Hashable, Sendable, Identifiable {
    let kind: String
    let label: String
    let unit: String
    var value: Double
    var day: String
    var change: Double?
    var points: [MeasurePoint]
    var lastId: Int?
    var id: String { kind }
}

nonisolated struct MeasurePoint: Codable, Hashable, Sendable {
    let day: String
    let value: Double
}

nonisolated struct MeasureKind: Codable, Hashable, Sendable, Identifiable {
    let key: String
    let label: String
    let unit: String
    var id: String { key }
}

enum Build {
    static func number(_ value: Double) -> String {
        value.formatted(.number.precision(.fractionLength(0...1)))
    }

    /// "−3 cm in 4 weeks", or nil when there's nothing to compare.
    static func change(_ measure: BuildMeasure) -> String? {
        guard let change = measure.change else { return nil }
        if change == 0 { return "No change in 4 weeks" }
        let sign = change > 0 ? "+" : "−"
        return "\(sign)\(number(abs(change))) \(measure.unit) in 4 weeks"
    }

    static func directionSymbol(_ direction: String) -> String {
        switch direction {
        case "up": "arrow.up.right"
        case "down": "arrow.down.right"
        case "steady": "arrow.right"
        default: "sparkles"
        }
    }

    static let needWords: [String: String] = [
        "height": "your height", "body": "which formula (male or female)", "waist": "a waist measurement",
        "neck": "a neck measurement", "hips": "a hip measurement", "weight": "a weigh-in",
    ]

    static func needsLine(_ needs: [String]) -> String? {
        let words = needs.compactMap { needWords[$0] }
        guard !words.isEmpty else { return nil }
        let list = words.count == 1 ? words[0] : words.dropLast().joined(separator: ", ") + " and " + words.last!
        return "For the body-fat guess, add \(list)."
    }

    /// Show a new measurement straight away, before the ship works out the scale again.
    static func adding(kind: MeasureKind, value: Double, day: String, to build: inout BuildTracker) {
        if let index = build.measures.firstIndex(where: { $0.kind == kind.key }) {
            build.measures[index].value = value
            build.measures[index].day = day
            build.measures[index].points.append(MeasurePoint(day: day, value: value))
        } else {
            build.measures.append(BuildMeasure(kind: kind.key, label: kind.label, unit: kind.unit, value: value, day: day,
                                               change: nil, points: [MeasurePoint(day: day, value: value)], lastId: nil))
        }
        build.needs.removeAll { $0 == kind.key }
    }
}
