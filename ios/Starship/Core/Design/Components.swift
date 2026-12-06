import SwiftUI

/// A rounded card on the dark base.
struct Card<Content: View>: View {
    var tint: Color = Theme.Palette.surface
    @ViewBuilder var content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.s) { content }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(Theme.Space.m)
            // Frosted, so the room behind shows through a little
            .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
            .background(tint.opacity(0.55), in: RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous).strokeBorder(Theme.Palette.displayEdge, lineWidth: 1))
    }
}

struct SectionTitle: View {
    let text: String
    var body: some View {
        Text(text.uppercased())
            .font(Theme.Font.caption)
            .tracking(1.2)
            .foregroundStyle(Theme.Palette.textFaint)
    }
}

/// The crew member's bubble: their initial in their colour, or a dashed empty seat.
struct CrewBubble: View {
    let crew: CrewInfo?
    var size: CGFloat = 44

    var body: some View {
        ZStack {
            if let crew {
                let look = LookBook.shared.look(for: crew)
                AvatarView(spec: look, backdrop: Theme.Avatar.backdrop(look, crew: crew))
            } else {
                Circle().strokeBorder(Theme.Palette.emptySeat, style: StrokeStyle(lineWidth: 2, dash: [4, 4]))
                Image(systemName: "person.fill").font(.system(size: size * 0.4)).foregroundStyle(Theme.Palette.emptySeat)
            }
        }
        .frame(width: size, height: size)
        .accessibilityLabel(crew.map { "\($0.name), \($0.role)" } ?? "Empty crew seat")
    }
}

struct Badge: View {
    let count: Int
    var body: some View {
        if count > 0 {
            Text("\(count)")
                .font(Theme.Font.badge)
                .foregroundStyle(.white)
                .padding(.horizontal, 8).padding(.vertical, 3)
                .background(Theme.Palette.badge, in: Capsule())
                .accessibilityLabel("\(count) need attention")
        }
    }
}

/// "Updated 08:12": every screen shows when its data was last fetched.
struct UpdatedStamp: View {
    let date: Date?
    var body: some View {
        if let date {
            Text("Updated \(date.formatted(date: .omitted, time: .shortened))")
                .font(Theme.Font.caption)
                .foregroundStyle(Theme.Palette.textFaint)
        }
    }
}

/// The calm banner when the Mac can't be reached.
struct OfflineBanner: View {
    @Environment(AppModel.self) private var app

    var body: some View {
        if app.isOffline {
            HStack(spacing: Theme.Space.s) {
                Image(systemName: "antenna.radiowaves.left.and.right.slash")
                Text(app.pendingWrites > 0 ? "Can't reach the ship. \(app.pendingWrites) change\(app.pendingWrites == 1 ? "" : "s") will sync later." : "Can't reach the ship. Showing what I last knew.")
            }
            .font(Theme.Font.caption)
            .foregroundStyle(Theme.Palette.textSecondary)
            .padding(.horizontal, Theme.Space.m).padding(.vertical, Theme.Space.s)
            .background(Theme.Palette.surfaceRaised, in: Capsule())
            .transition(.move(edge: .top).combined(with: .opacity))
        }
    }
}


/// Wraps a crew bubble (or anything) so tapping it opens that crew member's chat.
struct CrewChatLink<Label: View>: View {
    let crew: CrewInfo?
    @ViewBuilder var label: Label

    var body: some View {
        if let crew {
            NavigationLink(value: ChatRoute.value(for: String(crew.id))) { label }
                .buttonStyle(.plain)
                .accessibilityHint("Opens your chat with \(crew.name)")
        } else {
            label
        }
    }
}

/// The same in every room: the room's crew member floating in the corner, with their name.
/// Tap to open their chat; customising them lives in the chat.
struct RoomCrewButton: View {
    let crew: CrewInfo?
    var note: Bool = false

    var body: some View {
        if let crew {
            NavigationLink(value: ChatRoute.value(for: String(crew.id))) {
                VStack(spacing: 2) {
                    CrewBubble(crew: crew, size: 60)
                        .overlay(alignment: .topTrailing) {
                            if note { Circle().fill(Theme.Palette.badge).frame(width: 14, height: 14) }
                        }
                        .shadow(color: Theme.Palette.roomShadow.opacity(0.5), radius: 8, y: 4)
                    Text(LookBook.shared.name(for: crew))
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textPrimary)
                        .padding(.horizontal, 8).padding(.vertical, 2)
                        .background(.ultraThinMaterial, in: Capsule())
                        .lineLimit(1)
                }
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Chat with \(LookBook.shared.name(for: crew)), \(crew.role)")
        }
    }
}
