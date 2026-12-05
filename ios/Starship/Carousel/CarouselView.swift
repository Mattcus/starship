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
            }
            .background(Theme.Palette.background.ignoresSafeArea())
            .navigationDestination(for: String.self) { key in
                if key == "bridge" { BridgeView() } else { RoomView(key: key) }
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
    }

    /// The day, the time of day and what's on now, with the refresh, arrange and settings buttons.
    private func header(at date: Date) -> some View {
        let part = DayPart(date)
        let now = loader.value?.now.flatMap { $0.isCurrent(at: date) ? $0 : nil }
        return VStack(alignment: .leading, spacing: Theme.Space.s) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 0) {
                    Text(date.formatted(.dateTime.weekday(.wide))).font(Theme.Font.date).foregroundStyle(Theme.Palette.textPrimary)
                    HStack(spacing: Theme.Space.s) {
                        Text(date.formatted(.dateTime.day().month(.wide)))
                        Label(part.label, systemImage: part.symbol).foregroundStyle(Theme.Palette.accent)
                    }
                    .font(Theme.Font.bodyStrong)
                    .foregroundStyle(Theme.Palette.textSecondary)
                }
                Spacer()
                HStack(spacing: Theme.Space.m) {
                    Button { Task { await loader.refresh(using: app) } } label: {
                        Image(systemName: loader.isRefreshing ? "arrow.triangle.2.circlepath" : "arrow.clockwise")
                    }
                    .accessibilityLabel("Refresh")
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
                if let now, !now.headline.isEmpty {
                    Label(now.headline, systemImage: now.symbol)
                        .font(Theme.Font.caption)
                        .foregroundStyle(Theme.Palette.textPrimary)
                        .lineLimit(1)
                        .padding(.horizontal, Theme.Space.m - 4).padding(.vertical, Theme.Space.xs + 2)
                        .background(Theme.Palette.surfaceRaised, in: Capsule())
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
                                        isFront: index == frontIndex)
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
                rotation = (dragStart ?? 0) - Double(value.translation.width / stepWidth)
            }
            .onEnded { value in
                // Momentum: aim for where the flick would have carried it, then snap to a room.
                let target = (dragStart ?? 0) - Double(value.predictedEndTranslation.width / stepWidth)
                dragStart = nil
                withAnimation(.spring(response: 0.55, dampingFraction: 0.78)) { rotation = target.rounded() }
                UIImpactFeedbackGenerator(style: .soft).impactOccurred()
            }
    }

    private func tapped(_ index: Int) {
        if index == frontIndex {
            path.append(rooms[index].key)
        } else {
            withAnimation(.spring(response: 0.55, dampingFraction: 0.8)) { rotation += offsetFromFront(index) }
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

/// The striped tent roof over the building. Its stripes slide as the building turns.
private struct Roof: View {
    let turn: Double
    let sides: Int

    var body: some View {
        Canvas { context, size in
            let w = size.width, h = size.height
            let peak = CGPoint(x: w / 2, y: -h * 1.6)
            var outline = Path()
            outline.move(to: CGPoint(x: w * 0.04, y: h))
            outline.addQuadCurve(to: CGPoint(x: w * 0.96, y: h), control: CGPoint(x: w / 2, y: h * 1.12))
            outline.addLine(to: CGPoint(x: w * 0.62, y: 0))
            outline.addLine(to: CGPoint(x: w * 0.38, y: 0))
            outline.closeSubpath()
            context.fill(outline, with: .color(Theme.Palette.hull))

            // Stripes fan out from the peak; one stripe pair per room so they keep pace with the windows.
            var stripes = context
            stripes.clip(to: outline)
            let count = sides * 2
            let shift = (turn.truncatingRemainder(dividingBy: 1)) * 2
            for index in -2..<(count + 2) {
                guard index.isMultiple(of: 2) else { continue }
                let t0 = (Double(index) - shift) / Double(count), t1 = (Double(index + 1) - shift) / Double(count)
                // Only the front half of the roof faces us: map 0…1 across a half-turn with a cosine for curvature.
                let x0 = w / 2 - cos(t0 * .pi) * w * 0.5, x1 = w / 2 - cos(t1 * .pi) * w * 0.5
                var stripe = Path()
                stripe.move(to: peak)
                stripe.addLine(to: CGPoint(x: x0, y: h * 1.2))
                stripe.addLine(to: CGPoint(x: x1, y: h * 1.2))
                stripe.closeSubpath()
                stripes.fill(stripe, with: .color(Theme.Palette.trim.opacity(0.85)))
            }
            var edge = Path()
            edge.move(to: CGPoint(x: w * 0.04, y: h))
            edge.addQuadCurve(to: CGPoint(x: w * 0.96, y: h), control: CGPoint(x: w / 2, y: h * 1.12))
            context.stroke(edge, with: .color(Theme.Palette.hullShade), lineWidth: 3)
        }
        .accessibilityHidden(true)
    }
}
