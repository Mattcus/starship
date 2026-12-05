import SwiftUI

/// Every room uses this template: a header with its name and crew bubble, then its modules as cards.
struct RoomView: View {
    @Environment(AppModel.self) private var app
    let key: String
    @State private var loader: ScreenLoader<RoomDetail>
    @State private var reordering = false
    @AppStorage private var savedOrder: String

    init(key: String) {
        self.key = key
        _loader = State(initialValue: ScreenLoader<RoomDetail>(key: "room.\(key)", path: "api/v2/rooms/\(key)"))
        _savedOrder = AppStorage(wrappedValue: "", "moduleOrder.\(key)")
    }

    private var modules: [RoomModule] {
        let all = loader.value?.modules ?? []
        let order = savedOrder.split(separator: ",").map(String.init)
        return all.sorted { (order.firstIndex(of: $0.id) ?? Int.max) < (order.firstIndex(of: $1.id) ?? Int.max) }
    }

    var body: some View {
        Group {
            if reordering {
                List {
                    ForEach(modules) { module in Text(ModuleTitle.of(module)) }
                        .onMove { source, destination in
                            var ids = modules.map(\.id)
                            ids.move(fromOffsets: source, toOffset: destination)
                            savedOrder = ids.joined(separator: ",")
                        }
                }
                .environment(\.editMode, .constant(.active))
                .scrollContentBackground(.hidden)
            } else {
                ScrollView {
                    VStack(alignment: .leading, spacing: Theme.Space.m) {
                        header
                        OfflineBanner()
                        if loader.value == nil {
                            if let message = loader.errorMessage {
                                Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                            } else {
                                ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                            }
                        }
                        if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                        if let nudge = loader.value?.nudge { NudgeCard(nudge: nudge, tint: colour) }
                        ForEach(modules) { module in
                            ModuleView(module: module, tint: colour) { missionId in
                                loader.update { detail in detail = detail.markingDone(missionId) }
                                Task { await app.tickMission(missionId) }
                            }
                        }
                        UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
                    }
                    .padding(Theme.Space.m)
                }
                .refreshable { await loader.refresh(using: app) }
            }
        }
        .navigationTitle(loader.value?.name ?? "")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if modules.count > 1 {
                Button(reordering ? "Done" : "Reorder") { withAnimation { reordering.toggle() } }
            }
        }
        .task { await loader.load(using: app) }
    }

    private var colour: Color { Color(hex: loader.value?.theme?.colour) }

    private var header: some View {
        HStack(spacing: Theme.Space.m) {
            Image(systemName: RoomArt.symbol(for: key)).font(.system(size: 34, weight: .bold)).foregroundStyle(colour)
            VStack(alignment: .leading, spacing: 2) {
                Text(loader.value?.name ?? " ").font(Theme.Font.title).foregroundStyle(Theme.Palette.textPrimary)
                Text(loader.value?.crew.map { "\($0.name) · \($0.role)" } ?? "Crew seat empty")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            Spacer()
            CrewChatLink(crew: loader.value?.crew) { CrewBubble(crew: loader.value?.crew, size: 52) }
        }
    }
}

extension RoomDetail {
    /// The same room with one mission shown as done (before the server confirms it).
    func markingDone(_ missionId: Int) -> RoomDetail {
        var copy = self
        copy.modules = modules.map { module in
            guard case .missions(let missions) = module else { return module }
            return .missions(missions.map { mission in
                var mission = mission
                if mission.id == missionId { mission.status = "done" }
                return mission
            })
        }
        return copy
    }
}

/// "Nothing scheduled today": on a creative day with no studio work booked, the next mission to pick up.
struct NudgeCard: View {
    let nudge: StudioNudge
    let tint: Color

    var body: some View {
        NavigationLink(value: ProjectRoute.value(for: nudge.projectId)) {
            Card(tint: Theme.Palette.surfaceRaised) {
                HStack(spacing: Theme.Space.s) {
                    Image(systemName: "sparkles").foregroundStyle(tint)
                    Text(nudge.title).font(Theme.Font.heading)
                    Spacer()
                    if let minutes = nudge.freeMinutes, minutes >= 30 {
                        Text(Self.free(minutes)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                }
                Text(nudge.message).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                    .multilineTextAlignment(.leading).fixedSize(horizontal: false, vertical: true)
                Label("Open \(nudge.quest)", systemImage: "arrow.right.circle.fill")
                    .font(Theme.Font.bodyStrong).foregroundStyle(tint)
            }
        }
        .buttonStyle(.plain)
    }

    static func free(_ minutes: Int) -> String {
        let hours = Double(minutes) / 60
        return hours >= 1 ? "\(hours.formatted(.number.precision(.fractionLength(0...1)))) h free" : "\(minutes) min free"
    }
}
