import PhotosUI
import SwiftUI

/// The Wardrobe: the closet, by layer. Add a piece from a photo, tag it, and mark it in the wash, lent or needing
/// repair. The Stylist suggests tags for new photos in the background; Marcus accepts or changes them. Opens from cache;
/// every change works offline.
struct WardrobeRoomView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<WardrobeScreen>(key: "wardrobe", path: "api/v2/wardrobe")
    @State private var layer: String?
    @State private var colour: String?
    @State private var season: String?
    @State private var readyOnly = false
    @State private var editing: PieceDraft?
    @State private var picked: PhotosPickerItem?
    @State private var choosingPhoto = false
    @State private var takingPhoto = false
    @State private var showingStyle = false
    @State private var customising: CustomiserStart?
    @State private var renaming: SavedOutfit?
    @State private var newName = ""
    @State private var wishing: WishDraft?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let screen = loader.value {
                    content(screen)
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .refreshable { await loader.refresh(using: app) }
        .navigationTitle("Wardrobe")
        .toolbarTitleDisplayMode(.large)
        .toolbar {
            Menu {
                Button("Choose a photo", systemImage: "photo.on.rectangle") { choosingPhoto = true }
                if CameraPicker.isAvailable {
                    Button("Take a photo", systemImage: "camera") { takingPhoto = true }
                }
                Button("Add without a photo", systemImage: "square.and.pencil") { editing = PieceDraft() }
            } label: { Label("Add a piece", systemImage: "plus") }
            .disabled(loader.value == nil)
        }
        .photosPicker(isPresented: $choosingPhoto, selection: $picked, matching: .images)
        .onChange(of: picked) { _, item in
            guard let item else { return }
            picked = nil
            Task {
                if let data = try? await item.loadTransferable(type: Data.self), let small = WardrobePhotos.shrink(data) {
                    editing = PieceDraft(photo: small)
                }
            }
        }
        .fullScreenCover(isPresented: $takingPhoto) {
            CameraPicker { data in
                if let data, let small = WardrobePhotos.shrink(data) { editing = PieceDraft(photo: small) }
            }
            .ignoresSafeArea()
        }
        .sheet(item: $editing) { draft in
            if let screen = loader.value {
                PieceSheet(draft: draft, screen: screen, save: save)
            }
        }
        .sheet(item: $customising) { start in
            if let screen = loader.value {
                OutfitCustomiser(screen: screen, start: start,
                                 wear: { ids, source, outfitId in wear(ids, source: source, outfitId: outfitId) },
                                 save: saveOutfit)
            }
        }
        .alert("Rename outfit", isPresented: Binding(get: { renaming != nil }, set: { if !$0 { renaming = nil } })) {
            TextField("Name", text: $newName)
            Button("Save") { if let outfit = renaming { rename(outfit, to: newName) } }
            Button("Cancel", role: .cancel) {}
        }
        .sheet(item: $wishing) { draft in WishSheet(draft: draft, save: saveWish) }
        .sheet(isPresented: $showingStyle, onDismiss: { Task { await loader.refresh(using: app) } }) { StyleSheet() }
        .task { await loader.load(using: app) }
    }

    // MARK: Sections

    @ViewBuilder private func content(_ screen: WardrobeScreen) -> some View {
        if let weather = screen.weather { WeatherCard(forecast: weather) }
        if let pick = screen.pick, !screen.items.isEmpty {
            OutfitPickCard(pick: pick, showRules: { showingStyle = true }, open: { editing = PieceDraft($0) },
                           wear: { outfit in wear(outfit.itemIds, source: outfit.saved == nil ? "pick" : "saved", outfitId: outfit.saved?.id) },
                           change: { outfit in
                               customising = CustomiserStart(itemIds: outfit.itemIds, source: outfit.saved == nil ? "pick" : "saved",
                                                             outfitId: outfit.saved?.id, name: outfit.saved?.name ?? "")
                           })
        }
        if let saved = screen.saved, !saved.isEmpty { savedOutfits(saved) }
        summary(screen)
        if screen.items.isEmpty {
            emptyCloset
        } else {
            filters(screen)
            closet(screen)
        }
        if let gaps = screen.gaps, !gaps.isEmpty {
            GapsCard(gaps: gaps, add: addGap, hide: hideGap)
        }
        if !screen.items.isEmpty || !(screen.wishlist ?? []).isEmpty {
            WishlistCard(items: screen.wishlist ?? [], add: { wishing = WishDraft() },
                         edit: { wishing = WishDraft(wishId: $0.id, name: $0.name, link: $0.link, note: $0.note, gapKey: $0.gapKey) },
                         got: gotWish, remove: { removeWish($0) })
        }
        if !screen.removed.isEmpty { removed(screen) }
    }

    private func summary(_ screen: WardrobeScreen) -> some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            SectionTitle(text: "The closet")
            HStack(alignment: .firstTextBaseline, spacing: Theme.Space.l) {
                stat("\(screen.counts.total)", screen.counts.total == 1 ? "piece" : "pieces")
                stat("\(screen.counts.available)", "ready to wear")
                if screen.counts.wash > 0 { stat("\(screen.counts.wash)", "in the wash") }
            }
            let stylist = screen.stylist?.name ?? "The Stylist"
            let suggested = screen.counts.suggested ?? 0
            let tagging = screen.counts.tagging ?? 0
            let toTag = max(0, screen.counts.needsTags - suggested - tagging)
            if suggested > 0 {
                Label("\(stylist) suggested tags for \(suggested == 1 ? "1 piece" : "\(suggested) pieces"). Check them: tap one, or long-press to accept.",
                      systemImage: "sparkles")
                    .font(Theme.Font.caption)
                    .foregroundStyle(Theme.Palette.accent)
            }
            if tagging > 0 {
                Label("\(stylist) is looking at \(tagging == 1 ? "1 new photo" : "\(tagging) new photos").", systemImage: "eye")
                    .font(Theme.Font.caption)
                    .foregroundStyle(Theme.Palette.textSecondary)
            }
            if toTag > 0 {
                Label("\(toTag) still to tag. Tap one to fill in what it is, how warm and how dressy.", systemImage: "tag")
                    .font(Theme.Font.caption)
                    .foregroundStyle(Theme.Palette.warning)
            }
        }
    }

    private func stat(_ value: String, _ label: String) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(value).font(Theme.Font.title).foregroundStyle(Theme.Palette.textPrimary)
            Text(label).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
        }
    }

    private var emptyCloset: some View {
        Card {
            Text("Start the closet").font(Theme.Font.heading)
            Text("Add a piece from a photo. Tag what it is, how warm and how dressy, and the Wardrobe can start picking outfits.")
                .font(Theme.Font.body)
                .foregroundStyle(Theme.Palette.textSecondary)
            Button { choosingPhoto = true } label: {
                Label("Choose a photo", systemImage: "photo.on.rectangle").frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .tint(Theme.Palette.accent)
        }
    }

    private func filters(_ screen: WardrobeScreen) -> some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: Theme.Space.s) {
                FilterChip(title: "All", selected: layer == nil) { layer = nil }
                ForEach(Wardrobe.layerOrder.filter { key in screen.items.contains { $0.layer == key } }, id: \.self) { key in
                    FilterChip(title: screen.layers[key] ?? key, selected: layer == key) { layer = layer == key ? nil : key }
                }
                Menu {
                    Toggle("Ready to wear only", isOn: $readyOnly)
                    Picker("Colour", selection: $colour) {
                        Text("Any colour").tag(String?.none)
                        ForEach(Wardrobe.colourOrder.filter { key in screen.items.contains { $0.colours.contains(key) } }, id: \.self) { key in
                            Text(screen.colours[key] ?? key).tag(String?.some(key))
                        }
                    }
                    Picker("Season", selection: $season) {
                        Text("Any season").tag(String?.none)
                        ForEach(Wardrobe.seasonOrder, id: \.self) { key in Text(screen.seasons[key] ?? key).tag(String?.some(key)) }
                    }
                } label: {
                    FilterChip(title: filterLabel(screen), selected: readyOnly || colour != nil || season != nil, symbol: "line.3.horizontal.decrease") {}
                        .allowsHitTesting(false)
                }
            }
        }
    }

    private func filterLabel(_ screen: WardrobeScreen) -> String {
        let parts = [readyOnly ? "Ready" : nil, colour.flatMap { screen.colours[$0] }, season.flatMap { screen.seasons[$0] }].compactMap { $0 }
        return parts.isEmpty ? "Filter" : parts.joined(separator: " · ")
    }

    private func shown(_ screen: WardrobeScreen) -> [WardrobeItem] {
        screen.items.filter { item in
            (layer == nil || item.layer == layer)
                && (!readyOnly || item.isAvailable)
                && (colour == nil || item.colours.contains(colour!))
                && (season == nil || item.seasons.isEmpty || item.seasons.contains(season!))
        }
    }

    @ViewBuilder private func closet(_ screen: WardrobeScreen) -> some View {
        let rows = shown(screen)
        if rows.isEmpty {
            Text("Nothing matches. Try another filter.")
                .font(Theme.Font.body)
                .foregroundStyle(Theme.Palette.textSecondary)
        }
        let groups = layer == nil ? (Wardrobe.layerOrder + [""]).map { key in (key, rows.filter { $0.layer == key }) } : [(layer!, rows)]
        ForEach(groups.filter { !$0.1.isEmpty }, id: \.0) { key, items in
            SectionTitle(text: screen.layers[key] ?? "Not sorted yet")
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 104), spacing: Theme.Space.s)], spacing: Theme.Space.s) {
                ForEach(items) { item in
                    Button { editing = PieceDraft(item) } label: { PieceTile(item: item) }
                        .buttonStyle(.plain)
                        .disabled(item.id < 0)
                        .contextMenu { menu(for: item) }
                }
            }
        }
    }

    @ViewBuilder private func menu(for item: WardrobeItem) -> some View {
        if item.isSuggested {
            Button("Accept the tags", systemImage: "checkmark.seal") { accept(item) }
            Divider()
        }
        ForEach(Wardrobe.statusOrder.filter { $0 != item.status }, id: \.self) { status in
            Button(loader.value?.statuses[status] ?? status, systemImage: Wardrobe.statusSymbols[status] ?? "circle") {
                setStatus(item, status)
            }
        }
        Button(item.favourite ? "Not a favourite" : "Favourite", systemImage: item.favourite ? "star.slash" : "star") {
            change(item) { $0.favourite.toggle() } edit: { WardrobeItemEdit(favourite: !item.favourite) }
        }
        Divider()
        Button("Remove", systemImage: "trash", role: .destructive) { setStatus(item, "removed") }
    }

    private func removed(_ screen: WardrobeScreen) -> some View {
        DisclosureGroup {
            ForEach(screen.removed) { piece in
                HStack {
                    Text(piece.name).foregroundStyle(Theme.Palette.textSecondary)
                    Spacer()
                    Button("Bring back") { bringBack(piece) }.foregroundStyle(Theme.Palette.accent)
                }
                .padding(.vertical, Theme.Space.xs)
            }
        } label: {
            SectionTitle(text: "Removed (\(screen.removed.count))")
        }
        .tint(Theme.Palette.textFaint)
    }

    // MARK: Changes (optimistic, then queued)

    private func settle() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    private func save(_ draft: PieceDraft) {
        guard let screen = loader.value else { return }
        // Keep the photo on the phone first, so the tile shows it straight away, even offline.
        if let photo = draft.photo { WardrobePhotos.keepLocal(photo, clientId: draft.clientId) }
        if draft.isNew {
            loader.update { $0.items.insert(draft.preview(in: screen, id: AppModel.localId()), at: 0); recount(&$0) }
            Task { await app.addWardrobeItem(draft.newItem, photo: draft.photo); await settle() }
            return
        }
        guard let id = draft.itemId else { return }
        var shown = draft.preview(in: screen, id: id)
        if draft.photo != nil { shown.photo = nil }  // show the new local photo until the ship has it
        loader.update { screen in
            if let index = screen.items.firstIndex(where: { $0.id == id }) { screen.items[index] = shown }
            recount(&screen)
        }
        Task {
            await app.editWardrobeItem(id, draft.edit)
            if let photo = draft.photo { await app.replaceWardrobePhoto(id, clientId: draft.clientId, photo: photo) }
            await settle()
        }
    }

    /// Take the Stylist's suggestion as it is. Incomplete tags go back to "To tag".
    private func accept(_ item: WardrobeItem) {
        change(item) { $0.tagState = $0.isComplete ? "confirmed" : "needs_tags" } edit: { WardrobeItemEdit(accept: true) }
    }

    private func setStatus(_ item: WardrobeItem, _ status: String) {
        change(item) { row in
            row.status = status
            row.statusLabel = loader.value?.statuses[status] ?? status
        } edit: { WardrobeItemEdit(status: status) }
    }

    private func change(_ item: WardrobeItem, _ local: @escaping (inout WardrobeItem) -> Void, edit: () -> WardrobeItemEdit) {
        let body = edit()
        loader.update { screen in
            guard let index = screen.items.firstIndex(where: { $0.id == item.id }) else { return }
            local(&screen.items[index])
            if screen.items[index].status == "removed" {
                screen.removed.insert(RemovedPiece(id: item.id, name: item.name), at: 0)
                screen.items.remove(at: index)
            }
            recount(&screen)
        }
        Task { await app.editWardrobeItem(item.id, body); await settle() }
    }

    // MARK: Outfits (slice E)

    private func savedOutfits(_ saved: [SavedOutfit]) -> some View {
        Card {
            SectionTitle(text: "Saved outfits")
            ForEach(saved) { outfit in
                Button {
                    customising = CustomiserStart(itemIds: outfit.itemIds, source: "saved", outfitId: outfit.id, name: outfit.name)
                } label: {
                    VStack(alignment: .leading, spacing: Theme.Space.xs) {
                        HStack {
                            Text(outfit.name).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                            if !outfit.ready {
                                Text("Something's not ready").font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
                            }
                        }
                        HStack(spacing: Theme.Space.xs) {
                            OutfitFigure(pieces: outfit.pieces.map(\.item), defaults: loader.value?.lookDefaults)
                                .frame(width: 26, height: 57)
                                .padding(.trailing, Theme.Space.xs)
                            ForEach(outfit.pieces, id: \.item.id) { piece in
                                Color.clear.frame(width: 44, height: 44)
                                    .overlay { WardrobePhotoView(path: piece.item.photo, clientId: piece.item.clientId, layer: piece.item.layer) }
                                    .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
                            }
                        }
                    }
                }
                .buttonStyle(.plain)
                .contextMenu {
                    Button("Wearing this today", systemImage: "checkmark") { wear(outfit.itemIds, source: "saved", outfitId: outfit.id) }
                    Button("Rename", systemImage: "pencil") { newName = outfit.name; renaming = outfit }
                    Button("Remove", systemImage: "trash", role: .destructive) { remove(outfit) }
                }
            }
        }
    }

    private func wear(_ ids: [Int], source: String, outfitId: Int?) {
        let date = loader.value?.pick?.date
        loader.update { screen in
            let wearing = screen.pick?.wearing(ids, outfitId: outfitId, items: screen.items, saved: screen.saved ?? [], layers: screen.layers)
            screen.pick?.wearing = wearing
            screen.pick?.worn = WearRecord(id: nil, date: date ?? "", itemIds: ids, outfitId: outfitId, source: source)
        }
        Task { await app.wear(ids, date: date, source: source, outfitId: outfitId); await settle() }
    }

    private func saveOutfit(_ name: String, _ ids: [Int]) {
        guard let screen = loader.value else { return }
        let pieces = ids.compactMap { id in screen.items.first { $0.id == id } }
            .map { OutfitPiece(slot: $0.layer, slotLabel: screen.layers[$0.layer] ?? $0.layer, item: $0) }
        loader.update { $0.saved = ($0.saved ?? []) + [SavedOutfit(id: AppModel.localId(), clientId: "", name: name, itemIds: ids, pieces: pieces, ready: true)] }
        Task { await app.saveOutfit(name: name, itemIds: ids); await settle() }
    }

    private func rename(_ outfit: SavedOutfit, to name: String) {
        let trimmed = name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        loader.update { screen in
            if let index = screen.saved?.firstIndex(where: { $0.id == outfit.id }) { screen.saved?[index].name = trimmed }
        }
        Task { await app.changeOutfit(outfit.id, name: trimmed); await settle() }
    }

    private func remove(_ outfit: SavedOutfit) {
        withAnimation(.snappy) { loader.update { $0.saved?.removeAll { $0.id == outfit.id } } }
        Task { await app.changeOutfit(outfit.id, archived: true); await settle() }
    }

    // MARK: Wishlist and gaps (slice F)

    private func saveWish(_ draft: WishDraft) {
        let name = draft.name.trimmingCharacters(in: .whitespacesAndNewlines)
        let link = draft.link.trimmingCharacters(in: .whitespacesAndNewlines)
        let note = draft.note.trimmingCharacters(in: .whitespacesAndNewlines)
        if let id = draft.wishId {
            loader.update { screen in
                guard let index = screen.wishlist?.firstIndex(where: { $0.id == id }) else { return }
                screen.wishlist?[index].name = name
                screen.wishlist?[index].link = link
                screen.wishlist?[index].note = note
            }
            Task { await app.changeWish(id, name: name, link: link, note: note); await settle() }
        } else {
            loader.update { screen in
                screen.wishlist = (screen.wishlist ?? []) + [WishlistItem(id: AppModel.localId(), clientId: "", name: name, link: link, note: note,
                                                                         gapKey: draft.gapKey, status: "wanted")]
            }
            Task { await app.addWish(name: name, link: link, note: note, gapKey: draft.gapKey); await settle() }
        }
    }

    private func addGap(_ gap: WardrobeGap) {
        let id = AppModel.localId()
        loader.update { screen in
            screen.wishlist = (screen.wishlist ?? []) + [WishlistItem(id: id, clientId: "", name: gap.suggestion, link: "", note: "",
                                                                     gapKey: gap.key, status: "wanted")]
            if let index = screen.gaps?.firstIndex(where: { $0.key == gap.key }) { screen.gaps?[index].wishlistId = id }
        }
        Task { await app.addWish(name: gap.suggestion, link: "", note: "", gapKey: gap.key); await settle() }
    }

    private func hideGap(_ gap: WardrobeGap) {
        withAnimation(.snappy) { loader.update { $0.gaps?.removeAll { $0.key == gap.key } } }
        Task { await app.hideGap(gap.key); await settle() }
    }

    /// "Got it": off the list (kept on the ship), and straight into adding it to the closet.
    private func gotWish(_ item: WishlistItem) {
        withAnimation(.snappy) { loader.update { $0.wishlist?.removeAll { $0.id == item.id } } }
        Task { await app.changeWish(item.id, status: "got"); await settle() }
        var draft = PieceDraft()
        draft.name = item.name
        // Bought to fill a gap: start the piece in that gap's layer.
        if let gap = loader.value?.gaps?.first(where: { $0.key == item.gapKey }) { draft.layer = gap.layer }
        draft.rainOk = WardrobeGap.rainKeys.contains(item.gapKey)
        editing = draft
    }

    private func removeWish(_ item: WishlistItem) {
        withAnimation(.snappy) { loader.update { $0.wishlist?.removeAll { $0.id == item.id } } }
        Task { await app.changeWish(item.id, status: "removed"); await settle() }
    }

    private func bringBack(_ piece: RemovedPiece) {
        loader.update { $0.removed.removeAll { $0.id == piece.id } }
        Task { await app.editWardrobeItem(piece.id, WardrobeItemEdit(status: "available")); await loader.refresh(using: app) }
    }

    private func recount(_ screen: inout WardrobeScreen) {
        screen.counts = WardrobeCounts(total: screen.items.count, available: screen.items.filter(\.isAvailable).count,
                                       wash: screen.items.filter { $0.status == "wash" }.count,
                                       needsTags: screen.items.filter(\.needsTags).count,
                                       suggested: screen.items.filter(\.isSuggested).count,
                                       tagging: min(screen.counts.tagging ?? 0, screen.items.filter { $0.tagState == "needs_tags" }.count))
    }
}

