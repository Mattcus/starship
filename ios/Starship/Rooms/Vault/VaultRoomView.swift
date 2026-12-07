import SwiftUI

/// The Vault: where the money comes from, what's owed, and what to put aside for tax.
/// Opens from cache; every change works offline. Plain rules only, no AI.
struct VaultRoomView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<VaultScreen>(key: "vault", path: "api/v2/vault")
    @State private var logging: PaymentDraft?
    @State private var invoicing: InvoiceDraft?
    @State private var editingStream: StreamDraft?
    @State private var editingTax = false
    @State private var editingFreedom = false
    @State private var addingHours: PaidProject?
    @State private var addingMilestone: Int?
    @State private var celebrating: FreedomMilestone?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let screen = loader.value {
                    content(screen)
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .refreshable { await loader.refresh(using: app) }
        .navigationTitle("Vault")
        .toolbarTitleDisplayMode(.large)
        .toolbar {
            if let officer = loader.value?.officer {
                NavigationLink(value: ChatRoute.value(for: String(officer.id))) { Label("Chat with \(officer.name)", systemImage: "bubble.left.fill") }
            }
            NavigationLink(value: VaultRoute.streams) { Label("Income streams", systemImage: "chart.bar.doc.horizontal") }
            Menu {
                Button("Log a payment", systemImage: "arrow.down.circle") { startPayment() }
                Button("New invoice", systemImage: "doc.text") { startInvoice() }
            } label: { Label("Add", systemImage: "plus") }
            .disabled(loader.value?.payable.isEmpty ?? true)
        }
        .sheet(item: $logging) { draft in
            PaymentSheet(draft: draft, streams: payable(including: draft.streamId), projects: loader.value?.projects ?? [],
                         save: savePayment, remove: removePayment)
        }
        .sheet(item: $invoicing) { draft in
            InvoiceSheet(draft: draft, streams: payable(including: draft.streamId), projects: loader.value?.projects ?? [],
                         today: loader.value?.today ?? NavCalendar.key(.now), save: saveInvoice, act: invoiceAction)
        }
        .sheet(item: $editingStream) { draft in
            StreamSheet(draft: draft) { saved in saveStream(saved) } remove: { removeStream(draft) }
        }
        .sheet(isPresented: $editingTax) {
            TaxSheet(percent: loader.value?.tax.percent) { percent in
                loader.update { $0.tax.percent = percent }
                Task { await app.setTax(percent); await settle() }
            }
        }
        .sheet(isPresented: $editingFreedom) {
            if let freedom = loader.value?.freedom {
                FreedomSheet(freedom: freedom) { body in Task { await app.setFreedom(body); await settle() } }
            }
        }
        .sheet(item: $addingHours) { project in
            AddHoursSheet(title: project.title) { minutes, day in
                Task { await app.addHours(NewHours(projectId: project.id, minutes: minutes, workedOn: day)); await settle() }
            }
        }
        .sheet(isPresented: Binding(get: { addingMilestone != nil }, set: { if !$0 { addingMilestone = nil } })) {
            if let project = addingMilestone {
                MilestoneSheet { milestone in Task { await app.addMilestone(projectId: project, milestone); await settle() } }
            }
        }
        .overlay {
            if let celebrating {
                MilestoneCelebration(milestone: celebrating) {
                    Celebrated.mark(celebrating.percent)
                    withAnimation { self.celebrating = nil }
                }
            }
        }
        .task { await loader.load(using: app) }
        .onAppear { if loader.value != nil { Task { await loader.refresh(using: app) } } }  // back from the streams list
        .onChange(of: loader.value?.freedom) { _, freedom in
            if celebrating == nil, let next = freedom?.uncelebrated(Celebrated.seen) { celebrating = next }
        }
        .onChange(of: loader.value?.work?.running) { _, running in app.adoptTimer(running) }
    }

    private func settle() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    private func payable(including id: Int?) -> [IncomeStreamRow] {
        guard let screen = loader.value else { return [] }
        return screen.streams.filter { $0.logsPayments && ($0.status == "active" || $0.id == id) }
    }

    @ViewBuilder private func content(_ screen: VaultScreen) -> some View {
        TimerBar { Task { await settle() } }
        summary(screen)
        spendingLink
        if let freedom = screen.freedom { freedomCard(freedom) }
        if let work = screen.work { paidWork(work, screen: screen) }
        if !screen.invoices.isEmpty || !screen.paidInvoices.isEmpty { invoices(screen) }
        ForEach(screen.commissions ?? []) { commission in commissionCard(commission, screen: screen) }
        streams(screen)
        payments(screen)
        tax(screen)
    }

    // MARK: Sections

    /// Spending by category, from imported bank statements (catch-up slice D).
    private var spendingLink: some View {
        NavigationLink(value: VaultRoute.spending) {
            Card {
                HStack {
                    Label("Spending", systemImage: "chart.pie").font(Theme.Font.bodyStrong)
                    Spacer()
                    Text("By category, from bank statements").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    Image(systemName: "chevron.right").foregroundStyle(Theme.Palette.textFaint)
                }
            }
        }
        .buttonStyle(.plain)
    }

    private func summary(_ screen: VaultScreen) -> some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            SectionTitle(text: "This month")
            Text(Vault.money(screen.summary.thisMonthCents)).font(Theme.Font.hero).foregroundStyle(Theme.Palette.accent)
            Text("from outside the day job · 3-month average \(Vault.money(screen.summary.averageCents))")
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            if screen.summary.expectedMonthlyCents > 0 {
                Label("\(Vault.money(screen.summary.expectedMonthlyCents)) a month expected" + (screen.summary.notSet > 0 ? ", \(screen.summary.notSet) not set yet" : ""),
                      systemImage: "calendar")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            } else if screen.summary.notSet > 0 {
                Label("Expected amounts not set yet. Tap a stream to add yours.", systemImage: "pencil")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            if screen.summary.owedCents > 0 {
                Label("\(Vault.money(screen.summary.owedCents)) owed" + (screen.summary.overdueCents > 0 ? ", \(Vault.money(screen.summary.overdueCents)) overdue" : ""),
                      systemImage: screen.summary.overdueCents > 0 ? "exclamationmark.triangle.fill" : "doc.text")
                    .font(Theme.Font.caption)
                    .foregroundStyle(screen.summary.overdueCents > 0 ? Theme.Palette.warning : Theme.Palette.textSecondary)
            }
        }
    }

    private func invoices(_ screen: VaultScreen) -> some View {
        Card {
            HStack {
                SectionTitle(text: "Invoices")
                Spacer()
                Button { startInvoice() } label: { Label("New", systemImage: "plus") }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
                    .disabled(screen.payable.isEmpty)
            }
            ForEach(Array((screen.invoices + screen.paidInvoices).enumerated()), id: \.element.id) { index, invoice in
                if index > 0 { Divider().overlay(Theme.Palette.textFaint) }
                Button { invoicing = InvoiceDraft(invoice) } label: { InvoiceRow(invoice: invoice, today: screen.today) }
                    .buttonStyle(.plain)
                    .disabled(invoice.id < 0)
            }
        }
    }

    private func streams(_ screen: VaultScreen) -> some View {
        Card {
            HStack {
                SectionTitle(text: "Income streams")
                Spacer()
                NavigationLink(value: VaultRoute.streams) { Text("Change") }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
            }
            if screen.streams.isEmpty {
                Text("No streams yet. Add one from Change.").font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(screen.streams) { stream in
                Button { editingStream = StreamDraft(stream) } label: { StreamRow(stream: stream) }
                    .buttonStyle(.plain)
                    .disabled(stream.id < 0)
            }
        }
    }

    private func payments(_ screen: VaultScreen) -> some View {
        Card {
            HStack {
                SectionTitle(text: "Money in")
                Spacer()
                Button { startPayment() } label: { Label("Log a payment", systemImage: "plus") }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
                    .disabled(screen.payable.isEmpty)
            }
            if screen.payments.isEmpty {
                Text("Nothing logged yet. When money comes in, log it here, or mark an invoice paid.")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary).fixedSize(horizontal: false, vertical: true)
            }
            ForEach(Array(screen.payments.enumerated()), id: \.element.id) { index, payment in
                if index > 0 { Divider().overlay(Theme.Palette.textFaint) }
                Button { logging = PaymentDraft(payment) } label: { PaymentRow(payment: payment, today: screen.today) }
                    .buttonStyle(.plain)
                    .disabled(payment.id < 0)
            }
        }
    }

    private func tax(_ screen: VaultScreen) -> some View {
        Card {
            HStack {
                SectionTitle(text: "Tax set-aside")
                Spacer()
                Button(screen.tax.percent == nil ? "Set it" : "Change") { editingTax = true }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
            }
            if let percent = screen.tax.percent, let aside = screen.tax.setAsideCents {
                Text(Vault.money(aside)).font(Theme.Font.title)
                Text("\(percent.formatted(.number.precision(.fractionLength(0...1))))% of \(Vault.money(screen.tax.receivedCents)) since \(Vault.day(screen.tax.since, today: screen.today))")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                Text("Each payment shows how much of it to put aside.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            } else {
                Text("Choose a percentage and the Vault shows how much of each payment to put aside for tax, and the total for the year.")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary).fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    // MARK: Paid work, commissions and freedom (slice G)

    private func freedomCard(_ freedom: FreedomInfo) -> some View {
        Card {
            HStack {
                SectionTitle(text: "Freedom")
                Spacer()
                Button(freedom.targetCents == nil ? "Set it" : "Change") { editingFreedom = true }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
            }
            if let target = freedom.targetCents {
                HStack(alignment: .firstTextBaseline) {
                    Text("\(freedom.percent ?? 0)%").font(Theme.Font.title).foregroundStyle(Theme.Palette.accent)
                    Text("of the way to \(Vault.money(target)) a month").font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                }
                FreedomMeter(freedom: freedom)
                FreedomMarks(freedom: freedom)
                Text("Outside income: \(Vault.money(freedom.currentCents)) a month, averaged over the last 3 months"
                     + (freedom.next.map { ". \(Vault.money($0.toGoCents)) more to reach \($0.percent)%." } ?? "."))
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).fixedSize(horizontal: false, vertical: true)
            } else {
                Text("Set what you'd need each month to replace the day job, and the Vault tracks your outside income towards it at 25, 50, 75 and 100%.")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary).fixedSize(horizontal: false, vertical: true)
            }
            if let months = freedom.runwayMonths {
                Label("Runway: \(PaidWork.runway(months)) of savings", systemImage: "airplane.departure")
                    .font(Theme.Font.bodyStrong)
            } else if freedom.monthlyExpensesCents != nil {
                Label("Add your savings to see your runway.", systemImage: "airplane.departure")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
    }

    private func paidWork(_ work: WorkState, screen: VaultScreen) -> some View {
        Card {
            HStack {
                SectionTitle(text: "Paid work")
                Spacer()
                if !work.paidProjects.isEmpty {
                    Menu {
                        Section("Start a timer") {
                            ForEach(work.paidProjects) { project in
                                Button(project.title, systemImage: "play.fill") {
                                    Task { await app.startTimer(projectId: project.id, taskId: nil, title: project.title) }
                                }
                            }
                        }
                        Section("Add hours") {
                            ForEach(work.paidProjects) { project in
                                Button(project.title, systemImage: "plus") { addingHours = project }
                            }
                        }
                    } label: { Label("Log time", systemImage: "timer") }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
                }
            }
            if work.paidProjects.isEmpty && work.recent.isEmpty {
                Text("Mark a project as paid (open it, then How it's paid) to time it here and turn the hours into an invoice.")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary).fixedSize(horizontal: false, vertical: true)
            } else {
                Label("\(PaidWork.hours(work.weekMinutes)) this week", systemImage: "clock")
                    .font(Theme.Font.bodyStrong)
            }
            ForEach(work.unbilled) { row in
                Divider().overlay(Theme.Palette.textFaint)
                HStack(alignment: .top, spacing: Theme.Space.s) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(row.project).font(Theme.Font.bodyStrong)
                        Text("\(row.hours) unbilled since \(Vault.day(row.since, today: screen.today).lowercased())")
                            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                    Spacer()
                    VStack(alignment: .trailing, spacing: 4) {
                        Text(Vault.money(row.amountCents)).font(Theme.Font.bodyStrong)
                        Button("Make invoice draft") {
                            UIImpactFeedbackGenerator(style: .medium).impactOccurred()
                            loader.update { $0.work?.unbilled.removeAll { $0.projectId == row.projectId } }
                            Task { await app.billHours(projectId: row.projectId); await settle() }
                        }
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
                        .disabled(row.streamId == nil)
                    }
                }
                if row.streamId == nil {
                    Text("Choose which stream it pays into (open the project, How it's paid) to bill it.")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                }
            }
            if !work.recent.isEmpty {
                Divider().overlay(Theme.Palette.textFaint)
                ForEach(work.recent.prefix(5)) { log in
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(log.mission ?? log.project).font(Theme.Font.body).lineLimit(1)
                            Text([Vault.day(log.workedOn, today: screen.today), log.mission == nil ? "" : log.project, log.billed ? "invoiced" : ""]
                                .filter { !$0.isEmpty }.joined(separator: " · "))
                                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                        }
                        Spacer()
                        Text(PaidWork.hours(log.minutes)).font(Theme.Font.bodyStrong).monospacedDigit()
                    }
                    .contextMenu {
                        if !log.billed {
                            Button("Remove", systemImage: "trash", role: .destructive) {
                                loader.update { $0.work?.recent.removeAll { $0.id == log.id } }
                                Task { await app.removeHours(log.id); await settle() }
                            }
                        }
                    }
                }
            }
        }
    }

    private func commissionCard(_ commission: CommissionInfo, screen: VaultScreen) -> some View {
        Card {
            HStack {
                SectionTitle(text: commission.kind == "fixed" ? "Fixed fee" : "Commission")
                Spacer()
                Button { addingMilestone = commission.projectId } label: { Label("Milestone", systemImage: "plus") }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
                    .disabled(commission.streamId == nil)
            }
            NavigationLink(value: ProjectRoute.value(for: commission.projectId)) {
                HStack {
                    Text(commission.title).font(Theme.Font.heading)
                    Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                }
            }
            .buttonStyle(.plain)
            if let fee = commission.feeCents, fee > 0 {
                ProgressView(value: Double(min(commission.paidCents, fee)), total: Double(fee)).tint(Theme.Palette.success)
                Text("\(Vault.money(commission.paidCents)) of \(Vault.money(fee)) paid"
                     + ((commission.unplannedCents ?? 0) > 0 ? " · \(Vault.money(commission.unplannedCents ?? 0)) not in a milestone yet" : ""))
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            if commission.streamId == nil {
                Text("Choose which stream it pays into (open the project, How it's paid) to add milestones.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            } else if commission.milestones.isEmpty {
                Text("Add the deposit and each payment step, with when it's due.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
            ForEach(commission.milestones) { invoice in
                Button { invoicing = InvoiceDraft(invoice) } label: { InvoiceRow(invoice: invoice, today: screen.today) }
                    .buttonStyle(.plain)
            }
        }
    }

    // MARK: Changes

    private func startPayment() {
        guard let screen = loader.value, let first = screen.payable.first else { return }
        logging = PaymentDraft(streamId: first.id, receivedOn: screen.today)
    }

    private func startInvoice() {
        guard let screen = loader.value, let first = screen.payable.first else { return }
        invoicing = InvoiceDraft(streamId: first.id)
    }

    private func savePayment(_ draft: PaymentDraft) {
        guard let cents = Vault.cents(from: draft.amount), cents > 0 else { return }
        if let id = draft.id {
            Task {
                await app.editPayment(id, PaymentEdit(streamId: draft.streamId, amountCents: cents, receivedOn: draft.receivedOn,
                                                      kind: draft.kind, note: draft.note))
                await settle()
            }
        } else {
            let new = NewPayment(streamId: draft.streamId, amountCents: cents, receivedOn: draft.receivedOn, projectId: draft.projectId,
                                 kind: draft.kind, note: draft.note)
            withAnimation(.snappy) { loader.update { $0.adding(new, localId: AppModel.localId()) } }
            Task { await app.logPayment(new); await settle() }
        }
    }

    private func removePayment(_ draft: PaymentDraft) {
        guard let id = draft.id else { return }
        withAnimation(.snappy) { loader.update { $0.payments.removeAll { $0.id == id } } }
        Task { await app.removePayment(id); await settle() }
    }

    private func saveInvoice(_ draft: InvoiceDraft) {
        guard let cents = Vault.cents(from: draft.amount), cents > 0 else { return }
        let due = draft.hasDue ? NavCalendar.key(draft.due) : nil
        if let id = draft.id {
            Task {
                await app.editInvoice(id, InvoiceEdit(streamId: draft.streamId, title: draft.title, amountCents: cents, dueOn: due,
                                                      clearDue: !draft.hasDue, note: draft.note))
                await settle()
            }
        } else {
            let new = NewInvoice(streamId: draft.streamId, title: draft.title, amountCents: cents, dueOn: due, projectId: draft.projectId,
                                 status: draft.sent ? "sent" : "draft", note: draft.note)
            withAnimation(.snappy) { loader.update { $0.adding(new, localId: AppModel.localId()) } }
            Task { await app.addInvoice(new); await settle() }
        }
    }

    /// "sent", "paid", "unpaid", "chased" or "cancelled" on an invoice.
    private func invoiceAction(_ id: Int, _ action: String, _ day: String?) {
        withAnimation(.snappy) {
            loader.update { screen in
                guard let index = screen.invoices.firstIndex(where: { $0.id == id }) else { return }
                switch action {
                case "paid":
                    var invoice = screen.invoices.remove(at: index)
                    invoice.status = "paid"; invoice.state = "paid"; invoice.paidOn = day ?? screen.today
                    screen.paidInvoices.insert(invoice, at: 0)
                case "cancelled": screen.invoices.remove(at: index)
                case "sent": screen.invoices[index].status = "sent"; screen.invoices[index].state = "sent"
                case "chased": screen.invoices[index].chasedOn = screen.today
                default: break
                }
            }
        }
        Task {
            switch action {
            case "sent", "cancelled": await app.editInvoice(id, InvoiceEdit(status: action))
            case "paid": await app.markInvoice(id, "paid", on: day)
            default: await app.markInvoice(id, action)
            }
            await settle()
        }
    }

    private func saveStream(_ draft: StreamDraft) {
        guard let id = draft.id else { return }
        let edit = draft.edit
        loader.update { $0.apply(edit, to: id) }
        Task { await app.editStream(id, edit); await settle() }
    }

    private func removeStream(_ draft: StreamDraft) {
        guard let id = draft.id else { return }
        let edit = StreamEdit(status: "removed")
        loader.update { $0.apply(edit, to: id) }
        Task { await app.editStream(id, edit); await settle() }
    }
}

// MARK: Rows

struct StreamRow: View {
    let stream: IncomeStreamRow

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: Vault.kindSymbol(stream.kind))
                .foregroundStyle(stream.track == "day_job" ? Theme.Palette.trackDayJob : Theme.Palette.accent)
                .frame(width: 22).padding(.top, 2)
            VStack(alignment: .leading, spacing: 2) {
                Text(stream.name).font(Theme.Font.bodyStrong).multilineTextAlignment(.leading)
                Text([stream.kindLabel, stream.rateCents.map { "\(Vault.money($0)) an hour" }, stream.note.isEmpty ? nil : stream.note]
                        .compactMap { $0 }.joined(separator: " · "))
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint).lineLimit(1)
            }
            Spacer(minLength: 0)
            VStack(alignment: .trailing, spacing: 2) {
                Text(stream.status == "paused" ? "Paused" : Vault.expected(stream))
                    .font(Theme.Font.caption)
                    .foregroundStyle(stream.expectedMonthlyCents == nil ? Theme.Palette.textFaint : Theme.Palette.textSecondary)
                if stream.thisMonthCents > 0 {
                    Text("\(Vault.money(stream.thisMonthCents)) in this month").font(Theme.Font.caption).foregroundStyle(Theme.Palette.success)
                }
            }
        }
        .opacity(stream.status == "paused" ? 0.55 : 1)
        .padding(.vertical, 2)
        .contentShape(Rectangle())
    }
}

