import Foundation
import AuthenticationServices
import CryptoKit

// MARK: - Token Response
private struct TokenResponse: Codable {
    let accessToken: String
    let refreshToken: String?
    let expiresIn: Int
    let tokenType: String

    enum CodingKeys: String, CodingKey {
        case accessToken = "access_token"
        case refreshToken = "refresh_token"
        case expiresIn = "expires_in"
        case tokenType = "token_type"
    }
}

// MARK: - AuthService
@Observable
final class AuthService: NSObject {
    static let shared = AuthService()

    var isAuthenticated: Bool = false
    var accessToken: String?
    var isLoading: Bool = false
    var authError: String?

    private let keychain = KeychainHelper.shared
    private var tokenExpiry: Date?
    private var webAuthSession: ASWebAuthenticationSession?

    override init() {
        super.init()
        restoreSession()
    }

    // MARK: - Session Restore
    private func restoreSession() {
        guard let token = try? keychain.read(forKey: AppConfig.accessTokenKey),
              let expiryString = try? keychain.read(forKey: AppConfig.tokenExpiryKey),
              let expiryInterval = Double(expiryString) else {
            isAuthenticated = false
            return
        }

        let expiry = Date(timeIntervalSince1970: expiryInterval)
        if expiry > Date().addingTimeInterval(60) {
            accessToken = token
            tokenExpiry = expiry
            isAuthenticated = true
        } else {
            // Token expired, will need refresh
            isAuthenticated = false
        }
    }

