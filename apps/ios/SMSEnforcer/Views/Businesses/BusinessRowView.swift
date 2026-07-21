import SwiftUI

struct BusinessRowView: View {
    let business: Business
    var overdueCount: Int = 0

    var body: some View {
        HStack(spacing: 14) {
            // Business icon
            ZStack {
                RoundedRectangle(cornerRadius: 10)
                    .fill(Color.brand.opacity(0.12))
                    .frame(width: 44, height: 44)
                Text(business.name.prefix(1).uppercased())
                    .font(.system(size: 18, weight: .semibold))
                    .foregroundStyle(.brand)
            }

            // Business info
            VStack(alignment: .leading, spacing: 4) {
                Text(business.name)
                    .font(.bodyText)
                    .fontWeight(.medium)
                    .foregroundStyle(.textPrimary)

                Text(business.smsNumber)
                    .font(.caption1)
                    .foregroundStyle(.textSecondary)
            }

            Spacer()

            // Overdue indicator
            VStack(alignment: .trailing, spacing: 4) {
                if overdueCount > 0 {
                    HStack(spacing: 4) {
                        Circle()
                            .fill(Color.destructive)
                            .frame(width: 7, height: 7)
                        Text("\(overdueCount) overdue")
                            .font(.caption2)
                            .foregroundStyle(.destructive)
                    }
                } else {
                    Circle()
                        .fill(Color.success)
                        .frame(width: 7, height: 7)
                }

                Image(systemName: "chevron.right")
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundStyle(.textMuted)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
        .background(Color.surface)
        .clipShape(RoundedRectangle(cornerRadius: 10))
        .overlay(
            RoundedRectangle(cornerRadius: 10)
                .stroke(Color.border, lineWidth: 0.5)
        )
        .contentShape(Rectangle())
    }
}

#Preview {
    VStack(spacing: 8) {
        BusinessRowView(
            business: Business(
                id: UUID(),
                name: "Acme Plumbing",
                smsNumber: "+15551234567",
                ownerPhone: "+15559876543",
                timezone: "America/New_York"
            ),
            overdueCount: 3
        )
        BusinessRowView(
            business: Business(
                id: UUID(),
                name: "Green Lawn Care",
                smsNumber: "+15557654321",
                ownerPhone: "+15559876543",
                timezone: "America/Chicago"
            ),
            overdueCount: 0
        )
    }
    .padding()
    .background(Color.appBackground)
}