struct InvoiceRow: View {
    let invoice: VaultInvoice
    let today: String

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: Vault.stateSymbol(invoice.state)).foregroundStyle(colour).frame(width: 22).padding(.top, 2)
            VStack(alignment: .leading, spacing: 2) {
                Text(invoice.title).font(Theme.Font.bodyStrong).multilineTextAlignment(.leading)
                Text([invoice.project ?? invoice.stream, Vault.when(invoice, today: today)].compactMap { $0 }.joined(separator: " · "))
                    .font(Theme.Font.caption).foregroundStyle(invoice.state == "overdue" ? Theme.Palette.warning : Theme.Palette.textSecondary)
            }
            Spacer(minLength: 0)
            VStack(alignment: .trailing, spacing: 2) {
                Text(Vault.money(invoice.amountCents)).font(Theme.Font.bodyStrong)
                Text(Vault.state(invoice.state)).font(Theme.Font.caption).foregroundStyle(colour)
            }
        }
        .padding(.vertical, 2)
        .contentShape(Rectangle())
    }

    private var colour: Color {
        switch invoice.state {
        case "overdue": Theme.Palette.warning
        case "paid": Theme.Palette.success
        case "due_soon": Theme.Palette.accent
        default: Theme.Palette.textSecondary
        }
    }
}

