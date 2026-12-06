import SwiftUI

/// A meal photo waiting in the Kitchen (Phase 4, slice E). The Cook reads it on the ship; nothing counts until
/// Marcus checks the guess and logs it. If the Cook can't read it (no AI or the caps are used), he logs it himself.
struct MealPhotoCard: View {
    let suggestion: MealSuggestion
    let photoReader: Bool
    let check: () -> Void
    let logMyself: () -> Void
    let remove: () -> Void

    var body: some View {
        Card(tint: Theme.Palette.kitchen.opacity(0.35)) {
            HStack(alignment: .top, spacing: Theme.Space.m) {
                WardrobePhotoView(path: suggestion.photo, clientId: suggestion.clientId)
                    .frame(width: 84, height: 84)
                    .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
                VStack(alignment: .leading, spacing: Theme.Space.xs) {
                    switch suggestion.aiState {
                    case "ready":
                        Text(suggestion.name).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                        Text("About \(Kitchen.kj(suggestion.kj)). The Cook's guess; it counts once you log it.")
                            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    case "reading":
                        HStack(spacing: Theme.Space.xs) {
                            ProgressView().controlSize(.small).tint(Theme.Palette.kitchen)
                            Text("The Cook is looking at it…").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                        }
                        Text("You can carry on. It'll be here when it's ready.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    case "failed":
                        Text("The Cook couldn't make this one out").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                        Text("Log it yourself, or remove it.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    default:
                        Text("Waiting for the Cook").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                        Text(photoReader ? "Today's AI share is used, so it'll be read later. Or log it yourself now."
                                         : "Photo reading is off here. Log it yourself, or wait until it's back.")
                            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                }
                Spacer(minLength: 0)
            }
            HStack {
                if suggestion.aiState == "ready" {
                    Button("Check and log", action: check)
                        .buttonStyle(.borderedProminent).tint(Theme.Palette.kitchen).foregroundStyle(Theme.Palette.background)
                } else {
                    Button("Log it myself", action: logMyself).buttonStyle(.bordered).tint(Theme.Palette.kitchen)
                }
                Spacer()
                Button("Remove", role: .destructive, action: remove).buttonStyle(.borderless).font(Theme.Font.caption)
            }
            .disabled(suggestion.id <= 0)
        }
    }
}

/// Check the Cook's guess: the name, a portion slider (or his own kJ), then log it.
struct AcceptPhotoSheet: View {
    @Environment(\.dismiss) private var dismiss
    let suggestion: MealSuggestion
    let accept: (_ portion: Double, _ name: String, _ kj: Int?) -> Void
    @State private var name: String
    @State private var portion = 1.0
    @State private var ownNumber = false
    @State private var ownKj: Int?

    init(suggestion: MealSuggestion, accept: @escaping (_ portion: Double, _ name: String, _ kj: Int?) -> Void) {
        self.suggestion = suggestion
        self.accept = accept
        _name = State(initialValue: suggestion.name)
    }

    private var preview: MealEntry {
        Kitchen.accepted(suggestion, portion: portion, name: name, kj: ownNumber ? ownKj : nil)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    WardrobePhotoView(path: suggestion.photo, clientId: suggestion.clientId)
                        .frame(maxWidth: .infinity).frame(height: 200)
                        .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
                        .listRowInsets(EdgeInsets())
                }
                Section("What it is") {
                    TextField("Name", text: $name)
                    if !suggestion.items.isEmpty {
                        Text(suggestion.items.map { item in item.grams.map { "\(item.name) \(Kitchen.grams($0.rounded()))" } ?? item.name }
                            .joined(separator: " · "))
                            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                }
                Section {
                    if ownNumber {
                        TextField("kJ", value: $ownKj, format: .number).keyboardType(.numberPad)
                    } else {
                        VStack(alignment: .leading, spacing: Theme.Space.xs) {
                            Text(Kitchen.portion(portion)).font(Theme.Font.bodyStrong)
                            Slider(value: $portion, in: Kitchen.portionRange, step: 0.25)
                                .tint(Theme.Palette.kitchen)
                                .accessibilityLabel("Portion")
                                .accessibilityValue(Kitchen.portion(portion))
                        }
                    }
                    Toggle("Type my own kJ", isOn: $ownNumber.animation())
                } header: {
                    Text("How much you ate")
                } footer: {
                    Text("Slide left if you ate less than the photo shows, right if you had more.")
                }
                Section("It counts as") {
                    LabeledContent("Energy", value: Kitchen.kj(preview.kj))
                    LabeledContent("Protein", value: Kitchen.grams(preview.proteinG.rounded()))
                    LabeledContent("Carbs", value: Kitchen.grams(preview.carbsG.rounded()))
                    LabeledContent("Fat", value: Kitchen.grams(preview.fatG.rounded()))
                }
                .monospacedDigit()
            }
            .navigationTitle("Check the guess")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Log it") {
                        accept(portion, name.trimmingCharacters(in: .whitespaces), ownNumber ? ownKj : nil)
                        dismiss()
                    }
                    .disabled(ownNumber && !(1...40000).contains(ownKj ?? 0))
                }
            }
        }
    }
}
