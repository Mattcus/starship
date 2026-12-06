import Foundation
import HealthKit

/// One day's total for one kind of reading, as the ship stores it (`healthday`). Raw samples never leave the phone.
nonisolated struct HealthDayRow: Codable, Hashable, Sendable {
    let day: String   // Melbourne date, YYYY-MM-DD
    let kind: String  // sleep_minutes, resting_hr, active_kj, steps, weight_kg, dietary_kj, workout_minutes, workouts, workout_kj
    let value: Double
}

/// The Apple Health bridge (Phase 4, slice C): read-only, with Marcus's permission, turned into daily totals.
/// Sleep counts toward the morning it ends on. Weight is the last reading of the day; resting heart rate the day's average.
enum HealthBridge {
    static var isAvailable: Bool { HKHealthStore.isHealthDataAvailable() }

    private static let store = HKHealthStore()
    private static let kilojoules = HKUnit.jouleUnit(with: .kilo)
    private static let beatsPerMinute = HKUnit.count().unitDivided(by: .minute())

    private static var readTypes: Set<HKObjectType> {
        [HKQuantityType(.stepCount), HKQuantityType(.activeEnergyBurned), HKQuantityType(.dietaryEnergyConsumed),
         HKQuantityType(.restingHeartRate), HKQuantityType(.bodyMass), HKCategoryType(.sleepAnalysis), HKObjectType.workoutType()]
    }

    /// Ask once; Apple shows its own sheet. Health never says what was refused, so a refusal just reads as no data.
    static func requestAccess() async throws {
        try await store.requestAuthorization(toShare: [], read: readTypes)
    }

    /// Daily totals for the last `days` days, today included.
    static func readDays(_ days: Int, calendar: Calendar = .melbourne, now: Date = .now) async -> [HealthDayRow] {
        let end = calendar.date(byAdding: .day, value: 1, to: calendar.startOfDay(for: now))!
        let start = calendar.date(byAdding: .day, value: -days, to: end)!
        var rows: [HealthDayRow] = []
        rows += await sums(.stepCount, unit: .count(), kind: "steps", start: start, end: end, calendar: calendar)
        rows += await sums(.activeEnergyBurned, unit: kilojoules, kind: "active_kj", start: start, end: end, calendar: calendar)
        rows += await sums(.dietaryEnergyConsumed, unit: kilojoules, kind: "dietary_kj", start: start, end: end, calendar: calendar)
        rows += await discrete(.restingHeartRate, unit: beatsPerMinute, kind: "resting_hr", options: .discreteAverage,
                               start: start, end: end, calendar: calendar)
        rows += await discrete(.bodyMass, unit: .gramUnit(with: .kilo), kind: "weight_kg", options: .mostRecent,
                               start: start, end: end, calendar: calendar)
        rows += await sleep(start: start, end: end, calendar: calendar)
        rows += await workouts(start: start, end: end, calendar: calendar)
        return rows
    }

    private static func day(_ date: Date, _ calendar: Calendar) -> String {
        let parts = calendar.dateComponents([.year, .month, .day], from: date)
        return String(format: "%04d-%02d-%02d", parts.year ?? 0, parts.month ?? 0, parts.day ?? 0)
    }

    private static func collection(_ id: HKQuantityTypeIdentifier, options: HKStatisticsOptions, start: Date, end: Date,
                                   calendar: Calendar) async -> HKStatisticsCollection? {
        let predicate = HKQuery.predicateForSamples(withStart: start, end: end)
        let descriptor = HKStatisticsCollectionQueryDescriptor(
            predicate: .quantitySample(type: HKQuantityType(id), predicate: predicate),
            options: options, anchorDate: calendar.startOfDay(for: start), intervalComponents: DateComponents(day: 1))
        return try? await descriptor.result(for: store)
    }

    private static func sums(_ id: HKQuantityTypeIdentifier, unit: HKUnit, kind: String, start: Date, end: Date,
                             calendar: Calendar) async -> [HealthDayRow] {
        guard let stats = await collection(id, options: .cumulativeSum, start: start, end: end, calendar: calendar) else { return [] }
        var rows: [HealthDayRow] = []
        stats.enumerateStatistics(from: start, to: end) { item, _ in
            if let quantity = item.sumQuantity() {
                rows.append(HealthDayRow(day: day(item.startDate, calendar), kind: kind, value: quantity.doubleValue(for: unit).rounded()))
            }
        }
        return rows
    }

    private static func discrete(_ id: HKQuantityTypeIdentifier, unit: HKUnit, kind: String, options: HKStatisticsOptions,
                                 start: Date, end: Date, calendar: Calendar) async -> [HealthDayRow] {
        guard let stats = await collection(id, options: options, start: start, end: end, calendar: calendar) else { return [] }
        var rows: [HealthDayRow] = []
        stats.enumerateStatistics(from: start, to: end) { item, _ in
            let quantity = options.contains(.mostRecent) ? item.mostRecentQuantity() : item.averageQuantity()
            if let quantity {
                rows.append(HealthDayRow(day: day(item.startDate, calendar), kind: kind, value: (quantity.doubleValue(for: unit) * 10).rounded() / 10))
            }
        }
        return rows
    }

