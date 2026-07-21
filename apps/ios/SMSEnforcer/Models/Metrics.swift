import Foundation

struct Metrics: Codable {
    let totalLeads: Int
    let overdueTask: Int
    let smsSentToday: Int
    let byState: [String: Int]

    enum CodingKeys: String, CodingKey {
        case totalLeads = "total_leads"
        case overdueTask = "overdue_tasks"
        case smsSentToday = "sms_sent_today"
        case byState = "by_state"
    }

    var activeLeads: Int {
        let activeStates = ["NEW", "ACKED", "FOLLOWUP_PENDING"]
        return activeStates.compactMap { byState[$0] }.reduce(0, +)
    }
}
