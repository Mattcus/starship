import SwiftUI

/// Sasha's pick for today (or tomorrow after 7pm): the pieces, why, anything to watch, and two other ways to go.
/// Plain rules on the ship; it opens from cache like the rest of the room.
struct OutfitPickCard: View {
    let pick: OutfitPick
    var showRules: () -> Void = {}
    var open: (WardrobeItem) -> Void = { _ in }
    var wear: (Outfit) -> Void = { _ in }
    var change: (Outfit) -> Void = { _ in }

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
                HStack(alignment: .center, spacing: Theme.Space.m) {
                    // The mannequin wearing it, big; tap it to try other pieces.
                    Button { change(main) } label: {
                        OutfitFigure(pieces: main.pieces.map(\.item))
                            .frame(maxWidth: .infinity)
                            .frame(height: Self.figureHeight)
                            .padding(.vertical, Theme.Space.s)
                            .background(Theme.Palette.background.opacity(0.35),
                                        in: RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
                    }
                    .buttonStyle(.plain)
                    .accessibilityHint("Opens Try it on")
                    OutfitColumn(outfit: main, size: Self.squareSize, open: open)
                }
                Text(main.reason).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                ForEach(main.warnings, id: \.self) { warning in
                    Label(warning, systemImage: "exclamationmark.triangle.fill")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
                }
                OutfitActions(outfit: main, worn: pick.worn, wear: wear, change: change)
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
                        OutfitRow(outfit: other, size: 48, open: { _ in change(other) })
                        HStack {
                            Text(Self.short(other.reason, main: pick.pick?.reason)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                            if other.isWorn(pick.worn) {
                                Image(systemName: "checkmark.circle.fill").font(Theme.Font.caption).foregroundStyle(Theme.Palette.success)
                            }
                        }
                    }
                }
            }
        }
    }

    static let figureHeight: CGFloat = 340
    static let squareSize: CGFloat = 72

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

/// An outfit's pieces stacked head to toe (outer layer to shoes), each photo square with its name, beside the mannequin.
struct OutfitColumn: View {
    let outfit: Outfit
    var size: CGFloat = 72
    var open: (WardrobeItem) -> Void = { _ in }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.s) {
            ForEach(outfit.pieces, id: \.item.id) { piece in
                Button { open(piece.item) } label: {
                    HStack(spacing: Theme.Space.s) {
                        Color.clear.frame(width: size, height: size)
                            .overlay { WardrobePhotoView(path: piece.item.photo, clientId: piece.item.clientId, layer: piece.item.layer) }
                            .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
                        VStack(alignment: .leading, spacing: 2) {
                            Text(piece.slotLabel.uppercased()).font(Theme.Font.displayLabel).tracking(1)
                                .foregroundStyle(Theme.Palette.textFaint)
                            Text(piece.item.name).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textPrimary)
                                .lineLimit(2).multilineTextAlignment(.leading)
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("\(piece.slotLabel): \(piece.item.name)")
            }
        }
        .frame(width: size + 84)
    }
}

/// "Wearing this" and "Change", or a tick once he's said he's wearing it.
struct OutfitActions: View {
    let outfit: Outfit
    let worn: WearRecord?
    var wear: (Outfit) -> Void = { _ in }
    var change: (Outfit) -> Void = { _ in }

    var body: some View {
        HStack(spacing: Theme.Space.s) {
            if outfit.isWorn(worn) {
                Label("Wearing it", systemImage: "checkmark.circle.fill")
                    .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.success)
            } else {
                Button {
                    UINotificationFeedbackGenerator().notificationOccurred(.success)
                    wear(outfit)
                } label: { Label("Wearing this", systemImage: "checkmark") }
                .buttonStyle(.borderedProminent)
                .tint(Theme.Palette.accent)
                .foregroundStyle(Theme.Palette.background)
            }
            Button("Change", systemImage: "arrow.left.arrow.right") { change(outfit) }
                .buttonStyle(.bordered)
                .tint(Theme.Palette.textPrimary)
            Spacer()
        }
        .font(Theme.Font.body)
        .padding(.top, Theme.Space.xs)
        if let worn, !outfit.isWorn(worn), worn.source == "custom" {
            Text("You logged your own outfit for this day.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
        }
    }
}

/// The Bridge's morning Now card: today's outfit with "Wearing this", and "Change" into the Wardrobe.
struct BridgeOutfitRow: View {
    let outfit: BridgeOutfit
    var wear: (BridgeOutfit) -> Void = { _ in }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.xs) {
            Text(outfit.pick.saved.map { "Today's outfit · \($0.name)" } ?? "Today's outfit")
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
            HStack(alignment: .top, spacing: Theme.Space.s) {
                OutfitFigure(pieces: outfit.pick.pieces.map(\.item)).frame(width: 36, height: 79)
                OutfitRow(outfit: outfit.pick, size: 52)
            }
            .allowsHitTesting(false)
            Text(OutfitPickCard.short(outfit.pick.reason, main: nil)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            ForEach(outfit.pick.warnings, id: \.self) { warning in
                Label(warning, systemImage: "exclamationmark.triangle.fill").font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
            }
            HStack(spacing: Theme.Space.s) {
                if outfit.worn != nil {
                    Label(outfit.pick.isWorn(outfit.worn) ? "Wearing it" : "Logged", systemImage: "checkmark.circle.fill")
                        .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.success)
                } else {
                    Button {
                        UINotificationFeedbackGenerator().notificationOccurred(.success)
                        wear(outfit)
                    } label: { Label("Wearing this", systemImage: "checkmark") }
                    .buttonStyle(.borderedProminent).tint(Theme.Palette.accent).foregroundStyle(Theme.Palette.background)
                }
                NavigationLink(value: "wardrobe") { Label("Change", systemImage: "arrow.left.arrow.right") }
                    .buttonStyle(.bordered).tint(Theme.Palette.textPrimary)
            }
            .padding(.top, Theme.Space.xs)
        }
    }
}
