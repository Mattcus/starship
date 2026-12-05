import SwiftUI

/// Pushed onto the navigation stack as "event:<id>".
enum EventRoute {
    static func value(for id: Int) -> String { "event:\(id)" }
    static func id(from value: String) -> Int? { value.hasPrefix("event:") ? Int(value.dropFirst(6)) : nil }
}

/// One calendar event: when, which room and track it belongs to, and what's worth knowing beforehand.
struct EventDetailView: View {
    @Environment(AppModel.self) private var app
    @State private var loader: ScreenLoader<EventDetail>

    init(id: Int) {
        _loader = State(initialValue: ScreenLoader(key: "event.\(id)", path: "api/v2/events/\(id)"))
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let event = loader.value {
                    content(event)
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .background(Theme.Palette.background.ignoresSafeArea())
        .navigationTitle("Event")
        .toolbarTitleDisplayMode(.inline)
        .task { await loader.load(using: app) }
        .refreshable { await loader.refresh(using: app) }
    }

    @ViewBuilder private func content(_ event: EventDetail) -> some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            Text(event.title).font(Theme.Font.title)
            Text(when(event)).font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            HStack(spacing: Theme.Space.s) {
                chip(RoomArt.name(for: event.room), symbol: RoomArt.symbol(for: event.room), colour: Theme.Palette.accent)
                chip(Self.trackName(event.track), symbol: "circle.fill", colour: TrackColour.of(event.track))
                if event.important { chip("Prep", symbol: "star.fill", colour: Theme.Palette.accent) }
            }
            if !event.calendar.isEmpty {
                Label(event.calendar, systemImage: "calendar").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
        if let project = event.project, !project.isEmpty, event.room != "navigation" {
            NavigationLink(value: event.room) {
                Card {
                    HStack {
                        Label(project, systemImage: "flag.fill").font(Theme.Font.bodyStrong)
                        Spacer()
                        Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                    }
                }
            }
            .buttonStyle(.plain)
        }
        Card {
            SectionTitle(text: "Before you go")
            if event.prep.isEmpty {
                Text("Nothing to prepare.").foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(event.prep, id: \.self) { note in
                HStack(alignment: .top, spacing: Theme.Space.s) {
                    Image(systemName: "circle.fill").font(.system(size: 5)).padding(.top, 8).foregroundStyle(Theme.Palette.textFaint)
                    Text(note).font(Theme.Font.body).fixedSize(horizontal: false, vertical: true)
                }
            }
        }
    }

    private func when(_ event: EventDetail) -> String {
        let day = NavCalendar.format(event.startAt, "EEEE d MMMM")
        return event.allDay ? "\(day) · all day" : "\(day) · \(NavCalendar.span(event.startAt, event.endAt))"
    }

    private func chip(_ text: String, symbol: String, colour: Color) -> some View {
        Label { Text(text).foregroundStyle(Theme.Palette.textPrimary) } icon: { Image(systemName: symbol).foregroundStyle(colour) }
            .font(Theme.Font.caption)
            .padding(.horizontal, 10).padding(.vertical, 5)
            .background(colour.opacity(0.18), in: Capsule())
    }

    static func trackName(_ track: String) -> String {
        switch track {
        case "day_job": "Day job"
        case "creative": "Creative"
        default: "Life"
        }
    }
}