struct PaymentRow: View {
    let payment: VaultPayment
    let today: String

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: "arrow.down.circle.fill").foregroundStyle(Theme.Palette.success).frame(width: 22).padding(.top, 2)
            VStack(alignment: .leading, spacing: 2) {
                Text(payment.project ?? payment.stream ?? payment.kindLabel).font(Theme.Font.bodyStrong).multilineTextAlignment(.leading)
                Text([Vault.day(payment.receivedOn, today: today), payment.project != nil ? payment.stream : nil, payment.note.isEmpty ? nil : payment.note]
                        .compactMap { $0 }.joined(separator: " · "))
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(2)
            }
            Spacer(minLength: 0)
            VStack(alignment: .trailing, spacing: 2) {
                Text(Vault.money(payment.amountCents)).font(Theme.Font.bodyStrong)
                if let aside = payment.setAsideCents, aside > 0 {
                    Text("\(Vault.money(aside)) for tax").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                }
            }
        }
        .padding(.vertical, 2)
        .contentShape(Rectangle())
    }
}

// MARK: Drafts

struct PaymentDraft: Identifiable {
    var id: Int?
    var streamId: Int
    var amount = ""
    var receivedOn: String
    var projectId: Int?
    var kind = "payment"
    var note = ""
    var fromInvoice = false
    var sheetId = UUID()

