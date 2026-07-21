import SwiftUI

struct StatusChip: View {
    let state: String
    var compact: Bool = false

    private var displayText: String {
        switch state {
        case "NEW": return "New"
        case "ACKED": return "Acked"
        case "FOLLOWUP_PENDING": return "Follow-up"
        case "COMPLETED": return "Completed"
        case "DONE": return "Done"
        default: return state
        }
    }

    private var chipColor: Color {
        switch state {
        case "NEW": return .brand
        case "ACKED": return .success
        case "FOLLOWUP_PENDING": return .warning
        case "COMPLETED": return .success
        case "DONE": return .textMuted
        default: return .textMuted
        }
    }

    var body: some View {
        Text(displayText)
            .font(compact ? .caption2 : .caption1)
            .fontWeight(.medium)
            .foregroundStyle(chipColor)
            .padding(.horizontal, compact ? 6 : 8)
            .padding(.vertical, compact ? 2 : 4)
            .background(chipColor.opacity(0.12))
            .clipShape(Capsule())
            .overlay(
                Capsule()
                    .stroke(chipColor.opacity(0.25), lineWidth: 0.5)
            )
    }
}

// MARK: - Source Badge
struct SourceBadge: View {
    let source: String

    private var displayText: String {
        switch source {
        case "missed_call": return "Missed Call"
        case "web_form": return "Web Form"
        case "inbound_sms": return "SMS"
        case "sms_reply": return "Reply"
        case "answered_call": return "Call"
        default: return source
        }
    }

    private var icon: String {
        switch source {
        case "missed_call", "answered_call": return "phone"
        case "web_form": return "globe"
        case "inbound_sms", "sms_reply": return "message"
        default: return "questionmark.circle"
        }
    }

    var body: some View {
        HStack(spacing: 3) {
            Image(systemName: icon)
                .font(.system(size: 10))
            Text(displayText)
                .font(.caption2)
        }
        .foregroundStyle(Color.textSecondary)
        .padding(.horizontal, 6)
        .padding(.vertical, 3)
        .background(Color.surfaceElevated)
        .clipShape(Capsule())
        .overlay(
            Capsule()
                .stroke(Color.border, lineWidth: 0.5)
        )
    }
}

#Preview {
    VStack(spacing: 12) {
        StatusChip(state: "NEW")
        StatusChip(state: "ACKED")
        StatusChip(state: "FOLLOWUP_PENDING")
        StatusChip(state: "COMPLETED")
        StatusChip(state: "DONE")
        SourceBadge(source: "missed_call")
        SourceBadge(source: "web_form")
        SourceBadge(source: "inbound_sms")
    }
    .padding()
    .background(Color.appBackground)
}