    private static func sleep(start: Date, end: Date, calendar: Calendar) async -> [HealthDayRow] {
        // Sleep that ended in the window: start the search the evening before.
        let from = calendar.date(byAdding: .hour, value: -12, to: start)!
        let descriptor = HKSampleQueryDescriptor(
            predicates: [.categorySample(type: HKCategoryType(.sleepAnalysis), predicate: HKQuery.predicateForSamples(withStart: from, end: end))],
            sortDescriptors: [SortDescriptor(\.startDate)])
        guard let samples = try? await descriptor.result(for: store) else { return [] }
        let asleep = Set(HKCategoryValueSleepAnalysis.allAsleepValues.map(\.rawValue))
        let intervals = samples.filter { asleep.contains($0.value) }.map { ($0.startDate, $0.endDate) }
        return mergedMinutesByDay(intervals, calendar: calendar).compactMap { day, minutes in
            day >= Self.day(start, calendar) ? HealthDayRow(day: day, kind: "sleep_minutes", value: minutes.rounded()) : nil
        }
    }

    /// Overlapping sleep from the Watch and the phone is counted once. Each stretch counts toward the day it ends.
    static func mergedMinutesByDay(_ intervals: [(Date, Date)], calendar: Calendar) -> [String: Double] {
        var merged: [(Date, Date)] = []
        for (start, end) in intervals.sorted(by: { $0.0 < $1.0 }) where end > start {
            if let last = merged.last, start <= last.1 {
                merged[merged.count - 1].1 = max(last.1, end)
            } else {
                merged.append((start, end))
            }
        }
        var totals: [String: Double] = [:]
        for (start, end) in merged { totals[day(end, calendar), default: 0] += end.timeIntervalSince(start) / 60 }
        return totals
    }

    private static func workouts(start: Date, end: Date, calendar: Calendar) async -> [HealthDayRow] {
        let descriptor = HKSampleQueryDescriptor(predicates: [.workout(HKQuery.predicateForSamples(withStart: start, end: end))],
                                                 sortDescriptors: [SortDescriptor(\.startDate)])
        guard let samples = try? await descriptor.result(for: store) else { return [] }
        var minutes: [String: Double] = [:]
        var counts: [String: Double] = [:]
        var energy: [String: Double] = [:]
        for workout in samples {
            let key = day(workout.startDate, calendar)
            minutes[key, default: 0] += workout.duration / 60
            counts[key, default: 0] += 1
            if let burnt = workout.statistics(for: HKQuantityType(.activeEnergyBurned))?.sumQuantity() {
                energy[key, default: 0] += burnt.doubleValue(for: kilojoules)  // the Kitchen adds this to the day's budget
            }
        }
        return minutes.map { HealthDayRow(day: $0.key, kind: "workout_minutes", value: $0.value.rounded()) }
            + counts.map { HealthDayRow(day: $0.key, kind: "workouts", value: $0.value) }
            + energy.map { HealthDayRow(day: $0.key, kind: "workout_kj", value: $0.value.rounded()) }
    }
}

/// Believable made-up days for the simulator's debug button, so every Health-backed screen can be checked.
enum HealthSample {
    static func days(_ count: Int = 14, calendar: Calendar = .melbourne, now: Date = .now) -> [HealthDayRow] {
        var rows: [HealthDayRow] = []
        for offset in 0..<count {
            guard let date = calendar.date(byAdding: .day, value: -offset, to: now) else { continue }
            let key = Observatory.todayISO(date)
            let seed = Double((calendar.ordinality(of: .day, in: .era, for: date) ?? offset) % 97)
            func wobble(_ low: Double, _ high: Double, _ salt: Double) -> Double {
                low + (high - low) * (0.5 + 0.5 * sin(seed * 12.9898 + salt))
            }
            rows.append(HealthDayRow(day: key, kind: "sleep_minutes", value: wobble(330, 490, 1).rounded()))
            rows.append(HealthDayRow(day: key, kind: "resting_hr", value: wobble(54, 63, 2).rounded()))
            rows.append(HealthDayRow(day: key, kind: "active_kj", value: wobble(1200, 3600, 3).rounded()))
            rows.append(HealthDayRow(day: key, kind: "steps", value: wobble(3500, 12500, 4).rounded()))
            rows.append(HealthDayRow(day: key, kind: "dietary_kj", value: wobble(7200, 10800, 5).rounded()))
            rows.append(HealthDayRow(day: key, kind: "weight_kg", value: ((82.6 - Double(count - offset) * 0.04 + wobble(-0.3, 0.3, 6)) * 10).rounded() / 10))
            if offset % 3 == 1 {
                rows.append(HealthDayRow(day: key, kind: "workout_minutes", value: wobble(35, 60, 7).rounded()))
                rows.append(HealthDayRow(day: key, kind: "workouts", value: 1))
                rows.append(HealthDayRow(day: key, kind: "workout_kj", value: wobble(1100, 2200, 8).rounded()))
            }
        }
        return rows
    }
}
