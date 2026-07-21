# iOS Agent Memory

## Project Context
- App: sms-enforcer companion app for business owners
- Backend: FastAPI, Kinde JWT auth
- iOS target: iOS 17, SwiftUI, Swift 5.9+
- Bundle ID: `com.smsenforcer.app`
- URL scheme: `smsenforcer://` (for OAuth callback)

## App Location
`<repo-root>/apps/ios/`

## Architecture Decisions
- `APIClient` is an `actor` (thread-safe singleton). Custom ISO8601 date decoder handles fractional + non-fractional seconds.
- 401 triggers single token refresh + retry, guarded by `retryOnUnauthorized` flag.
- `AuthService` is `@Observable`. PKCE uses `CryptoKit.SHA256`. State param validated against CSRF.
- Tokens stored in Keychain with `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`.
- `KeychainHelper` uses delete-then-add pattern.
- Explicit `CodingKeys` for snake_case→camelCase (not keyDecodingStrategy).
- Lead filtering (All/New/Follow-up/Overdue) is client-side computed.
- Chat bubbles use custom `BubbleShape` with `RectangleCornerRadii` for asymmetric corners.

## Config (placeholders to replace before first build)
`apps/ios/SMSEnforcer/Config/AppConfig.swift`:
- `apiBaseURL` → Railway/production URL
- `kindeIssuerURL` → Kinde domain (e.g. `https://yourapp.kinde.com`)
- `kindeClientID` → Kinde client ID from web .env.local

## API Endpoints Used
- GET /crm/businesses → Business list
- GET /crm/businesses/{id}/leads → Lead list
- GET /crm/businesses/{id}/metrics → Metrics
- POST /crm/leads/{id}/state → State change
- GET /crm/leads/{id}/sms-thread → { lead, messages } (SMSThread shape)
- POST /crm/leads/{id}/sms → Send manual SMS
- POST /crm/leads/{id}/complete → Mark job complete

## Backend Shape Assumptions to Verify
- `GET /crm/leads/{id}/sms-thread` — iOS app assumes `{ messages: [...] }` via `SMSThreadResponse` wrapper.
  Actual backend returns `{ lead: {...}, messages: [...] }` — this matches, wrapper is correct.
- `POST /crm/leads/{id}/complete` — assumed empty body; verify endpoint signature in crm.py.
