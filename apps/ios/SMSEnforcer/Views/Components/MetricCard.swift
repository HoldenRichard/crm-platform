import SwiftUI

struct MetricCard: View {
    let title: String
    let value: String
    let icon: String
    var color: Color = .textSecondary
    var isHighlighted: Bool = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Image(systemName: icon)
                    .font(.system(size: 13))
                    .foregroundStyle(color)
                Spacer()
            }
            Text(value)
                .font(.system(size: 22, weight: .semibold, design: .rounded))
                .foregroundStyle(isHighlighted ? color : .textPrimary)
                .minimumScaleFactor(0.7)
                .lineLimit(1)
            Text(title)
                .font(.caption1)
                .foregroundStyle(.textSecondary)
                .lineLimit(1)
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(
            isHighlighted
                ? color.opacity(0.08)
                : Color.surface
        )
        .clipShape(RoundedRectangle(cornerRadius: 10))
        .overlay(
            RoundedRectangle(cornerRadius: 10)
                .stroke(
                    isHighlighted ? color.opacity(0.2) : Color.border,
                    lineWidth: 0.5
                )
        )
    }
}

// MARK: - Metrics Row
struct MetricsRow: View {
    let metrics: Metrics

    var body: some View {
        LazyVGrid(columns: [
            GridItem(.flexible(), spacing: 8),
            GridItem(.flexible(), spacing: 8),
            GridItem(.flexible(), spacing: 8),
            GridItem(.flexible(), spacing: 8)
        ], spacing: 8) {
            MetricCard(
                title: "Total Leads",
                value: "\(metrics.totalLeads)",
                icon: "person.2",
                color: .brand
            )
            MetricCard(
                title: "Active",
                value: "\(metrics.activeLeads)",
                icon: "bolt.circle",
                color: .brand
            )
            MetricCard(
                title: "Overdue",
                value: "\(metrics.overdueTask)",
                icon: "exclamationmark.circle",
                color: metrics.overdueTask > 0 ? .destructive : .textSecondary,
                isHighlighted: metrics.overdueTask > 0
            )
            MetricCard(
                title: "SMS Today",
                value: "\(metrics.smsSentToday)",
                icon: "message",
                color: .success
            )
        }
        .padding(.horizontal)
    }
}

#Preview {
    MetricsRow(metrics: Metrics(
        totalLeads: 42,
        overdueTask: 3,
        smsSentToday: 17,
        byState: ["NEW": 5, "ACKED": 12, "FOLLOWUP_PENDING": 8, "COMPLETED": 10, "DONE": 7]
    ))
    .background(Color.appBackground)
}
