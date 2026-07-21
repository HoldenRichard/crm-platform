import Foundation

struct SMSMessage: Codable, Identifiable {
    let id: String
    let direction: String  // "inbound" | "outbound"
    let body: String
    let purpose: String
    let status: String
    let timestamp: Date

    var isOutbound: Bool {
        direction == "outbound"
    }

    var isInbound: Bool {
        direction == "inbound"
    }

    var statusColor: String {
        switch status.lowercased() {
        case "delivered", "sent": return "success"
        case "failed", "undelivered": return "destructive"
        default: return "muted"
        }
    }

    var purposeDisplayName: String {
        switch purpose {
        case "ACK": return "Acknowledgment"
        case "FOLLOWUP_1", "FOLLOWUP_2", "FOLLOWUP_3": return "Follow-up"
        case "COMPLETE": return "Job Complete"
        case "REVIEW": return "Review Request"
        case "MANUAL": return "Manual"
        default: return purpose.replacingOccurrences(of: "_", with: " ").capitalized
        }
    }
}

// MARK: - Send SMS Request
struct SendSMSRequest: Encodable {
    let body: String
}

// MARK: - SMS Thread Response
struct SMSThreadResponse: Codable {
    let messages: [SMSMessage]
}
