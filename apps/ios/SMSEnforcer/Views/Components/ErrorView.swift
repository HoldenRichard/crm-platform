import SwiftUI

struct ErrorView: View {
    let message: String
    var retryAction: (() -> Void)?

    var body: some View {
        VStack(spacing: 16) {
            Image(systemName: "exclamationmark.triangle")
                .font(.system(size: 40))
                .foregroundStyle(.destructive)

            Text("Something went wrong")
                .font(.titleText)
                .foregroundStyle(.textPrimary)

            Text(message)
                .font(.footnoteText)
                .foregroundStyle(.textSecondary)
                .multilineTextAlignment(.center)
                .padding(.horizontal, 32)

            if let retryAction {
                Button(action: retryAction) {
                    HStack(spacing: 6) {
                        Image(systemName: "arrow.clockwise")
                        Text("Retry")
                    }
                    .font(.bodyText)
                    .fontWeight(.medium)
                    .foregroundStyle(.brand)
                    .padding(.horizontal, 24)
                    .padding(.vertical, 10)
                    .background(Color.brand.opacity(0.12))
                    .clipShape(RoundedRectangle(cornerRadius: 8))
                    .overlay(
                        RoundedRectangle(cornerRadius: 8)
                            .stroke(Color.brand.opacity(0.25), lineWidth: 0.5)
                    )
                }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.appBackground)
    }
}

// MARK: - Inline Error Banner
struct ErrorBanner: View {
    let message: String
    var onDismiss: (() -> Void)?

    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: "exclamationmark.circle.fill")
                .foregroundStyle(.destructive)
                .font(.system(size: 14))

            Text(message)
                .font(.footnoteText)
                .foregroundStyle(.textPrimary)
                .lineLimit(2)

            Spacer()

            if let onDismiss {
                Button(action: onDismiss) {
                    Image(systemName: "xmark")
                        .font(.system(size: 11, weight: .semibold))
                        .foregroundStyle(.textSecondary)
                }
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
        .background(Color.destructive.opacity(0.1))
        .clipShape(RoundedRectangle(cornerRadius: 8))
        .overlay(
            RoundedRectangle(cornerRadius: 8)
                .stroke(Color.destructive.opacity(0.25), lineWidth: 0.5)
        )
        .padding(.horizontal)
    }
}

#Preview {
    VStack {
        ErrorView(message: "Failed to load businesses. Check your connection.", retryAction: {})
        ErrorBanner(message: "Failed to send SMS", onDismiss: {})
            .padding(.top, 20)
    }
    .background(Color.appBackground)
}
