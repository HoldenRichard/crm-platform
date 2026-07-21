import Foundation

struct Business: Codable, Identifiable, Hashable {
    let id: UUID
    let name: String
    let smsNumber: String
    let ownerPhone: String
    let timezone: String

    enum CodingKeys: String, CodingKey {
        case id
        case name
        case smsNumber = "sms_number"
        case ownerPhone = "owner_phone"
        case timezone
    }
}
