import SwiftUI

struct LeadRowView: View {
    let lead: Lead

    var body: some View {
        HStack(spacing: 12) {
            // State indicator strip
            RoundedRectangle(cornerRadius: 2)
                .fill(stateColor)
                .frame(width: 3, height: 40)

            // Lead info
            VStack(alignment: .leading, spacing: 5) {
                HStack(spacing: 8) {
                    Text(lead.displayName)
                        .font(.bodyText)
                        .fontWeight(.medium)
                        .foregroundStyle(.textPrimary)
                        .lineLimit(1)

                    Spacer()

                    StatusChip(state: lead.state, compact: true)
                }

                HStack(spacing: 6) {
                    SourceBadge(source: lead.source)

                    Spacer()

                    if let lastTouch = lead.lastTouchAt {
                        Text(lastTouch.timeAgoDisplay)
                            .font(.caption1)
                            .foregroundStyle(.textMuted)
                    } else {
                        Text(lead.createdAt.timeAgoDisplay)
                            .font(.caption1)
                            .foregroundStyle(.textMuted)
                    }
                }
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
        .background(Color.surface)
        .clipShape(RoundedRectangle(cornerRadius: 10))
        .overlay(
            RoundedRectangle(cornerRadius: 10)
                .stroke(Color.border, lineWidth: 0.5)
        )
        .contentShape(Rectangle())
    }

    private var stateColor: Color {
        switch lead.state {
        case "NEW": return .brand
        case "ACKED": return .success
        case "FOLLOWUP_PENDING": return .warning
        case "COMPLETED": return .success
        case "DONE": return .textMuted
        default: return .textMuted
        }
    }
}

// MARK: - Date Extension
extension Date {
    var timeAgoDisplay: String {
        let now = Date()
        let diff = now.timeIntervalSince(self)

        switch diff {
        case ..<60: return "just now"
        case 60..<3600: return "\(Int(diff / 60))m ago"
        case 3600..<86400: return "\(Int(diff / 3600))h ago"
        case 86400..<604800: return "\(Int(diff / 86400))d ago"
        default:
            let formatter = DateFormatter()
            formatter.dateStyle = .short
            return formatter.string(from: self)
        }
    }
}

#Preview {
    VStack(spacing: 8) {
        LeadRowView(lead: Lead(
            id: UUID(),
            phone: "+15551234567",
            name: "John Smith",
            source: "missed_call",
            state: "NEW",
            unsubscribed: false,
            lastTouchAt: Date().addingTimeInterval(-3600),
            createdAt: Date().addingTimeInterval(-7200)
        ))
        LeadRowView(lead: Lead(
            id: UUID(),
            phone: "+15559876543",
            name: nil,
            source: "web_form",
            state: "FOLLOWUP_PENDING",
            unsubscribed: false,
            lastTouchAt: Date().addingTimeInterval(-90000),
            createdAt: Date().addingTimeInterval(-172800)
        ))
    }
    .padding()
    .background(Color.appBackground)
}
