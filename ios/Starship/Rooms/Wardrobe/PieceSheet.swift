import PhotosUI
import SwiftUI

/// Add or change one piece: its photo, name, what it is, colours, how warm, how dressy, rain, seasons and comfort.
/// Filling in the layer, kind, warmth and dressiness is enough for the outfit engine to use it.
struct PieceSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var draft: PieceDraft
    let screen: WardrobeScreen
    let save: (PieceDraft) -> Void
    @State private var picked: PhotosPickerItem?

    var body: some View {
        NavigationStack {
            Form {
                if draft.suggested {
                    Section {
                        Label("\(screen.stylist?.name ?? "The Stylist") filled these in from the photo. Change anything that's off, then tap Accept.",
                              systemImage: "sparkles")
                            .font(Theme.Font.caption)
                            .foregroundStyle(Theme.Palette.accent)
                    }
                }
                photoSection
                Section {
                    TextField("Name (for example, navy wool jumper)", text: $draft.name)
                        .textInputAutocapitalization(.sentences)
                    Picker("Layer", selection: $draft.layer) {
                        Text("Not sorted yet").tag("")
                        ForEach(Wardrobe.layerOrder, id: \.self) { key in Text(screen.layers[key] ?? key).tag(key) }
                    }
                    .onChange(of: draft.layer) { old, new in if old != new, screen.categories[new]?[draft.category] == nil { draft.category = "" } }
                    if !draft.layer.isEmpty {
                        Picker("Kind", selection: $draft.category) {
                            Text("Choose").tag("")
                            ForEach(Wardrobe.categories(draft.layer, in: screen), id: \.key) { kind in Text(kind.label).tag(kind.key) }
                        }
                    }
                } header: {
                    Text("What it is")
                } footer: {
                    if !ready { Text("Fill in the layer, kind, warmth and dressiness so it can go into outfit picks.") }
                }
                Section("Colours") { colourGrid }
                if !lookKeys.isEmpty { lookSection }
                Section {
                    ForEach(Wardrobe.scales, id: \.key) { scale in scaleRow(scale) }
                    Toggle("Good in the rain", isOn: $draft.rainOk)
                }
                Section("Seasons") {
                    seasonChips
                }
                Section {
                    Toggle("Favourite", isOn: $draft.favourite)
                    if !draft.isNew {
                        Picker("Right now", selection: $draft.status) {
                            ForEach(Wardrobe.statusOrder, id: \.self) { key in
                                Label(screen.statuses[key] ?? key, systemImage: Wardrobe.statusSymbols[key] ?? "circle").tag(key)
                            }
                        }
                    }
                    TextField("Notes", text: $draft.notes, axis: .vertical).lineLimit(1...4)
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background.ignoresSafeArea())
            .navigationTitle(draft.isNew ? "New piece" : "Change piece")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button(draft.suggested ? "Accept" : "Save") { save(draft); dismiss() }.disabled(!draft.canSave)
                }
            }
            .onChange(of: picked) { _, item in
                guard let item else { return }
                picked = nil
                Task {
                    if let data = try? await item.loadTransferable(type: Data.self), let small = WardrobePhotos.shrink(data) {
                        draft.photo = small
                    }
                }
            }
        }
        .presentationDetents([.large])
    }

    // MARK: How it looks on his figure

    private var lookKeys: [String] { draft.layer.isEmpty ? [] : (screen.lookKeys?[draft.layer] ?? []) }

    /// The piece as it'll be drawn, from the sheet's current choices.
    private var previewItem: WardrobeItem { draft.preview(in: screen, id: -1) }

    private var lookSection: some View {
        Section {
            HStack(alignment: .top, spacing: Theme.Space.m) {
                OutfitFigure(pieces: [previewItem], defaults: screen.lookDefaults)
                    .frame(width: 64, height: 140)
                    .padding(Theme.Space.xs)
                    .background(Theme.Palette.background.opacity(0.6), in: RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
                VStack(spacing: Theme.Space.xs) {
                    ForEach(lookKeys, id: \.self) { key in lookPicker(key) }
                    shadeRow
                }
            }
        } header: {
            Text("How it looks")
        } footer: {
            Text("For the drawing of you in Try it on. It starts from the usual look for the kind of piece.")
        }
    }

    private static let lookTitles = ["sleeves": "Sleeves", "neck": "Neckline", "fit": "Fit", "length": "Length", "pattern": "Pattern"]
    private static let lookOrder: [String: [String]] = [
        "sleeves": ["none", "short", "long"], "neck": ["crew", "v", "collar", "hood", "turtle", "lapel"],
        "fit": ["slim", "regular", "loose"], "length": ["short", "regular", "long"], "pattern": ["plain", "stripes", "check", "print"],
    ]

    private func lookPicker(_ key: String) -> some View {
        let usual = screen.lookDefaults?[draft.layer]?[draft.category]?[key] ?? Garment.usual[key] ?? ""
        let choices = Self.lookOrder[key] ?? Array((screen.lookOptions?[key] ?? [:]).keys).sorted()
        return Picker(Self.lookTitles[key] ?? key, selection: Binding(
            get: { draft.look[key] ?? usual },
            set: { value in draft.look[key] = value == usual ? nil : value })) {
            ForEach(choices, id: \.self) { choice in Text(screen.lookOptions?[key]?[choice] ?? choice).tag(choice) }
        }
    }

    private var shadeRow: some View {
        HStack {
            ColorPicker("Exact colour", selection: Binding(
                get: { draft.look["shade"].map { Color(hex: $0, fallback: Theme.Palette.metal) } ?? Garment(previewItem).main },
                set: { draft.look["shade"] = Self.hex($0) }), supportsOpacity: false)
            if draft.look["shade"] != nil {
                Button("Reset") { draft.look["shade"] = nil }.font(Theme.Font.caption)
            }
        }
    }

    static func hex(_ colour: Color) -> String {
        var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        UIColor(colour).getRed(&r, green: &g, blue: &b, alpha: &a)
        func byte(_ value: CGFloat) -> Int { Int((min(max(value, 0), 1) * 255).rounded()) }
        return String(format: "#%02X%02X%02X", byte(r), byte(g), byte(b))
    }

    private var ready: Bool {
        !draft.layer.isEmpty && !draft.category.isEmpty && draft.warmth != nil && draft.formality != nil
    }

    private var photoSection: some View {
        Section {
            HStack(spacing: Theme.Space.m) {
                Group {
                    if let data = draft.photo, let image = UIImage(data: data) {
                        Image(uiImage: image).resizable().scaledToFill()
                    } else {
                        WardrobePhotoView(path: draft.photoPath, clientId: draft.isNew ? nil : draft.clientId, layer: draft.layer)
                    }
                }
                .frame(width: 96, height: 96)
                .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
                PhotosPicker(selection: $picked, matching: .images) {
                    Label(draft.photo == nil && draft.photoPath == nil ? "Add a photo" : "Change photo", systemImage: "photo")
                }
            }
        }
    }

    private var colourGrid: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 72), spacing: Theme.Space.s)], alignment: .leading, spacing: Theme.Space.s) {
            ForEach(Wardrobe.colourOrder, id: \.self) { key in
                let on = draft.colours.contains(key)
                Button {
                    if on { draft.colours.removeAll { $0 == key } } else if draft.colours.count < 6 { draft.colours.append(key) }
                } label: {
                    HStack(spacing: Theme.Space.xs) {
                        ColourDot(key: key, size: 16)
                        Text(screen.colours[key] ?? key).font(Theme.Font.caption).lineLimit(1).minimumScaleFactor(0.8)
                    }
                    .padding(.horizontal, Theme.Space.s).padding(.vertical, Theme.Space.xs + 2)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(on ? Theme.Palette.accent.opacity(0.25) : Color.clear, in: Capsule())
                    .overlay(Capsule().strokeBorder(on ? Theme.Palette.accent : Theme.Palette.displayEdge, lineWidth: 1))
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(on ? .isSelected : [])
            }
        }
        .padding(.vertical, Theme.Space.xs)
    }

    private func scaleRow(_ scale: (key: String, title: String, low: String, high: String)) -> some View {
        VStack(alignment: .leading, spacing: Theme.Space.xs) {
            HStack {
                Text(scale.title)
                Spacer()
                Text(draft.scale(scale.key).map { "\($0) of 5" } ?? "Not set").foregroundStyle(Theme.Palette.textSecondary)
            }
            HStack(spacing: Theme.Space.xs) {
                Text(scale.low).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint).fixedSize()
                ForEach(1...5, id: \.self) { value in
                    let on = (draft.scale(scale.key) ?? 0) >= value
                    Button { draft.setScale(scale.key, value) } label: {
                        Capsule().fill(on ? Theme.Palette.accent : Theme.Palette.track).frame(height: 10)
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("\(scale.title) \(value) of 5")
                }
                Text(scale.high).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint).fixedSize()
            }
        }
        .padding(.vertical, Theme.Space.xs)
    }

    private var seasonChips: some View {
        VStack(alignment: .leading, spacing: Theme.Space.s) {
            HStack(spacing: Theme.Space.s) {
                ForEach(Wardrobe.seasonOrder, id: \.self) { key in
                    let on = draft.seasons.contains(key)
                    FilterChip(title: screen.seasons[key] ?? key, selected: on) {
                        if on { draft.seasons.removeAll { $0 == key } } else { draft.seasons.append(key) }
                    }
                }
            }
            Text(draft.seasons.isEmpty ? "None picked means any time of year." : "Picked for those seasons only.")
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
        }
        .padding(.vertical, Theme.Space.xs)
    }
}
