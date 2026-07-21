import Foundation

struct Lead: Codable, Identifiable, Hashable {
    let id: UUID
    let phone: String
    let name: String?
    let source: String
    let state: String
    let unsubscribed: Bool
    let lastTouchAt: Date?
    let createdAt: Date

    enum CodingKeys: String, CodingKey {
        case id
        case phone
        case name
        case source
        case state
        case unsubscribed
        case lastTouchAt = "last_touch_at"
        case createdAt = "created_at"
    }

    var displayName: String {
        name ?? phone
    }

    var stateColor: String {
        switch state {
        case "NEW": return "brand"
        case "ACKED": return "success"
        case "FOLLOWUP_PENDING": return "warning"
        case "COMPLETED": return "success"
        case "DONE": return "muted"
        default: return "muted"
        }
    }

    var sourceDisplayName: String {
        switch source {
        case "missed_call": return "Missed Call"
        case "web_form": return "Web Form"
        case "inbound_sms": return "Inbound SMS"
        case "sms_reply": return "SMS Reply"
        case "answered_call": return "Answered Call"
        default: return source.replacingOccurrences(of: "_", with: " ").capitalized
        }
    }
}

// MARK: - Lead State Change Request
struct StateChangeRequest: Encodable {
    let state: String
}

// MARK: - Lead Timeline Event
struct TimelineEvent: Codable, Identifiable {
    let id: UUID
    let eventType: String
    let note: String?
    let createdAt: Date

    enum CodingKeys: String, CodingKey {
        case id
        case eventType = "event_type"
        case note
        case createdAt = "created_at"
    }
}
