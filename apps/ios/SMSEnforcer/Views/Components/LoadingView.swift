import SwiftUI

struct LoadingView: View {
    var message: String = "Loading..."

    var body: some View {
        VStack(spacing: 16) {
            ProgressView()
                .tint(.brand)
                .scaleEffect(1.2)
            Text(message)
                .font(.footnoteText)
                .foregroundStyle(.textSecondary)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.appBackground)
    }
}

// MARK: - Inline Loading
struct InlineLoadingView: View {
    var body: some View {
        HStack {
            Spacer()
            ProgressView()
                .tint(.brand)
            Spacer()
        }
        .padding(.vertical, 20)
    }
}

#Preview {
    LoadingView(message: "Loading businesses...")
}