    init(streamId: Int, receivedOn: String) {
        self.streamId = streamId
        self.receivedOn = receivedOn
    }

    init(_ payment: VaultPayment) {
        id = payment.id
        streamId = payment.streamId ?? 0
        amount = Vault.text(payment.amountCents)
        receivedOn = payment.receivedOn
        projectId = payment.projectId
        kind = payment.kind
        note = payment.note
        fromInvoice = payment.fromInvoice
    }
}

struct InvoiceDraft: Identifiable {
    var id: Int?
    var streamId: Int
    var title = ""
    var amount = ""
    var hasDue = true
    var due = NavCalendar.calendar.date(byAdding: .day, value: 14, to: .now) ?? .now
    var projectId: Int?
    var sent = true
    var note = ""
    var invoice: VaultInvoice?
    var sheetId = UUID()

    init(streamId: Int) { self.streamId = streamId }

    init(_ invoice: VaultInvoice) {
        id = invoice.id
        streamId = invoice.streamId ?? 0
        title = invoice.title
        amount = Vault.text(invoice.amountCents)
        hasDue = invoice.dueOn != nil
        due = invoice.dueOn.flatMap { NavCalendar.date($0) } ?? due
        projectId = invoice.projectId
        sent = invoice.status != "draft"
        note = invoice.note
        self.invoice = invoice
    }
}

