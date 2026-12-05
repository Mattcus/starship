import SwiftUI

/// Long-press the carousel: drag rooms into a new order, switch them on, dimmed or off, rename them.
/// Changes show at once and are saved to the server (queued if the ship can't be reached).
struct EditRoomsView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State private var rooms: [RoomSummary]
    @State private var renaming: RoomSummary?
    @State private var newName = ""
    private let original: [RoomSummary]
    let onSave: ([RoomSummary]) -> Void

    init(rooms: [RoomSummary], onSave: @escaping ([RoomSummary]) -> Void) {
        let sorted = rooms.sorted { $0.position < $1.position }
        _rooms = State(initialValue: sorted)
        original = sorted
        self.onSave = onSave
    }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    ForEach($rooms) { $room in
                        row($room)
                            .moveDisabled(room.key == "bridge")
                    }
                    .onMove(perform: move)
                } footer: {
                    Text("Dimmed rooms show faded on the carousel. Rooms that are off are hidden. The Bridge always stays home.")
                }
            }
            .environment(\.editMode, .constant(.active))
            .navigationTitle("Arrange rooms")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) { Button("Done", action: save).bold() }
            }
            .alert("Rename room", isPresented: Binding(get: { renaming != nil }, set: { if !$0 { renaming = nil } })) {
                TextField("Name", text: $newName)
                Button("Save") {
                    if let key = renaming?.key, let index = rooms.firstIndex(where: { $0.key == key }), !newName.trimmingCharacters(in: .whitespaces).isEmpty {
                        rooms[index].name = newName.trimmingCharacters(in: .whitespaces)
                    }
                }
                Button("Cancel", role: .cancel) {}
            }
        }
    }

    private func row(_ room: Binding<RoomSummary>) -> some View {
        HStack(spacing: Theme.Space.m) {
            Image(systemName: RoomArt.symbol(for: room.wrappedValue.key))
                .foregroundStyle(Color(hex: room.wrappedValue.theme?.colour))
                .frame(width: 28)
            Button {
                newName = room.wrappedValue.name
                renaming = room.wrappedValue
            } label: {
                Text(room.wrappedValue.name)
                    .lineLimit(1)
                    .foregroundStyle(room.wrappedValue.state == .off ? Theme.Palette.textFaint : Theme.Palette.textPrimary)
            }
            .buttonStyle(.plain)
            Spacer()
            if room.wrappedValue.key == "bridge" {
                Text("Home").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            } else {
                Picker("State", selection: room.state) {
                    ForEach(RoomState.allCases, id: \.self) { Text($0.label).tag($0) }
                }
                .pickerStyle(.menu)
                .labelsHidden()
                .tint(room.wrappedValue.state == .on ? Theme.Palette.accent : Theme.Palette.textSecondary)
            }
        }
    }

    private func move(from source: IndexSet, to destination: Int) {
        rooms.move(fromOffsets: source, toOffset: max(destination, 1))  // nothing goes above the Bridge
        if let bridge = rooms.firstIndex(where: { $0.key == "bridge" }), bridge != 0 {
            rooms.insert(rooms.remove(at: bridge), at: 0)
        }
    }

    private func save() {
        for index in rooms.indices { rooms[index].position = index }
        let before = Dictionary(uniqueKeysWithValues: original.map { ($0.key, $0) })
        let reordered = rooms.map(\.key) != original.map(\.key)
        var changes: [(String, RoomChange)] = []
        for room in rooms {
            let old = before[room.key]
            var change = RoomChange()
            if old?.name != room.name { change.name = room.name }
            if old?.state != room.state { change.state = room.state }
            // Placing every room in order from the top leaves the server with exactly this order.
            if reordered && room.key != "bridge" { change.position = room.position }
            if change != RoomChange() { changes.append((room.key, change)) }
        }
        onSave(rooms)
        dismiss()
        Task {
            for (key, change) in changes { await app.updateRoom(key, change) }
        }
    }
}
