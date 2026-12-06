import SwiftUI

/// This week's dinners from saved meals, and the grocery list the ship builds from them (Phase 4, slice E).
/// Plain rules, no AI. Every change shows at once and is queued, so it works in the shop with no signal.
struct KitchenPlanView: View {
    @Environment(AppModel.self) var app
    let loader: ScreenLoader<KitchenScreen>
    @State private var newItem = ""
    @FocusState private var adding: Bool

    var body: some View {
        List {
            if let screen = loader.value {
                planSection(screen)
                grocerySection(screen)
            }
            UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity).listRowBackground(Color.clear)
        }
        .scrollContentBackground(.hidden)
        .background(Theme.Palette.background)
        .refreshable { await loader.refresh(using: app) }
        .navigationTitle("Dinners and groceries")
        .navigationBarTitleDisplayMode(.inline)
    }

    private func settle() {
        Task { if app.pendingWrites == 0 { await loader.refresh(using: app) } }
    }

    // MARK: Dinners

    private func planSection(_ screen: KitchenScreen) -> some View {
        Section {
            if screen.saved.isEmpty {
                Text("Save a meal first: log what you ate, then tap + on that meal and Save as a meal. Saved meals can be planned here.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(screen.plan ?? []) { day in
                HStack {
                    Text(day.label).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary).frame(width: 88, alignment: .leading)
                    Menu {
                        ForEach(screen.saved) { meal in
                            Button(meal.name) { plan(meal, serves: day.dinner?.serves ?? Double(meal.serves), on: day.day) }
                        }
                        if day.dinner != nil {
                            Divider()
                            Button("Nothing planned", systemImage: "xmark", role: .destructive) { plan(nil, serves: 1, on: day.day) }
                        }
                    } label: {
                        Text(day.dinner?.name ?? "Plan dinner")
                            .font(Theme.Font.body)
                            .foregroundStyle(day.dinner == nil ? Theme.Palette.textFaint : Theme.Palette.textPrimary)
                            .lineLimit(1)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .disabled(screen.saved.isEmpty)
                    if let dinner = day.dinner {
                        Stepper(value: Binding(get: { dinner.serves }, set: { serves in
                            plan(screen.saved.first { $0.id == dinner.recipeId }, serves: serves, on: day.day)
                        }), in: 1...12, step: 1) {
                            Text("\(Int(dinner.serves))").monospacedDigit().foregroundStyle(Theme.Palette.textSecondary)
                                .padding(.leading, Theme.Space.xs)
                        }
                        .fixedSize()
                        .accessibilityLabel("Serves")
                        .accessibilityValue("\(Int(dinner.serves))")
                    }
                }
            }
        } header: {
            Text("Dinners this week")
        } footer: {
            if screen.plan?.contains(where: { $0.dinner != nil }) == true {
                Text("The number is how many serves. The list below adds up what these dinners need.")
            }
        }
    }

    private func plan(_ meal: SavedMeal?, serves: Double, on day: String) {
        loader.update { Kitchen.plan(meal, serves: serves, on: day, in: &$0) }
        Task { await app.planDinner(day: day, recipeId: meal?.id, serves: serves); settle() }
    }

    // MARK: Groceries

    private func grocerySection(_ screen: KitchenScreen) -> some View {
        let lines = screen.groceries ?? []
        return Section {
            HStack {
                TextField("Add something to buy", text: $newItem)
                    .focused($adding)
                    .submitLabel(.done)
                    .onSubmit(add)
                if !newItem.trimmingCharacters(in: .whitespaces).isEmpty {
                    Button("Add", action: add).tint(Theme.Palette.kitchen)
                }
            }
            if lines.isEmpty {
                Text("Nothing on the list.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
            ForEach(lines) { line in
                Button { tick(line) } label: {
                    HStack {
                        Image(systemName: line.ticked ? "checkmark.circle.fill" : "circle")
                            .foregroundStyle(line.ticked ? Theme.Palette.kitchen : Theme.Palette.textFaint)
                            .font(.title3)
                        Text(line.name)
                            .strikethrough(line.ticked)
                            .foregroundStyle(line.ticked ? Theme.Palette.textFaint : Theme.Palette.textPrimary)
                        Spacer()
                        Text(line.amount).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).monospacedDigit()
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(line.ticked ? .isSelected : [])
                .swipeActions {
                    Button("Remove", systemImage: "trash", role: .destructive) {
                        Task { await app.changeGrocery(line.id, archived: true); settle() }
                    }
                }
            }
        } header: {
            HStack {
                Text("Grocery list")
                Spacer()
                if lines.contains(where: \.ticked) {
                    Button("Clear ticked") {
                        Task { await app.clearTickedGroceries(); settle() }
                    }
                    .font(Theme.Font.caption).textCase(nil).tint(Theme.Palette.kitchen)
                }
            }
        }
    }

    private func tick(_ line: GroceryLine) {
        UIImpactFeedbackGenerator(style: .soft).impactOccurred()
        loader.update { Kitchen.tick(line.id, !line.ticked, in: &$0) }
        Task { await app.changeGrocery(line.id, ticked: !line.ticked); settle() }
    }

    private func add() {
        let name = newItem.trimmingCharacters(in: .whitespaces)
        guard !name.isEmpty else { return }
        newItem = ""
        Task { await app.addGrocery(name: name, amount: ""); settle() }
    }
}
