import SwiftUI

/// Melbourne's forecast from the ship (`GET /api/v2/weather`, also inside the Wardrobe screen). The ship fetches
/// and caches it; the phone only reads it, so it renders from cache like every other screen.
nonisolated struct WeatherForecast: Codable, Hashable, Sendable {
    var place: String
    var date: String
    var season: String
    var available: Bool
    var stale: Bool
    var fetchedAt: String?
    var note: String
    var today: WeatherDay?
    var tomorrow: WeatherDay?

    /// The day worth showing: today until 7pm, then tomorrow (what he'll dress for next), if the ship has it.
    func showing(at now: Date = .now, calendar: Calendar = .current) -> (title: String, day: WeatherDay?) {
        if calendar.component(.hour, from: now) >= 19, let tomorrow { return ("Tomorrow", tomorrow) }
        return ("Today", today)
    }
}

nonisolated struct WeatherDay: Codable, Hashable, Sendable {
    var date: String
    var label: String
    var symbol: String
    var high: Int?
    var low: Int?
    var rainChance: Int
    var rainMm: Double
    var windKmh: Int?
    var feelsMorning: Int?
    var feelsEvening: Int?
    var coldestOut: Int?
    var warmestOut: Int?
    var rainOut: Int

    /// "12–19°"
    var range: String? {
        guard let low, let high else { return nil }
        return "\(low)–\(high)°"
    }

    /// The short facts under the headline: feels-like on the way out and home, rain while out, wind.
    var facts: [String] {
        var parts: [String] = []
        if let feelsMorning { parts.append("Feels \(feelsMorning)° heading out") }
        if let feelsEvening { parts.append("\(feelsEvening)° coming home") }
        if rainOut >= 20 { parts.append("\(rainOut)% rain while you're out") } else if rainChance >= 40 { parts.append("Rain mostly outside commute hours") }
        if let windKmh, windKmh >= 30 { parts.append("Windy, \(windKmh) km/h") }
        return parts
    }
}

/// Today's weather in one card. Says so plainly when it's going by an old forecast or the season.
struct WeatherCard: View {
    let forecast: WeatherForecast

    var body: some View {
        let shown = forecast.showing()
        Card(tint: Theme.Palette.surfaceRaised) {
            SectionTitle(text: "\(shown.title) in \(forecast.place)")
            if let day = shown.day {
                HStack(alignment: .center, spacing: Theme.Space.m) {
                    Image(systemName: day.symbol)
                        .symbolRenderingMode(.multicolor)
                        .font(.system(size: 34))
                        .frame(width: 44)
                    VStack(alignment: .leading, spacing: 2) {
                        Text([day.label, day.range].compactMap { $0 }.joined(separator: " · "))
                            .font(Theme.Font.heading)
                            .foregroundStyle(Theme.Palette.textPrimary)
                        Text(day.facts.joined(separator: " · "))
                            .font(Theme.Font.caption)
                            .foregroundStyle(Theme.Palette.textSecondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
            } else {
                Label("No forecast yet", systemImage: "cloud.sun")
                    .font(Theme.Font.bodyStrong)
                    .foregroundStyle(Theme.Palette.textSecondary)
            }
            if !forecast.note.isEmpty {
                Text(forecast.note).font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
            }
        }
        .accessibilityElement(children: .combine)
    }
}
