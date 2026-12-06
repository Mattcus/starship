import SwiftUI

/// Where the customiser starts: the day's pick, an alternative, or a saved outfit.
struct CustomiserStart: Identifiable, Hashable {
    let id = UUID()
    var itemIds: [Int]
    var source = "pick"  // pick or saved; anything he changes becomes custom
    var outfitId: Int?
    var name = ""
}

/// The character customiser: Marcus's figure with the outfit on (drawn, `OutfitFigure`), one layer per row below. Swipe a layer to try another piece; the
/// ship checks the reason and warnings straight away. "Wearing this" logs it; "Save" names it for another day.
/// The rows keep the real photos; the figure is the drawn version of the same pieces.
struct OutfitCustomiser: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    let screen: WardrobeScreen
    let start: CustomiserStart
    var wear: (_ itemIds: [Int], _ source: String, _ outfitId: Int?) -> Void = { _, _, _ in }
    var save: (_ name: String, _ itemIds: [Int]) -> Void = { _, _ in }

    @State private var chosen: [String: Int] = [:]
    @State private var check: OutfitCheck?
    @State private var offline = false
    @State private var naming = false
    @State private var name = ""

    private static let slots = ["outer", "top", "bottom", "one_piece", "shoes"]

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                // Him with the outfit on, always in view while he swipes the rows below.
                OutfitFigure(pieces: itemIds.compactMap { itemsById[$0] }, defaults: screen.lookDefaults)
                    .frame(height: 230)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, Theme.Space.s)
                    .background(Theme.Palette.surfaceRaised.opacity(0.5))
                    .animation(.snappy, value: itemIds)
                ScrollView {
                    VStack(spacing: Theme.Space.s) {
                        ForEach(rows, id: \.slot) { row in
                            LayerPager(row: row, items: itemsById, selection: binding(for: row.slot))
                        }
                        verdict
                    }
                    .padding(Theme.Space.m)
                }
            }
            .background(Theme.Palette.background)
            .navigationTitle(start.name.isEmpty ? "Try it on" : start.name)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Close") { dismiss() } }
                ToolbarItem(placement: .primaryAction) {
                    Button("Save", systemImage: "bookmark") { name = start.name; naming = true }
                        .disabled(!wearable)
                }
            }
            .safeAreaInset(edge: .bottom) {
                Button {
                    UINotificationFeedbackGenerator().notificationOccurred(.success)
                    wear(itemIds, unchanged ? start.source : "custom", unchanged ? start.outfitId : nil)
                    dismiss()
                } label: {
                    Label("Wearing this", systemImage: "checkmark").font(Theme.Font.bodyStrong).frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
                .tint(Theme.Palette.accent)
                .foregroundStyle(Theme.Palette.background)
                .controlSize(.large)
                .disabled(!wearable)
                .padding(Theme.Space.m)
            }
            .alert("Save this outfit", isPresented: $naming) {
                TextField("Name", text: $name)
                Button("Save") {
                    let trimmed = name.trimmingCharacters(in: .whitespacesAndNewlines)
                    if !trimmed.isEmpty { save(trimmed, itemIds) }
                }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("Saved outfits come up first on days they fit.")
            }
            .task(id: itemIds) { await recheck() }
            .onAppear(perform: begin)
        }
    }

    // MARK: Layers

    struct Row: Hashable {
        let slot: String
        let label: String
        let ids: [Int]
        let optional: Bool  // can be left off (an outer layer; top and bottom when there's a one-piece)
    }

    private var itemsById: [Int: WardrobeItem] { Dictionary(screen.items.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first }) }

    /// Every ready piece per slot, best first (the ship's order; ready pieces in the closet as a fallback).
    private var rows: [Row] {
        let ranked = Dictionary((screen.pick?.options ?? []).map { ($0.slot, $0) }, uniquingKeysWith: { first, _ in first })
        let hasOnePiece = !(ids(for: "one_piece", ranked: ranked)).isEmpty
        return Self.slots.compactMap { slot in
            let ids = ids(for: slot, ranked: ranked)
            guard !ids.isEmpty else { return nil }
            let label = ranked[slot]?.slotLabel ?? screen.layers[slot] ?? slot
            return Row(slot: slot, label: label, ids: ids,
                       optional: slot == "outer" || slot == "one_piece" || (hasOnePiece && (slot == "top" || slot == "bottom")))
        }
    }

    private func ids(for slot: String, ranked: [String: OutfitOptions]) -> [Int] {
        if let ids = ranked[slot]?.itemIds { return ids.filter { itemsById[$0] != nil } }
        return screen.items.filter { $0.layer == slot && $0.status == "available" && !$0.needsTags }.map(\.id)
    }

    private func binding(for slot: String) -> Binding<Int> {
        Binding(get: { chosen[slot] ?? LayerPager.none },
                set: { value in
                    chosen[slot] = value == LayerPager.none ? nil : value
                    // A one-piece replaces the top and bottom, and the other way round.
                    if slot == "one_piece", value != LayerPager.none { chosen["top"] = nil; chosen["bottom"] = nil }
                    if slot == "top" || slot == "bottom", value != LayerPager.none { chosen["one_piece"] = nil }
                })
    }

    private func begin() {
        guard chosen.isEmpty else { return }
        for id in start.itemIds {
            if let item = itemsById[id], Self.slots.contains(item.layer), chosen[item.layer] == nil { chosen[item.layer] = id }
        }
        // A row that can't be left empty shows its first piece, so choose it: what he sees is what he logs.
        let onePiece = chosen["one_piece"] != nil
        for row in rows where !row.optional && chosen[row.slot] == nil {
            if onePiece, row.slot == "top" || row.slot == "bottom" { continue }
            chosen[row.slot] = row.ids.first
        }
    }

    private var itemIds: [Int] { Self.slots.compactMap { chosen[$0] } }
    private var unchanged: Bool { Set(itemIds) == Set(start.itemIds) }
    private var wearable: Bool { (chosen["top"] != nil && chosen["bottom"] != nil) || chosen["one_piece"] != nil }

    // MARK: The verdict

    @ViewBuilder private var verdict: some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            if let check, Set(check.itemIds) == Set(itemIds) {
                Text(check.reason).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                ForEach(check.warnings, id: \.self) { warning in
                    Label(warning, systemImage: "exclamationmark.triangle.fill")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
                }
                if check.warnings.isEmpty {
                    Label("Good for the day", systemImage: "checkmark.circle.fill")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.success)
                }
            } else if offline {
                Text("Can't check this one offline. You can still wear it or save it.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            } else {
                ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
            }
        }
    }

    private func recheck() async {
        guard !itemIds.isEmpty else { return }
        try? await Task.sleep(for: .milliseconds(250))  // a quick run of swipes asks once
        guard !Task.isCancelled else { return }
        do {
            check = try await app.checkOutfit(itemIds, date: screen.pick?.date)
            offline = false
        } catch {
            if !Task.isCancelled { offline = true }
        }
    }

    /// Marcus's own look for now: a steady default until he has a look of his own.
    static let captainSeed = 1
}

