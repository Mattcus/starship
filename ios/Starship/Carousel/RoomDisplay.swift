import SwiftUI

/// The room's information on a display set into its back wall. Each room lays it out in the way that suits
/// what it holds: a card for the Bridge, gauges for the Studio, a timeline for Navigation, a big number for
/// the Vault, tickets for the Shuttle. Nothing moves; it changes only when the data does.
struct RoomDisplay: View {
    let key: String
    let highlights: [Highlight]
    let tint: Color

    var body: some View {
        Group {
            switch key {
            case "bridge": BridgeDisplay(items: highlights, tint: tint)
            case "studio": StudioDisplay(items: highlights, tint: tint)
            case "navigation": NavigationDisplay(items: highlights, tint: tint)
            case "vault": VaultDisplay(items: highlights, tint: tint)
            case "shuttle": ShuttleDisplay(items: highlights, tint: tint)
            default: ListDisplay(items: highlights, tint: tint)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
    }
}

// MARK: Shared pieces

/// A dark glass module with a fine edge, the building block of every display.
private struct Module<Content: View>: View {
    var tint: Color? = nil
    @ViewBuilder var content: Content

    var body: some View {
        content
            .padding(.horizontal, Theme.Space.s + 2).padding(.vertical, Theme.Space.s - 1)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.Palette.display, in: RoundedRectangle(cornerRadius: Theme.Radius.display, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: Theme.Radius.display, style: .continuous)
                .strokeBorder(tint?.opacity(0.6) ?? Theme.Palette.displayEdge, lineWidth: 1))
    }
}

private struct Label: View {
    let text: String
    var body: some View {
        Text(text.uppercased()).font(Theme.Font.displayLabel).tracking(0.9)
            .foregroundStyle(Theme.Palette.textSecondary).lineLimit(1)
    }
}

private struct Value: View {
    let text: String
    var body: some View {
        Text(text).font(Theme.Font.displayValue).foregroundStyle(Theme.Palette.textPrimary).lineLimit(1)
    }
}

private struct Symbol: View {
    let name: String?
    let tint: Color
    var body: some View {
        if let name, !name.isEmpty {
            Image(systemName: name).font(.system(size: 12, weight: .semibold)).foregroundStyle(tint).frame(width: 16)
        }
    }
}

/// Facts where the "value" is a count that matters (approvals, overdue) show as a pill rather than a row.
private func isCount(_ item: Highlight) -> Bool { count(item) != nil && item.progress == nil && item.cents == nil }

/// The number at the start of a value like "3 waiting" or "2 missions".
private func count(_ item: Highlight) -> Int? { item.value.split(separator: " ").first.flatMap { Int($0) } }

// MARK: Bridge: what's on now, in a card, with what's next and anything waiting

private struct BridgeDisplay: View {
    let items: [Highlight]
    let tint: Color

    var body: some View {
        let counts = items.filter(isCount), rows = items.filter { !isCount($0) }
        VStack(spacing: Theme.Space.xs + 2) {
            if let now = rows.first {
                Module(tint: tint) {
                    HStack(spacing: Theme.Space.s) {
                        Symbol(name: now.symbol, tint: tint)
                        VStack(alignment: .leading, spacing: 1) {
                            Label(text: now.label)
                            Text(now.value).font(Theme.Font.displayStrong).foregroundStyle(Theme.Palette.textPrimary).lineLimit(1)
                        }
                    }
                }
            }
            HStack(spacing: Theme.Space.xs + 2) {
                ForEach(Array(rows.dropFirst().enumerated()), id: \.offset) { _, item in
                    Module { VStack(alignment: .leading, spacing: 1) { Label(text: item.label); Value(text: item.value) } }
                }
                ForEach(Array(counts.enumerated()), id: \.offset) { _, item in
                    Pill(item: item, tint: tint)
                }
            }
        }
    }
}

private struct Pill: View {
    let item: Highlight
    let tint: Color
    var body: some View {
        VStack(spacing: 0) {
            Text("\(count(item) ?? 0)").font(Theme.Font.displayBig).foregroundStyle(count(item) == 0 ? Theme.Palette.textFaint : tint)
            Label(text: item.label)
        }
        .padding(.horizontal, Theme.Space.s + 2).padding(.vertical, Theme.Space.xs)
        .background(Theme.Palette.display, in: RoundedRectangle(cornerRadius: Theme.Radius.display, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: Theme.Radius.display, style: .continuous).strokeBorder(Theme.Palette.displayEdge, lineWidth: 1))
        .fixedSize()
    }
}

// MARK: Studio: ring gauges for the quests, with the next mission beneath

private struct StudioDisplay: View {
    let items: [Highlight]
    let tint: Color