struct StreamDraft: Identifiable {
    var id: Int?
    var name = ""
    var kind = "other"
    var track = "creative"
    var expected = ""
    var rate = ""
    var note = ""
    var paused = false
    private var original: IncomeStreamRow?

    init() {}

    init(_ stream: IncomeStreamRow) {
        id = stream.id
        name = stream.name
        kind = stream.kind
        track = stream.track
        expected = Vault.text(stream.expectedMonthlyCents)
        rate = Vault.text(stream.rateCents)
        note = stream.note
        paused = stream.status == "paused"
        original = stream
    }

    /// An empty amount means "not set yet". A rate only matters for hourly streams.
    var expectedCents: Int? { Vault.cents(from: expected) }
    var rateCents: Int? { kind == "hourly" ? Vault.cents(from: rate) : nil }
    var valid: Bool {
        !name.trimmingCharacters(in: .whitespaces).isEmpty
            && (expected.trimmingCharacters(in: .whitespaces).isEmpty || expectedCents != nil)
            && (kind != "hourly" || rate.trimmingCharacters(in: .whitespaces).isEmpty || rateCents != nil)
    }

    var edit: StreamEdit {
        StreamEdit(name: name.trimmingCharacters(in: .whitespacesAndNewlines), kind: kind, track: track,
                   expectedMonthlyCents: expectedCents, clearExpected: expectedCents == nil,
                   rateCents: rateCents, clearRate: rateCents == nil && original?.rateCents != nil && kind == "hourly",
                   note: note.trimmingCharacters(in: .whitespacesAndNewlines), status: paused ? "paused" : "active")
    }

