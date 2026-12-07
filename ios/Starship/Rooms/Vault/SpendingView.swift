import SwiftUI
import UniformTypeIdentifiers

/// Vault › Spending: where the money went this month, by category, from imported bank statements.
/// Opens from cache. Correcting a line's category works offline and teaches the rule. No bank logins, ever.
struct SpendingView: View {
    @Environment(AppModel.self) private var app
    @State private var month: String?
    @State private var loader = ScreenLoader<SpendingScreen>(key: "vault-spending", path: "api/v2/vault/spending")
    @State private var picking = false
    @State private var statement: PickedStatement?
    @State private var fileMessage: String?
    @State private var open: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let screen = loader.value {
                    content(screen)
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                if let fileMessage {
                    Card { Label(fileMessage, systemImage: "exclamationmark.triangle.fill").foregroundStyle(Theme.Palette.warning) }
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .background(Theme.Palette.background.ignoresSafeArea())
        .refreshable { await loader.refresh(using: app) }
        .navigationTitle("Spending")
        .toolbarTitleDisplayMode(.large)
        .toolbar {
            Button { picking = true } label: { Label("Import a statement", systemImage: "square.and.arrow.down") }
        }
        .task { await loader.load(using: app) }
        .fileImporter(isPresented: $picking, allowedContentTypes: [.commaSeparatedText, .plainText, .text]) { result in
            read(result)
        }
        .sheet(item: $statement) { picked in
            StatementImportSheet(statement: picked) { saved in
                show(saved.spending)
            }
        }
    }

    @ViewBuilder private func content(_ screen: SpendingScreen) -> some View {
        if screen.transactions.isEmpty && screen.months.isEmpty {
            Card(tint: Theme.Palette.surfaceRaised) {
                SectionTitle(text: "Spending")
                Text("Import a bank statement to see where the money goes.").font(Theme.Font.bodyStrong)
                Text("Download a CSV from your bank's website or app, save it to Files, then tap Import. Nothing is saved until you say so, and importing the same statement twice never doubles up.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                Button { picking = true } label: { Label("Import a statement", systemImage: "square.and.arrow.down") }
                    .buttonStyle(.borderedProminent).tint(Theme.Palette.accent).foregroundStyle(.black)
            }
        } else {
            header(screen)
            categories(screen)
            if let lastImport = screen.lastImport {
                Text("Last import: \(lastImport.fileName.isEmpty ? "a statement" : lastImport.fileName), \(lastImport.added) new · \(lastImport.at.formatted(.relative(presentation: .named)))")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
    }

    private func header(_ screen: SpendingScreen) -> some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            HStack {
                Button { go(screen.neighbour(-1)) } label: { Image(systemName: "chevron.left") }
                    .disabled(screen.neighbour(-1) == nil).accessibilityLabel("Earlier month")
                Spacer()
                SectionTitle(text: screen.label)
                Spacer()
                Button { go(screen.neighbour(1)) } label: { Image(systemName: "chevron.right") }
                    .disabled(screen.neighbour(1) == nil).accessibilityLabel("Later month")
            }
            .tint(Theme.Palette.accent)
            Text(Vault.money(screen.outCents)).font(Theme.Font.hero).foregroundStyle(Theme.Palette.accent)
            Text("spent · \(Vault.money(screen.inCents)) came in" + (screen.transfersCents != 0 ? " · transfers left out" : ""))
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
        }
    }

    private func categories(_ screen: SpendingScreen) -> some View {
        Card {
            SectionTitle(text: "By category")
            if screen.categories.isEmpty {
                Text("Nothing spent this month yet.").foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(screen.categories) { category in
                VStack(alignment: .leading, spacing: Theme.Space.xs) {
                    Button {
                        withAnimation { open = open == category.name ? nil : category.name }
                    } label: {
                        VStack(alignment: .leading, spacing: Theme.Space.xs) {
                            HStack {
                                Label(category.name, systemImage: Spending.symbol(category.name)).font(Theme.Font.bodyStrong)
                                Spacer()
                                Text(Vault.money(category.cents)).font(Theme.Font.bodyStrong).monospacedDigit()
                                Image(systemName: open == category.name ? "chevron.up" : "chevron.down")
                                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                            }
                            ProgressView(value: category.share).tint(Theme.Palette.accent)
                                .accessibilityHidden(true)
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityHint("\(category.count) lines, \(Int((category.share * 100).rounded())) percent of spending")
                    if open == category.name {
                        ForEach(screen.transactions.filter { $0.category == category.name && $0.amountCents < 0 }) { line in
                            row(line, names: screen.categoryNames)
                        }
                    }
                }
                .padding(.vertical, Theme.Space.xs)
            }
            let money = screen.transactions.filter { $0.amountCents > 0 || $0.category == "Transfers" }
            if !money.isEmpty {
                DisclosureGroup("Money in and transfers (\(money.count))") {
                    ForEach(money) { line in row(line, names: screen.categoryNames) }
                }
                .font(Theme.Font.caption).tint(Theme.Palette.textSecondary)
            }
        }
    }

    /// One line; tap to correct its category. Correcting teaches the rule for that merchant.
    private func row(_ line: BankLine, names: [String]) -> some View {
        Menu {
            Section("Always put \(line.merchant.isEmpty ? "this" : line.merchant) in…") {
                ForEach(names, id: \.self) { name in
                    Button(name, systemImage: Spending.symbol(name)) { recategorise(line, to: name, teach: true) }
                }
            }
            Menu("Just this once") {
                ForEach(names, id: \.self) { name in
                    Button(name) { recategorise(line, to: name, teach: false) }
                }
            }
        } label: {
            HStack(alignment: .firstTextBaseline) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(line.description).font(Theme.Font.body).lineLimit(2).multilineTextAlignment(.leading)
                    Text(Spending.day(line.postedOn) + (line.categoryBy == "you" ? " · set by you" : ""))
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                }
                Spacer()
                Text(Spending.signed(line.amountCents)).font(Theme.Font.body).monospacedDigit()
                    .foregroundStyle(line.amountCents > 0 ? Theme.Palette.success : Theme.Palette.textPrimary)
            }
            .padding(.leading, Theme.Space.m)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityHint("Change the category")
    }

    private func recategorise(_ line: BankLine, to category: String, teach: Bool) {
        loader.update { $0.recategorise(line.id, to: category, teach: teach) }
        Task {
            await app.recategorise(line, to: category, teach: teach)
            await loader.refresh(using: app)
        }
    }

    private func go(_ next: String?) {
        guard let next else { return }
        month = next
        loader = ScreenLoader(key: "vault-spending-\(next)", path: "api/v2/vault/spending?month=\(next)")
        open = nil
        Task { await loader.load(using: app) }
    }

    private func show(_ screen: SpendingScreen) {
        month = screen.month
        loader = ScreenLoader(key: "vault-spending-\(screen.month)", path: "api/v2/vault/spending?month=\(screen.month)")
        Task { await loader.load(using: app) }
    }

    private func read(_ result: Result<URL, Error>) {
        fileMessage = nil
        guard case .success(let url) = result else { return }
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        guard let data = try? Data(contentsOf: url) else {
            fileMessage = "Couldn't open that file."
            return
        }
        guard data.count <= 2_000_000 else {
            fileMessage = "That file is too big for one statement. Try a shorter date range."
            return
        }
        guard let text = String(data: data, encoding: .utf8) ?? String(data: data, encoding: .isoLatin1) else {
            fileMessage = "That doesn't look like a CSV file."
            return
        }
        statement = PickedStatement(name: url.lastPathComponent, text: text)
    }
}

struct PickedStatement: Identifiable {
    let id = UUID()
    let name: String
    let text: String
}

/// Check a statement before saving: what the ship recognised, what's new, what's already in, and the categories.
/// For a layout it doesn't know, pick which column is the date, the amount and the description.
struct StatementImportSheet: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    let statement: PickedStatement
    let saved: (StatementSaved) -> Void
    @State private var preview: StatementPreview?
    @State private var mapping: StatementMapping?
    @State private var message: String?
    @State private var working = false

    var body: some View {
        NavigationStack {
            List {
                if let preview {
                    if preview.needsMapping || mapping != nil && preview.layout == "Your columns" {
                        mappingSection(preview)
                    }
                    if !preview.needsMapping { summary(preview) }
                } else if message == nil {
                    HStack { ProgressView(); Text("Reading \(statement.name)…") }
                }
                if let message {
                    Text(message).foregroundStyle(Theme.Palette.warning)
                }
            }
            .navigationTitle("Import statement")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button(saveTitle) { Task { await save() } }
                        .disabled(working || preview == nil || preview?.needsMapping == true || (preview?.newCount ?? 0) == 0)
                }
            }
            .task { await check() }
        }
    }

    private var saveTitle: String {
        guard let count = preview?.newCount, preview?.needsMapping == false else { return "Save" }
        return count == 1 ? "Save 1 line" : "Save \(count) lines"
    }

    private func summary(_ preview: StatementPreview) -> some View {
        Group {
            Section {
                LabeledContent("Layout", value: preview.layout)
                if let first = preview.firstOn, let last = preview.lastOn {
                    LabeledContent("Dates", value: "\(Spending.day(first)) to \(Spending.day(last))")
                }
                LabeledContent("New", value: "\(preview.newCount)")
                if preview.alreadyIn > 0 { LabeledContent("Already in", value: "\(preview.alreadyIn) (skipped)") }
                if preview.unreadable > 0 { LabeledContent("Couldn't read", value: "\(preview.unreadable)") }
                LabeledContent("Out", value: Vault.money(-preview.outCents))
                LabeledContent("In", value: Vault.money(preview.inCents))
            } header: {
                Text(statement.name)
            } footer: {
                Text("Nothing is saved until you tap Save. Categories can be corrected afterwards, and correcting one teaches the rule.")
            }
            Section("Lines") {
                ForEach(Array(preview.lines.prefix(60).enumerated()), id: \.offset) { _, line in
                    HStack(alignment: .firstTextBaseline) {
                        Image(systemName: line.duplicate ? "checkmark.circle" : Spending.symbol(line.category))
                            .foregroundStyle(line.duplicate ? Theme.Palette.textFaint : Theme.Palette.accent)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(line.description).lineLimit(1)
                            Text(Spending.day(line.postedOn) + " · " + (line.duplicate ? "already in" : line.category))
                                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        }
                        Spacer()
                        Text(Spending.signed(line.amountCents)).monospacedDigit()
                    }
                    .opacity(line.duplicate ? 0.5 : 1)
                }
                if preview.lines.count > 60 {
                    Text("and \(preview.lines.count - 60) more").foregroundStyle(Theme.Palette.textSecondary)
                }
            }
        }
    }