    var body: some View {
        let gauges = items.filter { $0.progress != nil }, others = items.filter { $0.progress == nil }
        VStack(spacing: Theme.Space.xs + 2) {
            if !gauges.isEmpty {
                HStack(spacing: Theme.Space.s) {
                    ForEach(Array(gauges.prefix(3).enumerated()), id: \.offset) { _, item in
                        Gauge(item: item, tint: tint).frame(maxWidth: .infinity)
                    }
                }
                .padding(.vertical, Theme.Space.xs + 2)
                .background(Theme.Palette.display, in: RoundedRectangle(cornerRadius: Theme.Radius.display, style: .continuous))
                .overlay(RoundedRectangle(cornerRadius: Theme.Radius.display, style: .continuous).strokeBorder(Theme.Palette.displayEdge, lineWidth: 1))
            }
            ForEach(Array(others.prefix(gauges.isEmpty ? 3 : 1).enumerated()), id: \.offset) { _, item in
                Module(tint: tint) {
                    HStack(spacing: Theme.Space.s) {
                        Symbol(name: item.symbol, tint: tint)
                        Label(text: item.label)
                        Value(text: item.value)
                    }
                }
            }
        }
    }
}

private struct Gauge: View {
    let item: Highlight
    let tint: Color

    var body: some View {
        let progress = Double(max(0, min(item.progress ?? 0, 100))) / 100
        VStack(spacing: 3) {
            ZStack {
                Circle().stroke(Theme.Palette.track, lineWidth: 4)
                Circle().trim(from: 0, to: progress)
                    .stroke(tint, style: StrokeStyle(lineWidth: 4, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                Text("\(item.progress ?? 0)%").font(Theme.Font.gauge).foregroundStyle(Theme.Palette.textPrimary)
            }
            .frame(width: 44, height: 44)
            Text(item.value).font(Theme.Font.displayLabel).foregroundStyle(Theme.Palette.textSecondary)
                .lineLimit(1).frame(maxWidth: 70)
        }
    }
}

// MARK: Navigation: a timeline of what's coming

private struct NavigationDisplay: View {
    let items: [Highlight]
    let tint: Color

    var body: some View {
        Module {
            VStack(alignment: .leading, spacing: Theme.Space.xs + 1) {
                ForEach(Array(items.prefix(3).enumerated()), id: \.offset) { index, item in
                    HStack(alignment: .center, spacing: Theme.Space.s) {
                        Circle().fill(index == 0 ? tint : Theme.Palette.track).frame(width: 7, height: 7)
                            .overlay(Circle().strokeBorder(tint, lineWidth: 1))
                        VStack(alignment: .leading, spacing: 0) {
                            Text(item.label.uppercased()).font(Theme.Font.displayLabel).tracking(0.9).foregroundStyle(tint).lineLimit(1)
                            Value(text: item.value)
                        }
                    }
                }
            }
            .background(alignment: .leading) {
                Rectangle().fill(Theme.Palette.track).frame(width: 1).padding(.leading, 3).padding(.vertical, 6)
            }
        }
    }
}

// MARK: Vault: this month as a big number, measured against the usual month

private struct VaultDisplay: View {
    let items: [Highlight]
    let tint: Color

    var body: some View {
        let money = items.filter { $0.cents != nil }, others = items.filter { $0.cents == nil }
        VStack(spacing: Theme.Space.xs + 2) {
            if let month = money.first {
                Module(tint: tint) {
                    VStack(alignment: .leading, spacing: 2) {
                        Label(text: month.label)
                        Text(month.value).font(Theme.Font.displayBig).foregroundStyle(Theme.Palette.textPrimary)
                            .lineLimit(1).minimumScaleFactor(0.6)
                        if money.count > 1 {
                            let usual = money[1]
                            Meter(value: month.cents ?? 0, mark: usual.cents ?? 0, tint: tint).frame(height: 6).padding(.vertical, 4)
                            Text("\(usual.label) \(usual.value)").font(Theme.Font.displayLabel).foregroundStyle(Theme.Palette.textFaint).lineLimit(1)
                        }
                    }
                }
            }
            ForEach(Array(others.enumerated()), id: \.offset) { _, item in
                Module {
                    HStack { Label(text: item.label); Spacer(minLength: 0); Value(text: item.value) }
                }
            }
        }
    }
}

/// A bar filled to `value`, with a tick where `mark` sits; the scale stretches to fit whichever is bigger.
private struct Meter: View {
    let value: Int
    let mark: Int
    let tint: Color

    var body: some View {
        GeometryReader { proxy in
            let top = Double(max(value, mark, 1)) * 1.1
            let fill = proxy.size.width * Double(max(value, 0)) / top
            let tick = proxy.size.width * Double(max(mark, 0)) / top
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.Palette.track)
                Capsule().fill(tint).frame(width: fill)
                Rectangle().fill(Theme.Palette.textPrimary).frame(width: 2, height: proxy.size.height + 4).offset(x: tick - 1)
            }
        }
    }
}

// MARK: Shuttle: each opportunity as a ticket

private struct ShuttleDisplay: View {
    let items: [Highlight]
    let tint: Color

