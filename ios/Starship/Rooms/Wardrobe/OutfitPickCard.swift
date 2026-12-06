import SwiftUI

/// Sasha's pick for today (or tomorrow after 7pm): the pieces, why, anything to watch, and two other ways to go.
/// Plain rules on the ship; it opens from cache like the rest of the room.
struct OutfitPickCard: View {
    let pick: OutfitPick
    var showRules: () -> Void = {}
    var open: (WardrobeItem) -> Void = { _ in }

    var body: some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            HStack(alignment: .firstTextBaseline) {
                SectionTitle(text: "\(pick.title)'s outfit")
                Spacer()
                Button("How Sasha picks", action: showRules)
                    .font(Theme.Font.caption)
                    .foregroundStyle(Theme.Palette.accent)
            }
            Text(context).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            if let main = pick.pick {
                OutfitRow(outfit: main, size: 76, open: open)
                Text(main.reason).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                ForEach(main.warnings, id: \.self) { warning in
                    Label(warning, systemImage: "exclamationmark.triangle.fill")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
                }
            } else {
                Text("Nothing to pick from yet. Tag a few pieces and Sasha will put outfits together.")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            }
            if !pick.missing.isEmpty {
                Text("Missing for a full outfit: \(pick.missing.joined(separator: ", ")).")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
            }
            if !pick.alternatives.isEmpty {
                Text("Or").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint).padding(.top, Theme.Space.xs)
                ForEach(pick.alternatives, id: \.itemIds) { other in
                    VStack(alignment: .leading, spacing: Theme.Space.xs) {
                        OutfitRow(outfit: other, size: 48, open: open)
                        Text(Self.short(other.reason, main: pick.pick?.reason)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                }
            }
        }
    }

    /// "A bit dressier · Cold and wet…" → "A bit dressier" when the rest repeats the main pick's reason.
    static func short(_ reason: String, main: String?) -> String {
        guard let main, reason.hasSuffix(" · " + main) else { return reason }
        return String(reason.dropLast(main.count + 3))
    }

    /// The day and how dressy it is (the weather card sits just above, so it isn't repeated here).
    private var context: String {
        var parts = [pick.dayLabel]
        if !pick.dress.label.isEmpty {
            parts.append(pick.dress.event.isEmpty ? pick.dress.label : "\(pick.dress.label) for \(pick.dress.event)")
        }
        return parts.joined(separator: " · ")
    }
}

/// An outfit's pieces side by side, outer layer to shoes.
struct OutfitRow: View {
    let outfit: Outfit
    var size: CGFloat = 64
    var open: (WardrobeItem) -> Void = { _ in }

    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: Theme.Space.s) {
                ForEach(outfit.pieces, id: \.item.id) { piece in
                    Button { open(piece.item) } label: {
                        VStack(spacing: Theme.Space.xs) {
                            Color.clear.frame(width: size, height: size)
                                .overlay { WardrobePhotoView(path: piece.item.photo, clientId: piece.item.clientId, layer: piece.item.layer) }
                                .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
                            Text(piece.item.name).font(Theme.Font.displayLabel).foregroundStyle(Theme.Palette.textSecondary)
                                .lineLimit(1).frame(width: size)
                        }
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("\(piece.slotLabel): \(piece.item.name)")
                }
            }
        }
    }
}
