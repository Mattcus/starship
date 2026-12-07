import SwiftUI

/// Home: the rooms set round a turning fairground building, the Bridge at home position.
/// Swipe to turn it; each room is a window you look into.
struct CarouselView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<CarouselResponse>(key: "carousel", path: "api/v2/carousel")
    @State private var rotation: Double = 0          // index of the room at the front; fractional while spinning
    @State private var dragStart: Double?
    @State private var path: [String] = []
    @State private var editing = false
    @State private var showingSettings = false
    @Namespace private var zoom
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private var rooms: [RoomSummary] {
        (loader.value?.rooms ?? []).filter { $0.state != .off }.sorted { $0.position < $1.position }
    }

    private var frontIndex: Int {
        guard !rooms.isEmpty else { return 0 }
        let count = rooms.count
        return ((Int(rotation.rounded()) % count) + count) % count
    }

    var body: some View {
        NavigationStack(path: $path) {
            TimelineView(.everyMinute) { timeline in
                VStack(spacing: 0) {
                    header(at: timeline.date)
                    if rooms.isEmpty {
                        emptyState
                    } else {
                        drum(dayPart: DayPart(timeline.date)).frame(maxHeight: .infinity)
                        caption(for: rooms[frontIndex])
                    }
                }
                // The home scene is drawn to fit one screen: text grows, but only so far (D44).
                .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
            }
            .background(Theme.Palette.background.ignoresSafeArea())
            .navigationDestination(for: String.self) { key in
                if key == ChatRoute.list {
                    CrewListView()
                } else if let chat = ChatRoute.key(from: key) {
                    ChatView(key: chat)
                } else if let event = EventRoute.id(from: key) {
                    EventDetailView(id: event)
                } else if let project = ProjectRoute.id(from: key) {
                    ProjectDetailView(id: project)
                } else if let crewId = LookRoute.id(from: key) {
                    AvatarBuilderView(id: crewId)
                } else if key == HabitRoute.list {
                    HabitsView()
                } else if let routine = HabitRoute.routineId(from: key) {
                    RoutinePlayerView(id: routine)
                } else if key == SearchView.route {
                    SearchView()
                } else if key == TrophyRoute.value {
                    TrophyRoomView()
                } else if key == WeekPlanRoute.value {
                    WeekPlanView()
                } else if let opportunity = OpportunityRoute.id(from: key) {
                    OpportunityDetailView(id: opportunity)
                } else if key == ContactRoute.list {
                    ContactsView()
                } else if let contact = ContactRoute.id(from: key) {
                    ContactDetailView(id: contact)
                } else if key == BioRoute.value {
                    BioView()
                } else if let post = CommsRoute.postId(from: key) {
                    PostDetailView(id: post)
                } else if key == CommsRoute.channels {
                    ChannelsView()
                } else if key == VaultRoute.streams {
                    StreamsView()
                } else if key == VaultRoute.spending {
                    SpendingView()
                } else {
                    RoomStage(room: rooms.first { $0.key == key }) {
                        if key == "bridge" {
                            BridgeView()
                        } else if key == "navigation" {
                            NavigationRoomView()
                        } else if key == "shuttle" {
                            ShuttleRoomView()
                        } else if key == "comms" {
                            CommsRoomView()
                        } else if key == "vault" {
                            VaultRoomView()
                        } else if key == "wardrobe" {
                            WardrobeRoomView()
                        } else if key == "observatory" {
                            ObservatoryRoomView()
                        } else if key == "kitchen" {
                            KitchenRoomView()
                        } else if key == "gym" {
                            GymRoomView()
                        } else if key == "quarters" {
                            QuartersRoomView()
                        } else if key == "rec" {
                            RecRoomView()
                        } else if key == "library" {
                            LibraryRoomView()
                        } else {
                            RoomView(key: key)
                        }
                    }
                    .navigationTransition(.zoom(sourceID: key, in: zoom))
                }
            }
            .sheet(isPresented: $showingSettings) { SettingsView() }
            .sheet(isPresented: $editing) {
                EditRoomsView(rooms: loader.value?.rooms ?? []) { updated in
                    loader.update { $0.rooms = updated }
                    rotation = 0
                }
            }
        }
        .task { await loader.load(using: app) }
        .refreshable { await loader.refresh(using: app) }
        // Back from a room: show what changed in there (calm, a check-in, a new outfit) without a manual refresh.
        .onChange(of: path.isEmpty) { _, home in
            if home { Task { await loader.refresh(using: app) } }
        }
    }

    /// The day, the time of day and what's on now, with the refresh, arrange and settings buttons.
    private func header(at date: Date) -> some View {
        let part = DayPart(date)
        let now = loader.value?.now.flatMap { $0.isCurrent(at: date) ? $0 : nil }
        return VStack(alignment: .leading, spacing: Theme.Space.s) {
            VStack(alignment: .leading, spacing: 0) {
                HStack(alignment: .top) {
                    Text(date.formatted(.dateTime.weekday(.wide))).font(Theme.Font.date).foregroundStyle(Theme.Palette.textPrimary)
                    Spacer()
                    HStack(spacing: Theme.Space.m) {
                        Button { Task { await loader.refresh(using: app) } } label: {
                            Image(systemName: loader.isRefreshing ? "arrow.triangle.2.circlepath" : "arrow.clockwise")
                        }
                        .accessibilityLabel("Refresh")
                        Button { path.append(ChatRoute.list) } label: { Image(systemName: "person.3") }
                            .accessibilityLabel("Crew")
                        Button { editing = true } label: { Image(systemName: "slider.horizontal.3") }
                            .accessibilityLabel("Arrange rooms")
                        Button { showingSettings = true } label: { Image(systemName: "gearshape") }
                            .accessibilityLabel("Settings")
                    }
                    .font(.system(size: 20, weight: .semibold))
                    .foregroundStyle(Theme.Palette.textSecondary)
                    .padding(.top, Theme.Space.s)
                }
                HStack(spacing: Theme.Space.s) {
                    Text(date.formatted(.dateTime.day().month(.wide))).lineLimit(1).fixedSize()
                    if let day = loader.value?.context, day.isToday(at: date) {
                        Label(day.dayType.label, systemImage: DayCard.symbol(for: day.dayType.key))
                            .foregroundStyle(Theme.Palette.accent)
                            .lineLimit(1)
                    } else {
                        Label(part.label, systemImage: part.symbol).foregroundStyle(Theme.Palette.accent)
                            .lineLimit(1)
                    }
                }
                .font(Theme.Font.bodyStrong)
                .foregroundStyle(Theme.Palette.textSecondary)
            }
            HStack(spacing: Theme.Space.s) {
                if let now, !now.headline.isEmpty {
                    Label(now.headline, systemImage: now.symbol)
                        .font(Theme.Font.caption)
                        .foregroundStyle(Theme.Palette.textPrimary)
                        .lineLimit(1)
                        .padding(.horizontal, Theme.Space.m - 4).padding(.vertical, Theme.Space.xs + 2)
                        .background(Theme.Palette.surfaceRaised, in: Capsule())
                }
                if let calm = loader.value?.calm {
                    Image(systemName: "moon.fill")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.calmGlow)
                        .padding(Theme.Space.xs + 2)
                        .background(Theme.Palette.calm.opacity(0.3), in: Circle())
                        .accessibilityLabel(calm.label)
                }
                Spacer(minLength: 0)
                UpdatedStamp(date: loader.updatedAt)
            }
            OfflineBanner()
        }
        .padding(.horizontal, Theme.Space.l)
        .padding(.top, Theme.Space.s)
        .animation(.smooth, value: app.isOffline)
    }

    private var emptyState: some View {
        VStack(spacing: Theme.Space.m) {
            Spacer()
            if let message = loader.errorMessage {
                Text(message).font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary).multilineTextAlignment(.center)
                Button("Try again") { Task { await loader.refresh(using: app) } }.tint(Theme.Palette.accent)
            } else {
                ProgressView().tint(Theme.Palette.accent)
            }
            Spacer()
        }
        .padding(Theme.Space.l)
    }

    // MARK: The building

    private func drum(dayPart: DayPart) -> some View {
        GeometryReader { proxy in
            let width = proxy.size.width, height = proxy.size.height
            let roof = height * 0.08
            let face = CGSize(width: width * 0.8, height: min((height - roof) * 0.97, width * 0.8 * 1.62))
            // Rooms sit round a circle just big enough for them to touch, like the sides of a polygon.
            let sides = Double(max(rooms.count, 6))
            let radius = face.width / 2 / tan(.pi / sides)
            let camera = face.width * 2.4
            ZStack(alignment: .top) {
                Roof(turn: rotation, sides: max(rooms.count, 1))
                    .frame(width: width * 1.1, height: roof + 6)
                    .zIndex(-2)
                ForEach(Array(rooms.enumerated()), id: \.element.key) { index, room in
                    let angle = angleFor(index)
                    let facing = cos(angle)               // 1 at the front, 0 side-on
                    if facing > 0.12 {
                        let scale = camera / (camera + radius * (1 - facing))
                        BuildingSection(room: room, dayPart: dayPart, parallax: CGFloat(clamped(offsetFromFront(index))),
                                        isFront: index == frontIndex, zoom: zoom)
                            .frame(width: face.width, height: face.height)
                            .rotation3DEffect(.radians(-angle), axis: (x: 0, y: 1, z: 0), perspective: 0.35)
                            .scaleEffect(scale)
                            .offset(x: sin(angle) * radius * scale, y: roof)
                            .brightness(-(1 - facing) * 0.35)
                            .zIndex(facing)
                            .onTapGesture { tapped(index) }
                            .accessibilityAddTraits(index == frontIndex ? .isButton : [])
                    }
                }
            }
            .frame(width: width, height: height, alignment: .top)
            .clipped()
            .contentShape(Rectangle())
            .gesture(spin(stepWidth: face.width * 0.9))
            .onLongPressGesture(minimumDuration: 0.6) { editing = true }
        }
    }

    private func angleFor(_ index: Int) -> Double {
        offsetFromFront(index) * 2 * .pi / Double(max(rooms.count, 1))
    }

    /// How many steps a room is from the front, wrapped to the shorter way round.
    private func offsetFromFront(_ index: Int) -> Double {
        let count = Double(rooms.count)
        var offset = Double(index) - rotation
        offset = offset.truncatingRemainder(dividingBy: count)
        if offset > count / 2 { offset -= count }
        if offset < -count / 2 { offset += count }
        return offset
    }

    private func clamped(_ value: Double) -> Double { max(-1, min(1, value)) }

    private func spin(stepWidth: CGFloat) -> some Gesture {
        DragGesture(minimumDistance: 8)
            .onChanged { value in
                if dragStart == nil { dragStart = rotation }
                // With Reduce Motion the drum stays still under the finger and snaps when you let go.
                if !reduceMotion { rotation = (dragStart ?? 0) - Double(value.translation.width / stepWidth) }
            }
            .onEnded { value in
                // Momentum: aim for where the flick would have carried it, then snap to a room.
                let target = Theme.Motion.landing(from: dragStart ?? rotation, translation: value.translation.width,
                                                  predicted: value.predictedEndTranslation.width, step: stepWidth, reduced: reduceMotion)
                dragStart = nil
                withAnimation(Theme.Motion.turn(reduced: reduceMotion)) { rotation = target }
                UIImpactFeedbackGenerator(style: .soft).impactOccurred()
            }
    }

    private func tapped(_ index: Int) {
        if index == frontIndex {
            path.append(rooms[index].key)
        } else {
            withAnimation(Theme.Motion.turn(reduced: reduceMotion)) { rotation += offsetFromFront(index) }
        }
    }

    private func caption(for room: RoomSummary) -> some View {
        VStack(spacing: Theme.Space.xs) {
            HStack(spacing: Theme.Space.s) {
                Text(room.name).font(Theme.Font.hero).foregroundStyle(Theme.Palette.textPrimary)
                Badge(count: room.glance?.badge ?? 0)
            }
            Text(room.glance?.line ?? " ").font(Theme.Font.bodyStrong).foregroundStyle(Color(hex: room.theme?.colour))
            Text(room.glance?.detail ?? " ").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(1)
        }
        .multilineTextAlignment(.center)
        .padding(.horizontal, Theme.Space.l)
        .padding(.top, Theme.Space.s)
        .padding(.bottom, Theme.Space.m)
        .contentTransition(.opacity)
        .animation(.smooth, value: room.key)
        .onTapGesture { path.append(room.key) }
    }
}