// MARK: Pieces

/// One piece in the closet grid: its photo, name, and a mark when it's away or still to tag.
struct PieceTile: View {
    let item: WardrobeItem

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.xs) {
            // A square that fills the column, with the photo cropped to it (a wide photo must not widen the tile).
            Color.clear
                .aspectRatio(1, contentMode: .fit)
                .overlay { WardrobePhotoView(path: item.photo, clientId: item.clientId, layer: item.layer) }
                .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
                .overlay(alignment: .topTrailing) {
                    if item.favourite {
                        Image(systemName: "star.fill").font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
                            .padding(Theme.Space.xs).background(.ultraThinMaterial, in: Circle()).padding(Theme.Space.xs)
                    }
                }
                .overlay(alignment: .bottomLeading) {
                    if !item.isAvailable {
                        Label(item.statusLabel, systemImage: Wardrobe.statusSymbols[item.status] ?? "circle")
                            .font(Theme.Font.caption).labelStyle(.iconOnly)
                            .padding(Theme.Space.xs + 2).background(.ultraThinMaterial, in: Circle()).padding(Theme.Space.xs)
                    }
                }
                .opacity(item.isAvailable ? 1 : 0.55)
            Text(item.name)
                .font(Theme.Font.caption)
                .foregroundStyle(Theme.Palette.textPrimary)
                .lineLimit(1)
            HStack(spacing: 3) {
                if item.needsTags {
                    Text(item.tagState == "suggested" ? "Check tags" : "To tag")
                        .font(Theme.Font.displayLabel)
                        .foregroundStyle(Theme.Palette.warning)
                } else {
                    ForEach(item.colours.prefix(4), id: \.self) { ColourDot(key: $0, size: 9) }
                }
            }
            .frame(height: 10)
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel([item.name, item.isAvailable ? nil : item.statusLabel, item.needsTags ? "still to tag" : nil]
            .compactMap { $0 }.joined(separator: ", "))
        .accessibilityHint("Opens the piece to change it")
    }
}

