import SwiftUI

/// What kind of day it is, which part of the day we're in, and which tracks are awake.
/// Tapping the day type opens one-tap overrides ("Not working today", "Low energy", …).
struct DayCard: View {
    let context: DayContext
    var choose: (DayOverrideOption?) -> Void
    @State private var choosing = false

    var body: some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            Button { withAnimation(.snappy) { choosing.toggle() } } label: {
                HStack(alignment: .center, spacing: Theme.Space.m) {
                    Image(systemName: Self.symbol(for: context.dayType.key))
                        .font(.system(size: 26, weight: .semibold))
                        .foregroundStyle(Theme.Palette.accent)
                        .frame(width: 40)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(context.dayType.label).font(Theme.Font.heading)
                        Text(context.dayType.reason).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(1)
                    }
                    Spacer(minLength: 0)
                    Image(systemName: "chevron.down")
                        .font(.system(size: 14, weight: .bold))
                        .foregroundStyle(Theme.Palette.textFaint)
                        .rotationEffect(.degrees(choosing ? 180 : 0))
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityHint("Change what kind of day it is")

            if choosing {
                chips.transition(.opacity.combined(with: .move(edge: .top)))
            }

            TimelineView(.everyMinute) { timeline in
                if let segment = context.segment(at: timeline.date) {
                    HStack(spacing: Theme.Space.s) {
                        Label(segment.label, systemImage: Self.symbol(forSegment: segment.key))
                            .font(Theme.Font.bodyStrong)
                        Text("until \(segment.end.formatted(date: .omitted, time: .shortened))")
                            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        Spacer(minLength: 0)
                        if context.quiet {
                            Label("Quiet", systemImage: "moon.zzz.fill").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                        }
                    }
                }
            }

            HStack(spacing: Theme.Space.s) {
                TrackPill(name: "Day job", level: context.tracks["day_job"] ?? "off", colour: Theme.Palette.trackDayJob)
                TrackPill(name: "Creative", level: context.tracks["creative"] ?? "off", colour: Theme.Palette.trackCreative)
                TrackPill(name: "Life", level: context.tracks["life"] ?? "off", colour: Theme.Palette.trackLife)
            }
        }
    }

    private var chips: some View {
        FlowChips {
            ForEach(context.overrides) { option in
                Chip(label: option.label, selected: option.active) {
                    choose(option.active ? nil : option)
                    withAnimation(.snappy) { choosing = false }
                }
            }
            if context.dayType.source == "override" {
                Chip(label: "Use my calendar", selected: false, symbol: "calendar") {
                    choose(nil)
                    withAnimation(.snappy) { choosing = false }
                }
            }
        }
    }

    static func symbol(for dayType: String) -> String {
        switch dayType {
        case "office": "building.2.fill"
        case "wfh": "house.fill"
        case "show": "theatermasks.fill"
        case "family": "figure.2.and.child.holdinghands"
        case "deep_work": "scope"
        case "low_energy": "battery.25percent"
        case "sick": "bandage.fill"
        default: "sun.max.fill"
        }
    }

    static func symbol(forSegment segment: String) -> String {
        switch segment {
        case "sleep": "bed.double.fill"
        case "morning": "sunrise.fill"
        case "commute": "tram.fill"
        case "work": "briefcase.fill"
        case "lunch": "fork.knife"
        case "after_work", "evening": "sunset.fill"
        case "wind_down": "moon.fill"
        default: "sun.max.fill"
        }
    }
}

/// One track and how loud it may be right now: four little bars, from off to boost.
private struct TrackPill: View {
    let name: String
    let level: String
    let colour: Color

    private var bars: Int { ["off": 0, "low": 1, "on": 2, "boost": 3][level] ?? 0 }

    var body: some View {
        HStack(spacing: 6) {
            HStack(alignment: .bottom, spacing: 2) {
                ForEach(0..<3, id: \.self) { index in
                    RoundedRectangle(cornerRadius: 1.5)
                        .fill(index < bars ? colour : Theme.Palette.track)
                        .frame(width: 4, height: CGFloat(6 + index * 4))
                }
            }
            Text(name).font(Theme.Font.caption)
                .foregroundStyle(bars == 0 ? Theme.Palette.textFaint : Theme.Palette.textPrimary)
        }
        .padding(.horizontal, 10).padding(.vertical, 6)
        .frame(maxWidth: .infinity)
        .background(Theme.Palette.surface.opacity(0.7), in: Capsule())
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(name): \(level == "boost" ? "boosted" : level)")
    }
}

private struct Chip: View {
    let label: String
    let selected: Bool
    var symbol: String? = nil
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 4) {
                if let symbol { Image(systemName: symbol) }
                Text(label)
            }
            .font(Theme.Font.caption)
            .padding(.horizontal, 12).padding(.vertical, 8)
            .foregroundStyle(selected ? Theme.Palette.background : Theme.Palette.textPrimary)
            .background(selected ? Theme.Palette.accent : Theme.Palette.surface, in: RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous).strokeBorder(Theme.Palette.displayEdge, lineWidth: 1))
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

/// Lays chips out in rows, wrapping when a row is full.
private struct FlowChips: Layout {
    var spacing: CGFloat = Theme.Space.s

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let rows = arrange(width: proposal.width ?? .infinity, subviews: subviews)
        return CGSize(width: proposal.width ?? rows.map(\.width).max() ?? 0, height: rows.last.map { $0.y + $0.height } ?? 0)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for row in arrange(width: bounds.width, subviews: subviews) {
            var x = bounds.minX
            for index in row.items {
                let size = subviews[index].sizeThatFits(.unspecified)
                subviews[index].place(at: CGPoint(x: x, y: bounds.minY + row.y), proposal: ProposedViewSize(size))
                x += size.width + spacing
            }
        }
    }

    private struct Row { var items: [Int] = []; var width: CGFloat = 0; var height: CGFloat = 0; var y: CGFloat = 0 }

    private func arrange(width: CGFloat, subviews: Subviews) -> [Row] {
        var rows: [Row] = [Row()]
        for index in subviews.indices {
            let size = subviews[index].sizeThatFits(.unspecified)
            if !rows[rows.count - 1].items.isEmpty, rows[rows.count - 1].width + spacing + size.width > width {
                let last = rows[rows.count - 1]
                rows.append(Row(y: last.y + last.height + spacing))
            }
            var row = rows[rows.count - 1]
            row.width += (row.items.isEmpty ? 0 : spacing) + size.width
            row.height = max(row.height, size.height)
            row.items.append(index)
            rows[rows.count - 1] = row
        }
        return rows
    }
}
