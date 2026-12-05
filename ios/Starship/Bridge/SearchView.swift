import SwiftUI

/// Search across projects, missions, events, habits, contacts, opportunities and chat. Needs the ship.
struct SearchView: View {
    static let route = "search"

    @Environment(AppModel.self) private var app
    @State private var query = ""
    @State private var result: SearchResponse?
    @State private var message: String?
    @State private var searching = false
    @FocusState private var focused: Bool

    var body: some View {
        List {
            if let message {
                Text(message).foregroundStyle(Theme.Palette.textSecondary)
            } else if let result, result.groups.isEmpty, result.query.count >= 2 {
                Text("Nothing found for “\(result.query)”.").foregroundStyle(Theme.Palette.textSecondary)
            } else if result == nil, !searching {
                Text("Projects, missions, calendar, habits, contacts, opportunities and crew chats.")
                    .foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(result?.groups ?? []) { group in
                Section(group.title) {
                    ForEach(group.results, id: \.key) { hit in
                        if let route = hit.route {
                            NavigationLink(value: route) { row(hit) }
                        } else {
                            row(hit)
                        }
                    }
                }
            }
        }
        .scrollContentBackground(.hidden)
        .background(Theme.Palette.background.ignoresSafeArea())
        .overlay(alignment: .top) { if searching { ProgressView().tint(Theme.Palette.accent).padding() } }
        .navigationTitle("Search")
        .toolbarTitleDisplayMode(.inline)
        .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Search the ship")
        .searchFocused($focused)
        .onAppear { focused = true }
        .task(id: query) { await run() }
    }

    private func row(_ hit: SearchHit) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(hit.title).font(Theme.Font.body).lineLimit(2)
            if !hit.detail.isEmpty {
                Text(hit.detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint).lineLimit(1)
            }
        }
    }

    private func run() async {
        let term = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard term.count >= 2 else { result = nil; message = nil; return }
        try? await Task.sleep(for: .milliseconds(300))  // wait for typing to pause
        guard !Task.isCancelled else { return }
        searching = true
        defer { searching = false }
        do {
            let found = try await app.search(term)
            guard !Task.isCancelled else { return }
            result = found
            message = nil
        } catch let error as APIError {
            if !Task.isCancelled { message = error == .unreachable ? "Search needs the ship. Try again when you're connected." : error.message }
        } catch {
            if !Task.isCancelled { message = APIError.badResponse.message }
        }
    }
}
