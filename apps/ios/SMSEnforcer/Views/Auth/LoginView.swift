import SwiftUI

struct LoginView: View {
    @Environment(AuthService.self) private var authService

    var body: some View {
        ZStack {
            Color.appBackground
                .ignoresSafeArea()

            VStack(spacing: 0) {
                Spacer()

                // Logo / Wordmark
                VStack(spacing: 16) {
                    // Icon mark
                    ZStack {
                        RoundedRectangle(cornerRadius: 20)
                            .fill(Color.brand.opacity(0.15))
                            .frame(width: 72, height: 72)
                        RoundedRectangle(cornerRadius: 20)
                            .stroke(Color.brand.opacity(0.3), lineWidth: 1)
                            .frame(width: 72, height: 72)
                        Image(systemName: "message.badge.circle.fill")
                            .font(.system(size: 36))
                            .foregroundStyle(Color.brand)
                    }

                    VStack(spacing: 6) {
                        Text("SMS Enforcer")
                            .font(.system(size: 28, weight: .bold))
                            .foregroundStyle(.textPrimary)

                        Text("Never lose a lead again")
                            .font(.bodyText)
                            .foregroundStyle(.textSecondary)
                    }
                }

                Spacer()

                // Auth section
                VStack(spacing: 16) {
                    if let error = authService.authError {
                        ErrorBanner(message: error) {
                            authService.authError = nil
                        }
                    }

                    Button {
                        Task {
                            do {
                                try await authService.signIn()
                            } catch AuthError.userCancelled {
                                // Silently ignore cancellation
                            } catch {
                                authService.authError = error.localizedDescription
                            }
                        }
                    } label: {
                        HStack(spacing: 10) {
                            if authService.isLoading {
                                ProgressView()
                                    .tint(.white)
                                    .scaleEffect(0.85)
                                Text("Signing in...")
                                    .font(.bodyText)
                                    .fontWeight(.semibold)
                            } else {
                                Image(systemName: "person.badge.key.fill")
                                    .font(.system(size: 16))
                                Text("Sign in with Kinde")
                                    .font(.bodyText)
                                    .fontWeight(.semibold)
                            }
                        }
                        .foregroundStyle(.white)
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 16)
                        .background(
                            authService.isLoading
                                ? Color.brand.opacity(0.6)
                                : Color.brand
                        )
                        .clipShape(RoundedRectangle(cornerRadius: 12))
                    }
                    .disabled(authService.isLoading)
                    .padding(.horizontal, 24)

                    Text("Secure sign in via OAuth 2.0")
                        .font(.caption1)
                        .foregroundStyle(.textMuted)
                }
                .padding(.bottom, 48)
            }
        }
    }
}

#Preview {
    LoginView()
        .environment(AuthService.shared)
}
