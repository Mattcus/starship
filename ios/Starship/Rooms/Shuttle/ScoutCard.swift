import SwiftUI

/// The Scout at the top of the Shuttle. Before there is one, Marcus chooses a name (then a look).
/// After, it shows this week's picks: anchor income first, then fit, then effort. Plain rules, no AI.
struct ScoutCard: View {
    @Environment(AppModel.self) private var app
    let digest: ScoutDigest
    var chosen: (CrewInfo) -> Void
    var stoodDown: () -> Void = {}
    @State private var naming = false
    @State private var confirmStandDown = false

    var body: some View {
        Group {
            if let scout = digest.scout { picks(scout) } else { choose }
        }
        .confirmationDialog("Choose someone else?", isPresented: $confirmStandDown, titleVisibility: .visible) {
            Button("Stand \(digest.scout.map { LookBook.shared.name(for: $0) } ?? "them") down", role: .destructive) {
                Task { await app.standDownScout() }
                stoodDown()
            }
        } message: {
            Text("They leave the Shuttle seat but stay on the ship, with their chats kept. Then you choose a new Opportunities Officer.")
        }
        .sheet(isPresented: $naming) {
            ScoutNameSheet { name in
                let crew = try await app.chooseScout(name)
                chosen(crew)
            }
        }
    }

    private var choose: some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            Label("Choose your Opportunities Officer", systemImage: "binoculars.fill")
                .font(Theme.Font.heading).foregroundStyle(Theme.Palette.accent)
            Text("Your Opportunities Officer runs the Shuttle: they rank the jobs, gigs and grants that are open, anchor income first, and bring you the best few each Sunday. Anything they want to shortlist or park waits for your OK.")
                .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                .fixedSize(horizontal: false, vertical: true)
            Button { naming = true } label: {
                Text("Choose a name").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.background)
                    .frame(maxWidth: .infinity).padding(.vertical, Theme.Space.xs)
            }
            .buttonStyle(.borderedProminent).buttonBorderShape(.capsule).tint(Theme.Palette.accent)
        }
    }

    private func picks(_ scout: CrewInfo) -> some View {
        let look = LookBook.shared.look(for: scout)
        return Card {
            HStack(spacing: Theme.Space.s) {
                NavigationLink(value: LookRoute.value(scout.id)) {
                    AvatarView(spec: look, backdrop: Theme.Avatar.backdrop(look, crew: scout)).frame(width: 44, height: 44)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Change \(scout.name)'s name or look")
                VStack(alignment: .leading, spacing: 1) {
                    Text(ScoutWords.title(LookBook.shared.name(for: scout))).font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
                    Text(ScoutWords.week(digest)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
                Spacer(minLength: 0)
                NavigationLink(value: ChatRoute.value(for: String(scout.id))) {
                    Image(systemName: "bubble.left.fill").foregroundStyle(Theme.Palette.accent).frame(width: 36, height: 36)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Chat with \(scout.name)")
                Menu {
                    NavigationLink(value: LookRoute.value(scout.id)) { Label("Name and look", systemImage: "paintbrush.pointed") }
                    Button("Choose someone else", systemImage: "person.2.badge.gearshape") { confirmStandDown = true }
                } label: {
                    Image(systemName: "ellipsis").foregroundStyle(Theme.Palette.textSecondary).frame(width: 30, height: 36)
                }
                .accessibilityLabel("More")
            }
            if digest.picks.isEmpty {
                Text("Nothing in Found or Shortlisted right now. New finds show here, best first.")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(Array(digest.picks.enumerated()), id: \.element.id) { index, pick in
                Divider().overlay(Theme.Palette.textFaint)
                row(pick, rank: index + 1)
            }
            Text("Fresh picks every Sunday for planning. Only a deadline before then comes sooner.")
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
        }
    }

    private func row(_ pick: ScoutPick, rank: Int) -> some View {
        NavigationLink(value: OpportunityRoute.value(pick.id)) {
            HStack(alignment: .top, spacing: Theme.Space.s) {
                Text("\(rank)").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textFaint).frame(width: 18)
                VStack(alignment: .leading, spacing: 3) {
                    Text(pick.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                        .multilineTextAlignment(.leading).fixedSize(horizontal: false, vertical: true)
                    Text(pick.reason).font(Theme.Font.caption)
                        .foregroundStyle(pick.anchor ? Theme.Palette.accent : Theme.Palette.textSecondary)
                    if ScoutWords.tagged(pick) {
                    HStack(spacing: Theme.Space.s) {
                        if pick.phoneStage == "found" { Label("Found", systemImage: "binoculars.fill").foregroundStyle(Theme.Palette.textSecondary) }
                        if pick.newThisWeek { Label("New", systemImage: "sparkles").foregroundStyle(Theme.Palette.success) }
                        if pick.closesThisWeek, let date = pick.dates?.first {
                            Label(Pipeline.when(date), systemImage: "calendar").foregroundStyle(Theme.Palette.warning)
                        }
                    }
                    .font(Theme.Font.caption)
                    }
                }
                Spacer(minLength: 0)
                Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                    .padding(.top, 4)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

/// Name the new Scout (renaming lives on the look screen, like the rest of the crew). Saving needs the ship, so a failure stays on screen to try again.
private struct ScoutNameSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State private var start = ""
    var save: (String) async throws -> Void
    @State private var saving = false
    @State private var problem: String?
    @FocusState private var focused: Bool

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("e.g. Juno", text: $start).focused($focused).submitLabel(.done).onSubmit { go() }
                } footer: {
                    Text("Tap their face in the Shuttle to choose their look, or to rename them later.")
                }
                if let problem {
                    Section { Text(problem).foregroundStyle(Theme.Palette.warning) }
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle("New officer")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    if saving { ProgressView() } else { Button("Bring aboard") { go() }.disabled(ScoutWords.name(start) == nil) }
                }
            }
            .onAppear { focused = true }
        }
        .presentationDetents([.medium])
    }

    private func go() {
        guard let name = ScoutWords.name(start), !saving else { return }
        saving = true
        problem = nil
        Task {
            do {
                try await save(name)
                dismiss()
            } catch {
                problem = "Couldn't reach the ship. Try again when you're connected."
            }
            saving = false
        }
    }
}