    var new: NewStream {
        NewStream(name: name.trimmingCharacters(in: .whitespacesAndNewlines), kind: kind, track: track, expectedMonthlyCents: expectedCents,
                  rateCents: rateCents, note: note.trimmingCharacters(in: .whitespacesAndNewlines))
    }
}

// MARK: Sheets

/// A small amount field: "$" then the number pad.
struct AmountField: View {
    let title: String
    @Binding var text: String
    var placeholder = "0"

    var body: some View {
        HStack {
            Text(title)
            Spacer()
            HStack(spacing: 2) {
                Text("$").foregroundStyle(Theme.Palette.textSecondary)
                TextField(text.isEmpty ? placeholder : "", text: $text)  // sized to what's typed, so "$" sits right by it
                    .keyboardType(.decimalPad).multilineTextAlignment(.trailing).fixedSize()
            }
        }
    }
}

struct PaymentSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var draft: PaymentDraft
    let streams: [IncomeStreamRow]
    let projects: [ProjectChoice]
    var save: (PaymentDraft) -> Void
    var remove: (PaymentDraft) -> Void
    @State private var confirmRemove = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    AmountField(title: "Amount", text: $draft.amount)
                    DatePicker("Received", selection: Binding(get: { NavCalendar.date(draft.receivedOn) ?? .now },
                                                             set: { draft.receivedOn = NavCalendar.key($0) }), displayedComponents: .date)
                    Picker("Stream", selection: $draft.streamId) { ForEach(streams) { Text($0.name).tag($0.id) } }
                    Picker("Kind", selection: $draft.kind) { ForEach(Vault.receiptKinds, id: \.key) { Text($0.label).tag($0.key) } }
                    if draft.id == nil {
                        Picker("Project", selection: $draft.projectId) {
                            Text("None").tag(Int?.none)
                            ForEach(projects) { Text($0.title).tag(Optional($0.id)) }
                        }
                    }
                    TextField("Note (optional)", text: $draft.note)
                }
                if draft.id != nil && !draft.fromInvoice {
                    Section {
                        Button("Remove this payment", role: .destructive) { confirmRemove = true }
                    } footer: {
                        Text("For a payment logged by mistake.")
                    }
                } else if draft.fromInvoice {
                    Section { } footer: { Text("This came from a paid invoice. To take it back, open the invoice and mark it unpaid.") }
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle(draft.id == nil ? "Log a payment" : "Payment")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button(draft.id == nil ? "Log" : "Save") {
                        draft.note = draft.note.trimmingCharacters(in: .whitespacesAndNewlines)
                        save(draft)
                        dismiss()
                    }
                    .disabled((Vault.cents(from: draft.amount) ?? 0) <= 0 || !streams.contains { $0.id == draft.streamId })
                }
            }
            .confirmationDialog("Remove this payment?", isPresented: $confirmRemove, titleVisibility: .visible) {
                Button("Remove", role: .destructive) { remove(draft); dismiss() }
            } message: {
                Text("It comes off your totals.")
            }
        }
    }
}