/// One layer on the avatar: swipe left and right through the pieces for that slot.
struct LayerPager: View {
    static let none = -1
    let row: OutfitCustomiser.Row
    let items: [Int: WardrobeItem]
    @Binding var selection: Int

    private var pages: [Int] { (row.optional ? [Self.none] : []) + row.ids }

    var body: some View {
        VStack(spacing: Theme.Space.xs) {
            HStack {
                Text(row.label.uppercased()).font(Theme.Font.displayLabel).tracking(1.2).foregroundStyle(Theme.Palette.textFaint)
                Spacer()
                Text(position).font(Theme.Font.displayLabel).foregroundStyle(Theme.Palette.textFaint)
            }
            TabView(selection: $selection) {
                ForEach(pages, id: \.self) { id in
                    page(id).tag(id)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .never))
            .frame(height: height)
        }
        .padding(.horizontal, inset)
    }

    @ViewBuilder private func page(_ id: Int) -> some View {
        if id == Self.none {
            RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
                .strokeBorder(Theme.Palette.textFaint, style: StrokeStyle(lineWidth: 1.5, dash: [6, 5]))
                .overlay { Text(row.slot == "outer" ? "No layer" : "None").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary) }
                .padding(.horizontal, Theme.Space.l)
        } else if let item = items[id] {
            HStack(spacing: Theme.Space.s) {
                Image(systemName: "chevron.left").foregroundStyle(Theme.Palette.textFaint).opacity(pages.first == id ? 0 : 1)
                Color.clear
                    .overlay { WardrobePhotoView(path: item.photo, clientId: item.clientId, layer: item.layer) }
                    .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
                    .overlay(alignment: .bottomLeading) {
                        Text(item.name).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textPrimary).lineLimit(1)
                            .padding(.horizontal, Theme.Space.s).padding(.vertical, Theme.Space.xs)
                            .background(.ultraThinMaterial, in: Capsule()).padding(Theme.Space.s)
                    }
                Image(systemName: "chevron.right").foregroundStyle(Theme.Palette.textFaint).opacity(pages.last == id ? 0 : 1)
            }
            .accessibilityElement(children: .combine)
            .accessibilityLabel("\(row.label): \(item.name)")
        }
    }

    private var position: String {
        guard let index = pages.firstIndex(of: selection) else { return "" }
        return "\(index + 1) of \(pages.count)"
    }

    /// Roughly body-shaped: wide layers on top, narrower legs, small shoes.
    private var height: CGFloat {
        switch row.slot {
        case "outer", "one_piece": 150
        case "top": 130
        case "bottom": 150
        default: 80
        }
    }

    private var inset: CGFloat {
        switch row.slot {
        case "outer": 0
        case "top": Theme.Space.m
        case "bottom": Theme.Space.l
        default: Theme.Space.xl
        }
    }
}