struct ColourDot: View {
    let key: String
    var size: CGFloat = 14

    var body: some View {
        Group {
            if key == "pattern" {
                Circle().fill(Theme.Clothing.pattern)
            } else {
                Circle().fill(Theme.Clothing.swatches[key] ?? Theme.Palette.metal)
            }
        }
        .frame(width: size, height: size)
        .overlay(Circle().strokeBorder(Theme.Clothing.swatchEdge, lineWidth: 0.5))
    }
}

struct FilterChip: View {
    let title: String
    let selected: Bool
    var symbol: String?
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: Theme.Space.xs) {
                if let symbol { Image(systemName: symbol) }
                Text(title)
            }
            .font(Theme.Font.caption)
            .padding(.horizontal, Theme.Space.m - 4).padding(.vertical, Theme.Space.s - 2)
            .foregroundStyle(selected ? Theme.Palette.background : Theme.Palette.textPrimary)
            .background(selected ? Theme.Palette.accent : Theme.Palette.surface.opacity(0.8), in: Capsule())
            .overlay(Capsule().strokeBorder(Theme.Palette.displayEdge, lineWidth: selected ? 0 : 1))
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

/// The camera, when the phone has one (not in the simulator). Hands back the photo as JPEG data.
struct CameraPicker: UIViewControllerRepresentable {
    static var isAvailable: Bool { UIImagePickerController.isSourceTypeAvailable(.camera) }
    let done: (Data?) -> Void
    @Environment(\.dismiss) private var dismiss

    func makeUIViewController(context: Context) -> UIImagePickerController {
        let picker = UIImagePickerController()
        picker.sourceType = .camera
        picker.delegate = context.coordinator
        return picker
    }

    func updateUIViewController(_ controller: UIImagePickerController, context: Context) {}

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    final class Coordinator: NSObject, UIImagePickerControllerDelegate, UINavigationControllerDelegate {
        let parent: CameraPicker
        init(_ parent: CameraPicker) { self.parent = parent }

        func imagePickerController(_ picker: UIImagePickerController, didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]) {
            parent.done((info[.originalImage] as? UIImage)?.jpegData(compressionQuality: 0.9))
            parent.dismiss()
        }

        func imagePickerControllerDidCancel(_ picker: UIImagePickerController) {
            parent.done(nil)
            parent.dismiss()
        }
    }
}
