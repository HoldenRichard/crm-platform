import Foundation

enum AppConfig {
    // MARK: - API
    static let apiBaseURL = "https://your-api.railway.app"

    // MARK: - Kinde OAuth
    static let kindeIssuerURL = "https://yourapp.kinde.com"
    static let kindeClientID = "your_client_id"
    static let kindeRedirectURI = "smsenforcer://auth/callback"
    static let kindeScopes = "openid profile email offline"

    // MARK: - Keychain
    static let keychainService = "com.smsenforcer.app"
    static let accessTokenKey = "access_token"
    static let refreshTokenKey = "refresh_token"
    static let tokenExpiryKey = "token_expiry"
}
