import SwiftUI

// MARK: - Color Design Tokens
extension Color {
    static let appBackground = Color(hex: "#0F0F0F")
    static let surface = Color(hex: "#141414")
    static let surfaceElevated = Color(hex: "#1A1A1A")
    static let brand = Color(hex: "#5E6AD2")
    static let destructive = Color(hex: "#E5484D")
    static let success = Color(hex: "#30A46C")
    static let warning = Color(hex: "#F76B15")
    static let textPrimary = Color.white
    static let textSecondary = Color(hex: "#8B8B8B")
    static let textMuted = Color(hex: "#555555")
    static let border = Color(hex: "#252525")
}

// MARK: - Hex Color Init
extension Color {
    init(hex: String) {
        var sanitized = hex.trimmingCharacters(in: .whitespacesAndNewlines)
        if sanitized.hasPrefix("#") {
            sanitized = String(sanitized.dropFirst())
        }

        var rgb: UInt64 = 0
        Scanner(string: sanitized).scanHexInt64(&rgb)

        let r, g, b: Double
        switch sanitized.count {
        case 6:
            r = Double((rgb >> 16) & 0xFF) / 255.0
            g = Double((rgb >> 8) & 0xFF) / 255.0
            b = Double(rgb & 0xFF) / 255.0
        case 8:
            r = Double((rgb >> 24) & 0xFF) / 255.0
            g = Double((rgb >> 16) & 0xFF) / 255.0
            b = Double((rgb >> 8) & 0xFF) / 255.0
        default:
            r = 1; g = 1; b = 1
        }
        self.init(red: r, green: g, blue: b)
    }
}

// MARK: - Typography Scale
extension Font {
    static let caption2 = Font.system(size: 11, weight: .regular)
    static let caption1 = Font.system(size: 12, weight: .regular)
    static let footnoteText = Font.system(size: 13, weight: .regular)
    static let bodyText = Font.system(size: 15, weight: .regular)
    static let titleText = Font.system(size: 20, weight: .semibold)
}

// MARK: - View Modifiers
struct CardStyle: ViewModifier {
    func body(content: Content) -> some View {
        content
            .background(Color.surface)
            .clipShape(RoundedRectangle(cornerRadius: 10))
            .overlay(
                RoundedRectangle(cornerRadius: 10)
                    .stroke(Color.border, lineWidth: 0.5)
            )
    }
}

extension View {
    func cardStyle() -> some View {
        modifier(CardStyle())
    }
}
