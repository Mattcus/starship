import SwiftUI

/// The Opportunities Officer's extra in the Shuttle: this week's picks, anchor income first, then fit, then effort.
/// Plain rules, no AI. Chatting with them and changing their name or look work like the rest of the crew.
struct ScoutCard: View {
    let digest: ScoutDigest

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 1) {
                Label(digest.scout.map { ScoutWords.title(LookBook.shared.name(for: $0)) } ?? "This week's picks", systemImage: "binoculars.fill")
                    .font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
                Text(ScoutWords.week(digest)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            if digest.picks.isEmpty {
                Text("Nothing in Found or Shortlisted right now. New finds show here, best first.")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(Array(digest.picks.enumerated()), id: \.element.id) { index, pick in
                Divider().overlay(Theme.Palette.textFaint)
                row(pick, rank: index + 1)
            }
            Text("Fresh picks every Sunday for planning. Only a deadline before then comes sooner.")
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
        }
    }

    private func row(_ pick: ScoutPick, rank: Int) -> some View {
        NavigationLink(value: OpportunityRoute.value(pick.id)) {
            HStack(alignment: .top, spacing: Theme.Space.s) {
                Text("\(rank)").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textFaint).frame(width: 18)
                VStack(alignment: .leading, spacing: 3) {
                    Text(pick.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                        .multilineTextAlignment(.leading).fixedSize(horizontal: false, vertical: true)
                    Text(pick.reason).font(Theme.Font.caption)
                        .foregroundStyle(pick.anchor ? Theme.Palette.accent : Theme.Palette.textSecondary)
                    if ScoutWords.tagged(pick) {
                    HStack(spacing: Theme.Space.s) {
                        if pick.phoneStage == "found" { Label("Found", systemImage: "binoculars.fill").foregroundStyle(Theme.Palette.textSecondary) }
                        if pick.newThisWeek { Label("New", systemImage: "sparkles").foregroundStyle(Theme.Palette.success) }
                        if pick.closesThisWeek, let date = pick.dates?.first {
                            Label(Pipeline.when(date), systemImage: "calendar").foregroundStyle(Theme.Palette.warning)
                        }
                    }
                    .font(Theme.Font.caption)
                    }
                }
                Spacer(minLength: 0)
                Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                    .padding(.top, 4)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}