/// The top rim of the ship's hull: smooth dark metal curving round the drum, a fine line of light along
/// its lower edge, and small vents that slide past as the building turns.
private struct Roof: View {
    let turn: Double
    let sides: Int

    var body: some View {
        Canvas { context, size in
            let w = size.width, h = size.height
            var outline = Path()
            outline.move(to: CGPoint(x: 0, y: 0))
            outline.addLine(to: CGPoint(x: w, y: 0))
            outline.addLine(to: CGPoint(x: w, y: h * 0.7))
            outline.addQuadCurve(to: CGPoint(x: 0, y: h * 0.7), control: CGPoint(x: w / 2, y: h * 1.25))
            outline.closeSubpath()
            context.fill(outline, with: .linearGradient(Gradient(colors: [Theme.Palette.hullShade, Theme.Palette.hull]),
                                                        startPoint: .zero, endPoint: CGPoint(x: 0, y: h)))

            // Vents round the rim, one per room, keeping pace with the rooms below. Only the front half faces us.
            var vents = context
            vents.clip(to: outline)
            let shift = turn.truncatingRemainder(dividingBy: 1)
            for index in -1...(sides + 1) {
                let t = (Double(index) + 0.5 - shift) / Double(sides)
                guard t > 0, t < 1 else { continue }
                let x = w / 2 - cos(t * .pi) * w * 0.5
                let depth = sin(t * .pi)                       // 1 at the front, 0 at the edges
                let y = h * (0.4 + 0.18 * depth)
                let vent = CGRect(x: x - 9 * depth, y: y, width: 18 * depth, height: 3)
                vents.fill(Path(roundedRect: vent, cornerRadius: 1.5), with: .color(Theme.Palette.seam))
                vents.fill(Path(roundedRect: vent.offsetBy(dx: 0, dy: 1), cornerRadius: 1.5), with: .color(Theme.Palette.seamLight))
            }
            var edge = Path()
            edge.move(to: CGPoint(x: w, y: h * 0.7))
            edge.addQuadCurve(to: CGPoint(x: 0, y: h * 0.7), control: CGPoint(x: w / 2, y: h * 1.25))
            context.stroke(edge, with: .color(Theme.Palette.hullEdge), lineWidth: 1)
        }
        .accessibilityHidden(true)
    }
}
