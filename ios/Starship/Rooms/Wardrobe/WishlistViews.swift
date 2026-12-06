import SwiftUI

// MARK: Models (slice F). Optional on the screen, so a Wardrobe cached by an older build still opens.

nonisolated struct WishlistItem: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var clientId: String
    var name: String
    var link: String
    var note: String
    var gapKey: String
    var status: String

    /// Only real web links open; anything else is shown as text.
    var url: URL? {
        guard let url = URL(string: link), ["http", "https"].contains(url.scheme?.lowercased() ?? "") else { return nil }
        return url
    }
}

nonisolated struct WardrobeGap: Codable, Hashable, Identifiable, Sendable {
    var key: String
    var title: String
    var detail: String
    var suggestion: String
    var layer: String
    var wishlistId: Int?
    var id: String { key }

    /// The two gaps that are about rain: a piece bought for one of them should cope with the wet.
    static let rainKeys: Set<String> = ["rain_outer", "rain_shoes"]
}

/// A wish being added or edited.
struct WishDraft: Identifiable, Hashable {
    var id = UUID()
    var wishId: Int?
    var name = ""
    var link = ""
    var note = ""
    var gapKey = ""
}

// MARK: Views

/// What the closet is missing, by plain rules. "Add to wishlist", or "Not now" for six months.
struct GapsCard: View {
    let gaps: [WardrobeGap]
    var add: (WardrobeGap) -> Void = { _ in }
    var hide: (WardrobeGap) -> Void = { _ in }

    var body: some View {
        Card {
            SectionTitle(text: "Gaps")
            ForEach(gaps) { gap in
                HStack(alignment: .top, spacing: Theme.Space.s) {
                    Image(systemName: Wardrobe.layerSymbols[gap.layer] ?? "hanger").foregroundStyle(Theme.Palette.accent).frame(width: 22)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(gap.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                        Text(gap.detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                    Spacer(minLength: Theme.Space.s)
                    if gap.wishlistId != nil {
                        Label("On the list", systemImage: "checkmark").font(Theme.Font.caption).foregroundStyle(Theme.Palette.success)
                    } else {
                        Menu {
                            Button("Add \(gap.suggestion.lowercased()) to wishlist", systemImage: "heart") { add(gap) }
                            Button("Not now", systemImage: "moon.zzz") { hide(gap) }
                        } label: {
                            Image(systemName: "plus.circle.fill").font(.system(size: 22)).foregroundStyle(Theme.Palette.accent)
                        }
                        .accessibilityLabel("Add \(gap.suggestion) to wishlist")
                    }
                }
                .padding(.vertical, 2)
            }
        }
    }
}

/// Pieces Marcus wants: a name, a link and a note. No prices or buying.
struct WishlistCard: View {
    let items: [WishlistItem]
    var add: () -> Void = {}
    var edit: (WishlistItem) -> Void = { _ in }
    var got: (WishlistItem) -> Void = { _ in }
    var remove: (WishlistItem) -> Void = { _ in }

    var body: some View {
        Card {
            HStack {
                SectionTitle(text: "Wishlist")
                Spacer()
                Button("Add", systemImage: "plus", action: add).font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
            }
            if items.isEmpty {
                Text("Nothing yet. Add a piece you'd like, with a link to find it again.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(items) { item in
                HStack(alignment: .top) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(item.name).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                        if !item.note.isEmpty {
                            Text(item.note).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        }
                        if let url = item.url {
                            Link(destination: url) {
                                Label(url.host() ?? item.link, systemImage: "link").font(Theme.Font.caption).lineLimit(1)
                            }
                            .foregroundStyle(Theme.Palette.accent)
                        }
                    }
                    Spacer()
                    Menu {
                        Button("Got it", systemImage: "bag") { got(item) }
                        Button("Edit", systemImage: "pencil") { edit(item) }
                        Button("Remove", systemImage: "trash", role: .destructive) { remove(item) }
                    } label: {
                        Image(systemName: "ellipsis.circle").font(.system(size: 20)).foregroundStyle(Theme.Palette.textSecondary)
                    }
                    .accessibilityLabel("Options for \(item.name)")
                }
                .padding(.vertical, 2)
            }
        }
    }
}

struct WishSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var draft: WishDraft
    var save: (WishDraft) -> Void

    var body: some View {
        NavigationStack {
            Form {
                TextField("What is it?", text: $draft.name)
                TextField("Link (optional)", text: $draft.link)
                    .keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
                TextField("Note (size, colour, where)", text: $draft.note, axis: .vertical)
            }
            .navigationTitle(draft.wishId == nil ? "Add to wishlist" : "Edit")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { save(draft); dismiss() }
                        .disabled(draft.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
        }
        .presentationDetents([.medium])
    }
}