    var body: some View {
        VStack(spacing: Theme.Space.xs + 1) {
            ForEach(Array(items.prefix(3).enumerated()), id: \.offset) { _, item in
                HStack(spacing: 0) {
                    Rectangle().fill(tint).frame(width: 3)
                    VStack(alignment: .leading, spacing: 3) {
                        Text(item.label.uppercased()).font(Theme.Font.displayLabel).tracking(0.8).foregroundStyle(tint)
                            .padding(.horizontal, 6).padding(.vertical, 1)
                            .overlay(Capsule().strokeBorder(tint.opacity(0.7), lineWidth: 1))
                            .lineLimit(1).fixedSize()
                        Value(text: item.value)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, Theme.Space.s).padding(.vertical, Theme.Space.xs + 1)
                }
                .background(Theme.Palette.display)
                .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.display / 2, style: .continuous))
                .overlay(RoundedRectangle(cornerRadius: Theme.Radius.display / 2, style: .continuous).strokeBorder(Theme.Palette.displayEdge, lineWidth: 1))
            }
        }
    }
}

// MARK: Everything else: a compact list

private struct ListDisplay: View {
    let items: [Highlight]
    let tint: Color

    var body: some View {
        Module {
            VStack(alignment: .leading, spacing: Theme.Space.xs + 1) {
                ForEach(Array(items.prefix(3).enumerated()), id: \.offset) { _, item in
                    HStack(spacing: Theme.Space.s) {
                        Symbol(name: item.symbol, tint: tint)
                        VStack(alignment: .leading, spacing: 0) { Label(text: item.label); Value(text: item.value) }
                        Spacer(minLength: 0)
                        if let progress = item.progress {
                            Text("\(progress)%").font(Theme.Font.gauge).foregroundStyle(tint)
                        }
                    }
                }
            }
        }
    }
}
