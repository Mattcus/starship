import SwiftUI

/// The evening wrap (catch-up slice B): from 7 pm, what got done today, tomorrow at a glance and a wind-down line.
/// A card, never a notification. "Not tonight" hides it until tomorrow evening.
struct EveningCard: View {
    let wrap: EveningWrap
    var hide: () -> Void

    var body: some View {
        Card {
            HStack {
                SectionTitle(text: "Evening wrap")
                Spacer()
                Image(systemName: "moon.stars.fill").foregroundStyle(Theme.Palette.calmGlow)
                    .accessibilityHidden(true)
            }
            Text(wrap.doneCount == 0 ? "A quiet one. That counts too." : "Done today")
                .font(Theme.Font.bodyStrong)
            ForEach(wrap.done) { row in
                Label {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(row.title).font(Theme.Font.body).fixedSize(horizontal: false, vertical: true)
                        if let detail = row.detail, !detail.isEmpty {
                            Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        }
                    }
                } icon: {
                    Image(systemName: row.symbol).foregroundStyle(Theme.Palette.accent)
                }
            }
            if wrap.doneCount > wrap.done.count {
                Text("and \(wrap.doneCount - wrap.done.count) more").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }

            Divider().overlay(Theme.Palette.textFaint)
            Text("Tomorrow · \(wrap.tomorrow.dayType.label)").font(Theme.Font.bodyStrong)
            if let event = wrap.tomorrow.firstEvent {
                Label("\(event.title) at \(NavCalendar.time(event.startAt))", systemImage: "calendar")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            }
            if let top = wrap.tomorrow.top {
                Label(top.quest.map { "First up: \(top.title) (\($0))" } ?? "First up: \(top.title)", systemImage: "flag.fill")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if wrap.tomorrow.firstEvent == nil && wrap.tomorrow.top == nil {
                Text("Nothing booked yet.").font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            }

            Divider().overlay(Theme.Palette.textFaint)
            Label(wrap.windDown, systemImage: "bed.double.fill")
                .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                .fixedSize(horizontal: false, vertical: true)
            HStack {
                Spacer()
                Button("Not tonight", action: hide)
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                    .buttonStyle(.plain)
                    .frame(minHeight: 32)
            }
        }
    }
}

/// On the Bridge: the Sunday offer to plan the week (until it's locked in), otherwise a quiet row with the week's focus.
struct WeekPlanEntry: View {
    let line: WeekPlanLine

    var body: some View {
        NavigationLink(value: WeekPlanRoute.value) {
            if line.offer {
                Card(tint: Theme.Palette.surfaceRaised) {
                    Label("Plan the week", systemImage: "map.fill").font(Theme.Font.heading).foregroundStyle(Theme.Palette.accent)
                    Text(line.navigator.map { "About ten minutes with \($0): look back, pick a focus, set the blocks, see what's coming." }
                         ?? "About ten minutes: look back, pick a focus, set the blocks, see what's coming.")
                        .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            } else {
                Card {
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Label("Plan the week", systemImage: "map").font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                            if !line.focus.isEmpty {
                                Text("Focus: " + line.focus.joined(separator: " · "))
                                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
                            }
                        }
                        Spacer()
                        Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                    }
                }
            }
        }
        .buttonStyle(.plain)
    }
}
