import SwiftUI

/// Routes: "look:<crew id>" opens the avatar builder.
enum LookRoute {
    static func value(_ id: Int) -> String { "look:\(id)" }
    static func id(from value: String) -> Int? { value.hasPrefix("look:") ? Int(value.dropFirst(5)) : nil }
}

/// A crew member's name and look: the name at the top, then the look part by part, with a live preview in four expressions.
/// Saving shows both everywhere at once and sends them to the ship when it can.
struct AvatarBuilderView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    let id: Int
    @State private var loader = ScreenLoader<[CrewConversation]>(key: "crew", path: "api/v2/crew")
    /// What trophies have unlocked (Phase 5 slice I); locked looks show with a padlock.
    @State private var rewards = ScreenLoader<RewardsScreen>(key: "rewards", path: "api/v2/rewards")
    @State private var look: AvatarSpec?
    @State private var name = ""
    @State private var part: AvatarPart = .skin
    @State private var expression: AvatarExpression = .neutral

    private var crew: CrewInfo? { loader.value?.compactMap(\.member).first { $0.id == id } }

    var body: some View {
        Group {
            if let crew, let look {
                builder(crew, look)
            } else if let message = loader.errorMessage {
                Text(message).foregroundStyle(Theme.Palette.textSecondary).padding()
            } else {
                ProgressView().tint(Theme.Palette.accent)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Theme.Palette.background.ignoresSafeArea())
        .navigationTitle(crew.map { LookBook.shared.name(for: $0) } ?? "Look")
        .toolbarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button("Randomise", systemImage: "dice") { randomise() }.disabled(look == nil)
            }
            ToolbarItem(placement: .confirmationAction) {
                Button("Save") { save() }.disabled(look == nil || ScoutWords.name(name) == nil)
            }
        }
        .task {
            await loader.load(using: app)
            start()
            await rewards.load(using: app)
        }
        .onChange(of: crew) { start() }
    }

    private func start() {
        guard look == nil, let crew else { return }
        look = LookBook.shared.look(for: crew)
        name = LookBook.shared.name(for: crew)
    }

    @ViewBuilder private func builder(_ crew: CrewInfo, _ look: AvatarSpec) -> some View {
        ScrollView {
            VStack(spacing: Theme.Space.m) {
                AvatarView(spec: look, expression: expression, backdrop: Theme.Avatar.backdrop(look, crew: crew))
                    .frame(width: 200, height: 200)
                    .animation(.snappy, value: look)
                    .accessibilityElement()
                    .accessibilityLabel("\(crew.name)'s look, \(expression.label.lowercased())")
                TextField("Name", text: $name)
                    .font(Theme.Font.heading).multilineTextAlignment(.center)
                    .textInputAutocapitalization(.words).submitLabel(.done)
                    .padding(.vertical, Theme.Space.xs).padding(.horizontal, Theme.Space.m)
                    .background(Theme.Palette.surfaceRaised, in: Capsule())
                    .accessibilityLabel("Name")
                Text(crew.role).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                Picker("Expression", selection: $expression) {
                    ForEach(AvatarExpression.allCases) { Text($0.label).tag($0) }
                }
                .pickerStyle(.segmented)

                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: Theme.Space.s) {
                        ForEach(AvatarPart.allCases) { item in
                            Button(item.label) { withAnimation(.snappy) { part = item } }
                                .font(Theme.Font.caption)
                                .padding(.horizontal, 12).padding(.vertical, 7)
                                .foregroundStyle(item == part ? Theme.Palette.background : Theme.Palette.textPrimary)
                                .background(item == part ? Theme.Palette.accent : Theme.Palette.surfaceRaised, in: Capsule())
                                .buttonStyle(.plain)
                        }
                    }
                }

                LazyVGrid(columns: [GridItem(.adaptive(minimum: 76), spacing: Theme.Space.s)], spacing: Theme.Space.s) {
                    ForEach(part.options, id: \.key) { option in
                        optionButton(crew, look, option)
                    }
                }
            }
            .padding(Theme.Space.m)
        }
    }

    /// A trophy look he hasn't unlocked yet (one already worn stays wearable).
    private func locked(_ option: String, in look: AvatarSpec) -> Bool {
        part.isReward(option) && look[part] != option && !(rewards.value?.unlockedLooks.contains(part.rewardKey(option)) ?? false)
    }

    private func optionButton(_ crew: CrewInfo, _ look: AvatarSpec, _ option: (key: String, label: String)) -> some View {
        let chosen = look[part] == option.key
        let isLocked = locked(option.key, in: look)
        var preview = look
        preview[part] = option.key
        return Button {
            UISelectionFeedbackGenerator().selectionChanged()
            self.look?[part] = option.key
        } label: {
            VStack(spacing: 4) {
                Group {
                    if part.isColour {
                        Circle().fill(Theme.Avatar.swatch(part, option.key, crewColour: Color(hex: crew.color)))
                            .padding(8)
                    } else {
                        AvatarView(spec: preview, expression: expression, backdrop: Theme.Palette.surfaceRaised)
                    }
                }
                .frame(width: 64, height: 64)
                .opacity(isLocked ? 0.35 : 1)
                .overlay(Circle().strokeBorder(chosen ? Theme.Palette.accent : .clear, lineWidth: 3))
                .overlay {
                    if isLocked { Image(systemName: "lock.fill").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary) }
                }
                Text(isLocked ? "Trophy" : option.label).font(Theme.Font.caption).lineLimit(1).minimumScaleFactor(0.8)
                    .foregroundStyle(chosen ? Theme.Palette.textPrimary : Theme.Palette.textSecondary)
            }
        }
        .buttonStyle(.plain)
        .disabled(isLocked)
        .accessibilityLabel(isLocked ? "\(part.label): \(option.label), unlocked by a trophy" : "\(part.label): \(option.label)")
        .accessibilityAddTraits(chosen ? .isSelected : [])
    }

    private func randomise() {
        var generator = SystemRandomNumberGenerator()
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        withAnimation(.snappy) { look = AvatarSpec.random(using: &generator) }
    }

    private func save() {
        guard let look, let crew, let newName = ScoutWords.name(name) else { return }
        UINotificationFeedbackGenerator().notificationOccurred(.success)
        let renamed = newName != LookBook.shared.name(for: crew)
        if renamed { LookBook.shared.rename(id, to: newName) }
        Task {
            await app.saveLook(id, look)
            if renamed { await app.renameCrew(id, newName) }
        }
        dismiss()
    }
}