    private func mappingSection(_ preview: StatementPreview) -> some View {
        Section {
            picker("Date", keyPath: \.date, preview: preview)
            picker("Description", keyPath: \.description, preview: preview)
            Picker("Amount", selection: Binding(get: { current(preview).amount ?? -1 }, set: { value in
                var next = current(preview)
                next.amount = value < 0 ? nil : value
                mapping = next
            })) {
                ForEach(preview.columns) { column in Text(label(column)).tag(column.index) }
            }
            Button("Check these columns") { Task { await check() } }
                .disabled(working)
        } header: {
            Text("Which column is which?")
        } footer: {
            Text("This bank's layout isn't one the ship knows yet. Money out should be negative in the amount column.")
        }
    }

    private func picker(_ title: String, keyPath: WritableKeyPath<StatementMapping, Int>, preview: StatementPreview) -> some View {
        Picker(title, selection: Binding(get: { current(preview)[keyPath: keyPath] }, set: { value in
            var next = current(preview)
            next[keyPath: keyPath] = value
            mapping = next
        })) {
            ForEach(preview.columns) { column in Text(label(column)).tag(column.index) }
        }
    }

    private func label(_ column: StatementColumn) -> String {
        column.sample.isEmpty ? column.name : "\(column.name) (\(column.sample.prefix(18)))"
    }

    /// The mapping being edited, starting from a sensible guess: first, second and third columns.
    private func current(_ preview: StatementPreview) -> StatementMapping {
        mapping ?? StatementMapping(date: 0, description: min(1, preview.columns.count - 1),
                                    amount: preview.columns.count > 2 ? 2 : nil, debit: nil, credit: nil,
                                    hasHeader: preview.columns.first?.hasHeader ?? false)
    }

    private var upload: StatementUpload {
        StatementUpload(csv: statement.text, mapping: mapping, fileName: statement.name)
    }

    private func check() async {
        working = true
        message = nil
        do {
            preview = try await app.previewStatement(upload)
        } catch {
            message = (error as? APIError)?.message ?? "Couldn't read that statement."
        }
        working = false
    }

    private func save() async {
        working = true
        do {
            saved(try await app.importStatement(upload))
            dismiss()
        } catch {
            message = (error as? APIError)?.message ?? "Couldn't save. Try again with the ship in reach."
        }
        working = false
    }
}
