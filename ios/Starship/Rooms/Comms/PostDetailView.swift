import SwiftUI

/// One post: where it's going, when, how far along, and its caption. Marcus posts it himself, then ticks it as posted.
struct PostDetailView: View {
    @Environment(AppModel.self) private var app
    let id: Int
    @State private var loader = ScreenLoader<CommsScreen>(key: "comms", path: "api/v2/comms")
    @State private var editingCaption: String?
    @State private var editingText = false
    @State private var asking = false
    @State private var confirmRewrite = false
    @State private var note: String?
    @State private var link = ""

    private var post: ContentPost? { loader.value?.post(id) }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let post {
                    content(post)
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                } else if loader.value != nil {
                    Card { Text("This post isn't here any more.").foregroundStyle(Theme.Palette.textSecondary) }
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .background(Theme.Palette.background.ignoresSafeArea())
        .refreshable { await loader.refresh(using: app) }
        .navigationTitle(post?.channel ?? "Idea")
        .toolbarTitleDisplayMode(.inline)
        .toolbar {
            if post != nil {
                Menu {
                    Button("Edit title and notes", systemImage: "pencil") { editingText = true }
                    Button("Not worth it", systemImage: "xmark", role: .destructive) { change(PostEdit(status: "dismissed")) }
                } label: { Image(systemName: "ellipsis.circle") }
            }
        }
        .sheet(isPresented: Binding(get: { editingCaption != nil }, set: { if !$0 { editingCaption = nil } })) {
            CaptionEditor(start: editingCaption ?? "") { text in change(PostEdit(caption: text, status: post?.status == "idea" ? "drafting" : nil)) }
        }
        .sheet(isPresented: $editingText) {
            if let post {
                PostTextSheet(title: post.title, notes: post.notes) { title, notes in change(PostEdit(title: title, notes: notes)) }
            }
        }
        .confirmationDialog("Replace your caption?", isPresented: $confirmRewrite, titleVisibility: .visible) {
            Button("Ask \(loader.value?.officer?.name ?? "the crew") for a new one") { askForCaption() }
        } message: {
            Text("Your current caption and edits are replaced.")
        }
        .task {
            await loader.load(using: app)
            link = post?.postUrl ?? ""
        }
    }

    private func change(_ edit: PostEdit) {
        withAnimation(.snappy) { loader.update { $0.apply(edit, to: id) } }
        Task {
            await app.editPost(id, edit)
            if app.pendingWrites == 0 { await loader.refresh(using: app) }
        }
    }

