import SwiftUI

/// Home: the rooms on a side-on rotating drum, the Bridge at home position.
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
            VStack(spacing: 0) {
                header
                if rooms.isEmpty {
                    emptyState
                } else {
                    drum.frame(maxHeight: .infinity)
                    caption(for: rooms[frontIndex])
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

    private var header: some View {
        VStack(spacing: Theme.Space.s) {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Starship").font(Theme.Font.title).foregroundStyle(Theme.Palette.textPrimary)
                    UpdatedStamp(date: loader.updatedAt)
                }
                Spacer()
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

    // MARK: The drum

    private var drum: some View {
        GeometryReader { proxy in
            let size = min(proxy.size.width * 0.66, proxy.size.height * 0.62)
            let radius = proxy.size.width * 0.52
            ZStack {
                ForEach(Array(rooms.enumerated()), id: \.element.key) { index, room in
                    let angle = angleFor(index)
                    let depth = cos(angle)               // 1 at the front, -1 at the back
                    let distance = clamped(offsetFromFront(index))
                    RoomStopView(room: room, parallax: CGFloat(distance), isFront: index == frontIndex)
                        .frame(width: size, height: size)
                        .scaleEffect(0.5 + 0.5 * (depth + 1) / 2 + (depth > 0.98 ? 0.06 : 0))
                        .rotation3DEffect(.radians(angle * 0.55), axis: (x: 0, y: 1, z: 0), perspective: 0.6)
                        .offset(x: sin(angle) * radius, y: -(1 - depth) * size * 0.22)
                        .opacity(depth < -0.3 ? 0 : depth < 0.3 ? 0.55 : 1)
                        .zIndex(depth)
                        .onTapGesture { tapped(index) }
                        .accessibilityAddTraits(index == frontIndex ? .isButton : [])
                }
            }
            .frame(width: proxy.size.width, height: proxy.size.height)
            .contentShape(Rectangle())
            .gesture(spin(stepWidth: size * 0.9))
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
        .padding(.bottom, Theme.Space.xl)
        .contentTransition(.opacity)
        .animation(.smooth, value: room.key)
        .onTapGesture { path.append(room.key) }
    }
}

/// One stop on the drum: the diorama with its badge, faded if the room is dimmed.
struct RoomStopView: View {
    let room: RoomSummary
    let parallax: CGFloat
    let isFront: Bool

    var body: some View {
        DioramaView(room: room, parallax: parallax)
            .saturation(room.state == .dimmed ? 0.15 : 1)
            .opacity(room.state == .dimmed ? 0.55 : 1)
            .overlay(alignment: .topTrailing) { Badge(count: room.glance?.badge ?? 0).padding(Theme.Space.m) }
            .shadow(color: .black.opacity(isFront ? 0.5 : 0.2), radius: isFront ? 24 : 8, y: 10)
            .accessibilityElement(children: .ignore)
            .accessibilityLabel("\(room.name). \(room.glance?.line ?? "")")
    }
}