    // MARK: - Sign In
    @MainActor
    func signIn() async throws {
        isLoading = true
        authError = nil
        defer { isLoading = false }

        let codeVerifier = generateCodeVerifier()
        let codeChallenge = generateCodeChallenge(from: codeVerifier)
        let state = UUID().uuidString

        var components = URLComponents(string: "\(AppConfig.kindeIssuerURL)/oauth2/auth")
        components?.queryItems = [
            URLQueryItem(name: "client_id", value: AppConfig.kindeClientID),
            URLQueryItem(name: "redirect_uri", value: AppConfig.kindeRedirectURI),
            URLQueryItem(name: "response_type", value: "code"),
            URLQueryItem(name: "scope", value: AppConfig.kindeScopes),
            URLQueryItem(name: "state", value: state),
            URLQueryItem(name: "code_challenge", value: codeChallenge),
            URLQueryItem(name: "code_challenge_method", value: "S256")
        ]

        guard let authURL = components?.url else {
            throw AuthError.invalidConfiguration
        }

        let callbackScheme = "smsenforcer"
        let callbackURL = try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<URL, Error>) in
            let session = ASWebAuthenticationSession(
                url: authURL,
                callbackURLScheme: callbackScheme
            ) { callbackURL, error in
                if let error = error {
                    if (error as? ASWebAuthenticationSessionError)?.code == .canceledLogin {
                        continuation.resume(throwing: AuthError.userCancelled)
                    } else {
                        continuation.resume(throwing: error)
                    }
                    return
                }
                guard let url = callbackURL else {
                    continuation.resume(throwing: AuthError.invalidCallback)
                    return
                }
                continuation.resume(returning: url)
            }
            session.presentationContextProvider = self
            session.prefersEphemeralWebBrowserSession = false
            self.webAuthSession = session
            session.start()
        }

        // Extract code from callback
        guard let components = URLComponents(url: callbackURL, resolvingAgainstBaseURL: false),
              let codeItem = components.queryItems?.first(where: { $0.name == "code" }),
              let code = codeItem.value else {
            throw AuthError.invalidCallback
        }

        // Verify state
        let returnedState = components.queryItems?.first(where: { $0.name == "state" })?.value
        guard returnedState == state else {
            throw AuthError.stateMismatch
        }

        // Exchange code for tokens
        try await exchangeCode(code, codeVerifier: codeVerifier)
    }

    // MARK: - Token Exchange
    private func exchangeCode(_ code: String, codeVerifier: String) async throws {
        guard let tokenURL = URL(string: "\(AppConfig.kindeIssuerURL)/oauth2/token") else {
            throw AuthError.invalidConfiguration
        }

        var request = URLRequest(url: tokenURL)
        request.httpMethod = "POST"
        request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")

        let body = [
            "grant_type": "authorization_code",
            "client_id": AppConfig.kindeClientID,
            "code": code,
            "redirect_uri": AppConfig.kindeRedirectURI,
            "code_verifier": codeVerifier
        ]

        request.httpBody = body
            .map { "\($0.key)=\($0.value.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? $0.value)" }
            .joined(separator: "&")
            .data(using: .utf8)

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            throw AuthError.tokenExchangeFailed
        }

        let decoder = JSONDecoder()
        let tokenResponse = try decoder.decode(TokenResponse.self, from: data)
        try storeTokens(tokenResponse)
    }

    // MARK: - Refresh Token
    func refreshIfNeeded() async throws {
        guard let expiry = tokenExpiry else {
            throw AuthError.notAuthenticated
        }

        // Only refresh if expiring within 5 minutes
        guard expiry < Date().addingTimeInterval(300) else { return }

        guard let refreshToken = try? keychain.read(forKey: AppConfig.refreshTokenKey) else {
            await MainActor.run {
                self.isAuthenticated = false
                self.accessToken = nil
            }
            throw AuthError.notAuthenticated
        }

        guard let tokenURL = URL(string: "\(AppConfig.kindeIssuerURL)/oauth2/token") else {
            throw AuthError.invalidConfiguration
        }

        var request = URLRequest(url: tokenURL)
        request.httpMethod = "POST"
        request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")

        let body = [
            "grant_type": "refresh_token",
            "client_id": AppConfig.kindeClientID,
            "refresh_token": refreshToken
        ]

        request.httpBody = body
            .map { "\($0.key)=\($0.value.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? $0.value)" }
            .joined(separator: "&")
            .data(using: .utf8)

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            await MainActor.run {
                self.isAuthenticated = false
                self.accessToken = nil
            }
            throw AuthError.tokenRefreshFailed
        }

        let decoder = JSONDecoder()
        let tokenResponse = try decoder.decode(TokenResponse.self, from: data)
        try storeTokens(tokenResponse)
    }

    // MARK: - Sign Out
    @MainActor
    func signOut() {
        keychain.clearAll()
        accessToken = nil
        tokenExpiry = nil
        isAuthenticated = false
    }

    // MARK: - Token Storage
    private func storeTokens(_ response: TokenResponse) throws {
        let expiry = Date().addingTimeInterval(TimeInterval(response.expiresIn))

        try keychain.save(response.accessToken, forKey: AppConfig.accessTokenKey)
        if let refreshToken = response.refreshToken {
            try keychain.save(refreshToken, forKey: AppConfig.refreshTokenKey)
        }
        try keychain.save(String(expiry.timeIntervalSince1970), forKey: AppConfig.tokenExpiryKey)

        Task { @MainActor in
            self.accessToken = response.accessToken
            self.tokenExpiry = expiry
            self.isAuthenticated = true
        }
    }

    // MARK: - PKCE Helpers
    private func generateCodeVerifier() -> String {
        var buffer = [UInt8](repeating: 0, count: 32)
        _ = SecRandomCopyBytes(kSecRandomDefault, buffer.count, &buffer)
        return Data(buffer)
            .base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
            .trimmingCharacters(in: .whitespaces)
    }

    private func generateCodeChallenge(from verifier: String) -> String {
        guard let data = verifier.data(using: .utf8) else { return verifier }
        let digest = SHA256.hash(data: data)
        return Data(digest)
            .base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
            .trimmingCharacters(in: .whitespaces)
    }
}

// MARK: - ASWebAuthenticationPresentationContextProviding
extension AuthService: ASWebAuthenticationPresentationContextProviding {
    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        ASPresentationAnchor()
    }
}

// MARK: - AuthError
enum AuthError: Error, LocalizedError {
    case invalidConfiguration
    case userCancelled
    case invalidCallback
    case stateMismatch
    case tokenExchangeFailed
    case tokenRefreshFailed
    case notAuthenticated

    var errorDescription: String? {
        switch self {
        case .invalidConfiguration: return "Invalid OAuth configuration"
        case .userCancelled: return "Sign in was cancelled"
        case .invalidCallback: return "Invalid callback URL received"
        case .stateMismatch: return "OAuth state mismatch — possible CSRF attack"
        case .tokenExchangeFailed: return "Failed to exchange authorization code for tokens"
        case .tokenRefreshFailed: return "Failed to refresh access token"
        case .notAuthenticated: return "Not authenticated"
        }
    }
}