    @ViewBuilder private func content(_ post: ContentPost) -> some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            Text(post.title).font(Theme.Font.title).fixedSize(horizontal: false, vertical: true)
            Label(([post.channel ?? "Not planned yet", Comms.side(post.side)] + (post.alsoOn.isEmpty ? [] : ["also on " + post.alsoOn.joined(separator: ", ")]))
                    .joined(separator: " · "), systemImage: Comms.kindSymbol(post.channelKind))
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            if !post.notes.isEmpty {
                Text(post.notes).font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary).fixedSize(horizontal: false, vertical: true)
            }
        }
        if post.channelId != nil {
            progress(post)
            date(post)
        } else {
            Card { Text("Plan this idea for a channel from Comms to put it on the calendar.").foregroundStyle(Theme.Palette.textSecondary) }
        }
        caption(post)
        if post.status == "posted" { posted(post) }
    }

    private func progress(_ post: ContentPost) -> some View {
        Card {
            SectionTitle(text: "Where it's up to")
            HStack(spacing: Theme.Space.xs) {
                ForEach(Comms.statuses, id: \.self) { status in
                    let reached = (Comms.statuses.firstIndex(of: post.status) ?? 0) >= (Comms.statuses.firstIndex(of: status) ?? 0)
                    Button { change(PostEdit(status: status)) } label: {
                        VStack(spacing: 4) {
                            Image(systemName: Comms.statusSymbol(status)).font(.system(size: 18, weight: .semibold))
                            Text(Comms.status(status)).font(Theme.Font.caption)
                        }
                        .frame(maxWidth: .infinity).padding(.vertical, Theme.Space.s)
                        .foregroundStyle(reached ? Theme.Palette.background : Theme.Palette.textSecondary)
                        .background(reached ? Theme.Palette.accent : Theme.Palette.surfaceRaised, in: RoundedRectangle(cornerRadius: 12))
                    }
                    .buttonStyle(.plain)
                    .accessibilityAddTraits(post.status == status ? .isSelected : [])
                }
            }
            if let next = Comms.next(post.status) {
                Button { change(PostEdit(status: next)) } label: {
                    Text(next == "posted" ? "I've posted it" : "Mark as \(Comms.status(next).lowercased())")
                        .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.background)
                        .frame(maxWidth: .infinity).padding(.vertical, Theme.Space.xs)
                }
                .buttonStyle(.borderedProminent).buttonBorderShape(.capsule).tint(Theme.Palette.accent)
            }
            Text("You post it yourself. Starship never posts for you.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
        }
    }

    private func date(_ post: ContentPost) -> some View {
        Card {
            SectionTitle(text: "When")
            if let planned = post.plannedOn, let day = NavCalendar.date(planned) {
                DatePicker("Planned for", selection: Binding(get: { day }, set: { change(PostEdit(plannedOn: NavCalendar.key($0))) }),
                           displayedComponents: .date)
                Button("Take the date off") { change(PostEdit(clearDate: true)) }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).buttonStyle(.plain)
            } else {
                Button { change(PostEdit(plannedOn: loader.value?.today ?? NavCalendar.key(.now))) } label: {
                    Label("Pick a date", systemImage: "calendar.badge.plus")
                }
                .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
            }
        }
    }

    private func caption(_ post: ContentPost) -> some View {
        Card {
            SectionTitle(text: "Caption")
            if !post.caption.isEmpty {
                Button { editingCaption = post.caption } label: {
                    Text(post.caption).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary).multilineTextAlignment(.leading)
                        .fixedSize(horizontal: false, vertical: true).frame(maxWidth: .infinity, alignment: .leading).contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
            if asking {
                HStack(spacing: Theme.Space.s) {
                    ProgressView().tint(Theme.Palette.accent)
                    Text("\(loader.value?.officer?.name ?? "The crew") is writing… this can take a minute")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
            } else if post.caption.isEmpty {
                HStack(spacing: Theme.Space.m) {
                    Button("Ask \(loader.value?.officer?.name ?? "the crew") for a caption", systemImage: "sparkles") { askForCaption() }
                        .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.accent)
                        .disabled(!canAsk).opacity(canAsk ? 1 : 0.4)
                    Spacer()
                    Button("Write it myself") { editingCaption = "" }
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
                .buttonStyle(.plain)
            } else {
                HStack(spacing: Theme.Space.m) {
                    Button("Edit", systemImage: "pencil") { editingCaption = post.caption }
                    Button("Copy", systemImage: "doc.on.doc") {
                        UIPasteboard.general.string = post.caption
                        UINotificationFeedbackGenerator().notificationOccurred(.success)
                    }
                    ShareLink(item: post.caption) { Label("Share", systemImage: "square.and.arrow.up") }
                    Spacer()
                    Button("Rewrite", systemImage: "sparkles") { confirmRewrite = true }
                        .disabled(!canAsk).opacity(canAsk ? 1 : 0.4)
                }
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain).labelStyle(.titleAndIcon)
            }
            if let note { Text(note).font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning) }
        }
    }

    private var canAsk: Bool { !asking && !app.isOffline && id > 0 }

    private func askForCaption() {
        asking = true
        note = nil
        Task {
            do {
                let fresh = try await app.writeCaption(id)
                withAnimation(.snappy) { loader.update { $0 = fresh } }
            } catch let error as APIError {
                note = error.message
            } catch {
                note = "Couldn't get a caption right now. Try again later, or write it yourself."
            }
            asking = false
        }
    }

    private func posted(_ post: ContentPost) -> some View {
        Card {
            SectionTitle(text: "Posted")
            if let day = post.postedOn { Text(Comms.day(day, today: loader.value?.today ?? "")).font(Theme.Font.bodyStrong) }
            TextField("Link to the post (optional)", text: $link)
                .textContentType(.URL).keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
                .submitLabel(.done)
                .onSubmit { if link != post.postUrl { change(PostEdit(postUrl: link)) } }
            if let url = URL(string: post.postUrl), !post.postUrl.isEmpty {
                Link(destination: url) { Label("Open the post", systemImage: "arrow.up.right.square") }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
            }
        }
    }
}

/// Write or edit a caption. Saved on the ship; never posted.
private struct CaptionEditor: View {
    @Environment(\.dismiss) private var dismiss
    let start: String
    var save: (String) -> Void
    @State private var text = ""
    @FocusState private var typing: Bool

    var body: some View {
        NavigationStack {
            TextEditor(text: $text)
                .font(Theme.Font.body).focused($typing).scrollContentBackground(.hidden)
                .padding(Theme.Space.m)
                .background(Theme.Palette.background)
                .navigationTitle("Caption")
                .toolbarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                    ToolbarItem(placement: .confirmationAction) { Button("Save") { save(text); dismiss() }.disabled(text == start) }
                }
                .onAppear { text = start; typing = true }
        }
    }
}

private struct PostTextSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var title: String
    @State var notes: String
    var save: (String, String) -> Void

    var body: some View {
        NavigationStack {
            Form {
                TextField("Title", text: $title, axis: .vertical)
                TextField("Notes", text: $notes, axis: .vertical).lineLimit(2...8)
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle("Edit")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { save(title.trimmingCharacters(in: .whitespacesAndNewlines), notes); dismiss() }
                        .disabled(title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
        }
        .presentationDetents([.medium])
    }
}