struct InvoiceSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var draft: InvoiceDraft
    let streams: [IncomeStreamRow]
    let projects: [ProjectChoice]
    let today: String
    var save: (InvoiceDraft) -> Void
    var act: (Int, String, String?) -> Void
    @State private var paidOn = Date.now
    @State private var confirm: String?

    private var invoice: VaultInvoice? { draft.invoice }
    private var locked: Bool { invoice?.status == "paid" }

    var body: some View {
        NavigationStack {
            Form {
                if let invoice { actions(invoice) }
                Section {
                    TextField("What it's for", text: $draft.title)
                    AmountField(title: "Amount", text: $draft.amount)
                    Picker("Stream", selection: $draft.streamId) { ForEach(streams) { Text($0.name).tag($0.id) } }
                    if draft.id == nil {
                        Picker("Project", selection: $draft.projectId) {
                            Text("None").tag(Int?.none)
                            ForEach(projects) { Text($0.title).tag(Optional($0.id)) }
                        }
                    }
                    Toggle("Due date", isOn: $draft.hasDue)
                    if draft.hasDue { DatePicker("Due", selection: $draft.due, displayedComponents: .date) }
                    TextField("Note (optional)", text: $draft.note, axis: .vertical)
                    if draft.id == nil {
                        Toggle("Already sent", isOn: $draft.sent)
                    }
                } footer: {
                    if draft.id == nil {
                        Text("You send the invoice yourself. When it's overdue, a chase can come up on the Bridge.")
                    }
                }
                .disabled(locked)
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle(draft.id == nil ? "New invoice" : "Invoice")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button(locked ? "Done" : "Cancel") { dismiss() } }
                if !locked {
                    ToolbarItem(placement: .confirmationAction) {
                        Button(draft.id == nil ? "Add" : "Save") {
                            draft.title = draft.title.trimmingCharacters(in: .whitespacesAndNewlines)
                            draft.note = draft.note.trimmingCharacters(in: .whitespacesAndNewlines)
                            save(draft)
                            dismiss()
                        }
                        .disabled(draft.title.trimmingCharacters(in: .whitespaces).isEmpty || (Vault.cents(from: draft.amount) ?? 0) <= 0
                                  || !streams.contains { $0.id == draft.streamId })
                    }
                }
            }
            .confirmationDialog(confirm == "unpaid" ? "Mark it unpaid?" : "Cancel this invoice?",
                                isPresented: Binding(get: { confirm != nil }, set: { if !$0 { confirm = nil } }), titleVisibility: .visible) {
                Button(confirm == "unpaid" ? "Mark unpaid" : "Cancel invoice", role: .destructive) {
                    if let id = draft.id, let action = confirm { act(id, action, nil) }
                    dismiss()
                }
            } message: {
                Text(confirm == "unpaid" ? "It goes back to sent, and its payment comes off your totals." : "It's kept, but no longer counted as owed.")
            }
            .onAppear { paidOn = NavCalendar.date(today) ?? .now }
        }
    }

    @ViewBuilder private func actions(_ invoice: VaultInvoice) -> some View {
        Section {
            HStack {
                Label(Vault.state(invoice.state), systemImage: Vault.stateSymbol(invoice.state))
                Spacer()
                Text(Vault.when(invoice, today: today)).foregroundStyle(Theme.Palette.textSecondary)
            }
            .font(Theme.Font.bodyStrong)
            if let aside = invoice.setAsideCents, invoice.status != "draft" {
                Text("Put \(Vault.money(aside)) aside for tax when it's paid.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            switch invoice.status {
            case "draft":
                Button("Mark as sent", systemImage: "paperplane") { act(invoice.id, "sent", nil); dismiss() }
            case "sent":
                DatePicker("Paid on", selection: $paidOn, displayedComponents: .date)
                Button("It's been paid", systemImage: "checkmark.seal") { act(invoice.id, "paid", NavCalendar.key(paidOn)); dismiss() }
                    .font(Theme.Font.bodyStrong)
                if invoice.state == "overdue" {
                    Button(invoice.chasedOn == nil ? "I've chased it" : "I've chased it again", systemImage: "envelope") {
                        act(invoice.id, "chased", nil); dismiss()
                    }
                    if let chased = invoice.chasedOn {
                        Text("Last chased \(Vault.day(chased, today: today).lowercased())").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                }
            case "paid":
                Button("Mark unpaid", systemImage: "arrow.uturn.backward") { confirm = "unpaid" }
            default:
                EmptyView()
            }
            if invoice.status == "draft" || invoice.status == "sent" {
                Button("Cancel invoice", systemImage: "xmark", role: .destructive) { confirm = "cancelled" }
            }
        }
    }
}

/// Fill in or change one income stream. Amounts left empty show as "not set yet".
struct StreamSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var draft: StreamDraft
    var save: (StreamDraft) -> Void
    var remove: () -> Void
    @State private var confirmRemove = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Name, e.g. Freelance", text: $draft.name)
                    Picker("Kind", selection: $draft.kind) { ForEach(Vault.kinds, id: \.key) { Text($0.label).tag($0.key) } }
                    Picker("Counts as", selection: $draft.track) { ForEach(Vault.tracks, id: \.key) { Text($0.label).tag($0.key) } }
                    TextField("Note (optional)", text: $draft.note)
                }
                Section {
                    AmountField(title: "Expected a month", text: $draft.expected, placeholder: "Not set")
                    if draft.kind == "hourly" { AmountField(title: "Hourly rate", text: $draft.rate, placeholder: "Not set") }
                } footer: {
                    Text(draft.track == "day_job"
                         ? "Your salary isn't logged payment by payment. The Vault uses this amount."
                         : "Leave it empty if you're not sure yet. It shows as \"not set yet\".")
                }
                if draft.id != nil {
                    Section {
                        Toggle("Paused", isOn: $draft.paused)
                    } footer: {
                        Text("A paused stream stays on the list but isn't counted in what you expect each month.")
                    }
                    Section {
                        Button("Remove stream", role: .destructive) { confirmRemove = true }
                    }
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle(draft.id == nil ? "New stream" : draft.name)
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button(draft.id == nil ? "Add" : "Save") { save(draft); dismiss() }.disabled(!draft.valid)
                }
            }
            .confirmationDialog("Remove \(draft.name)?", isPresented: $confirmRemove, titleVisibility: .visible) {
                Button("Remove", role: .destructive) { remove(); dismiss() }
            } message: {
                Text("It's hidden, not deleted. Its payments keep their history, and you can bring it back.")
            }
        }
    }
}

private struct TaxSheet: View {
    @Environment(\.dismiss) private var dismiss
    let percent: Double?
    var save: (Double?) -> Void
    @State private var text = ""

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    HStack {
                        Text("Put aside")
                        Spacer()
                        TextField("e.g. 30", text: $text).keyboardType(.decimalPad).multilineTextAlignment(.trailing).frame(maxWidth: 80)
                        Text("%").foregroundStyle(Theme.Palette.textSecondary)
                    }
                } footer: {
                    Text("Applied to money from outside the day job. Your accountant can tell you the right figure. Leave it empty to switch it off.")
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle("Tax set-aside")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { save(value); dismiss() }.disabled(!valid)
                }
            }
            .onAppear { text = percent.map { $0.formatted(.number.precision(.fractionLength(0...1)).grouping(.never)) } ?? "" }
        }
        .presentationDetents([.medium])
    }

    private var value: Double? { Double(text.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: ",", with: ".")) }
    private var valid: Bool { text.trimmingCharacters(in: .whitespaces).isEmpty || (value.map { (0...60).contains($0) } ?? false) }
}
