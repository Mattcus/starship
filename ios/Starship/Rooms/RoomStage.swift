import SwiftUI

/// Inside a room: the room itself fills the screen behind, softly blurred and dimmed,
/// and the room's information sits over the top of it.
struct RoomStage<Content: View>: View {
    let room: RoomSummary?
    @ViewBuilder var content: Content

    var body: some View {
        content
            .background {
                ZStack {
                    Theme.Palette.background
                    if let room {
                        TimelineView(.everyMinute) { timeline in
                            RoomInteriorView(room: room, dayPart: DayPart(timeline.date), showsData: false)
                        }
                        .blur(radius: 3)
                        .scaleEffect(1.04)          // hide the blur's soft edge
                    }
                    LinearGradient(colors: [Theme.Palette.roomShadow.opacity(0.5), Theme.Palette.roomShadow.opacity(0.15),
                                            Theme.Palette.roomShadow.opacity(0.55)],
                                   startPoint: .top, endPoint: .bottom)
                }
                .ignoresSafeArea()
                .accessibilityHidden(true)
            }
            .toolbarBackground(.hidden, for: .navigationBar)
    }
}
