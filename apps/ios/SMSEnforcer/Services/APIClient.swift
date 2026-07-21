import Foundation

// MARK: - API Errors
enum APIError: Error, LocalizedError {
    case invalidURL
    case noData
    case unauthorized
    case notFound
    case serverError(Int, String?)
    case decodingError(Error)
    case networkError(Error)

    var errorDescription: String? {
        switch self {
        case .invalidURL: return "Invalid URL"
        case .noData: return "No data received"
        case .unauthorized: return "Unauthorized — please sign in again"
        case .notFound: return "Resource not found"
        case .serverError(let code, let message):
            return message ?? "Server error (\(code))"
        case .decodingError(let error): return "Failed to decode response: \(error.localizedDescription)"
        case .networkError(let error): return "Network error: \(error.localizedDescription)"
        }
    }
}

// MARK: - API Client
actor APIClient {
    static let shared = APIClient()

    private let baseURL: URL
    private let session: URLSession
    private let decoder: JSONDecoder
    private let encoder: JSONEncoder
    private let authService: AuthService

    init(authService: AuthService = .shared) {
        guard let url = URL(string: AppConfig.apiBaseURL) else {
            fatalError("Invalid API base URL in AppConfig")
        }
        self.baseURL = url
        self.authService = authService

        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 30
        config.timeoutIntervalForResource = 60
        self.session = URLSession(configuration: config)

        self.decoder = JSONDecoder()
        self.decoder.dateDecodingStrategy = .custom { decoder in
            let container = try decoder.singleValueContainer()
            let string = try container.decode(String.self)

            // Try ISO8601 with fractional seconds first
            let isoFormatter = ISO8601DateFormatter()
            isoFormatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
            if let date = isoFormatter.date(from: string) {
                return date
            }

            // Try ISO8601 without fractional seconds
            isoFormatter.formatOptions = [.withInternetDateTime]
            if let date = isoFormatter.date(from: string) {
                return date
            }

            throw DecodingError.dataCorruptedError(
                in: container,
                debugDescription: "Cannot decode date: \(string)"
            )
        }

        self.encoder = JSONEncoder()
        self.encoder.dateEncodingStrategy = .iso8601
    }

    // MARK: - GET
    func get<T: Decodable>(_ path: String) async throws -> T {
        let request = try await buildRequest(method: "GET", path: path)
        return try await perform(request, retryOnUnauthorized: true)
    }

    // MARK: - POST
    func post<T: Decodable, B: Encodable>(_ path: String, body: B) async throws -> T {
        var request = try await buildRequest(method: "POST", path: path)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try encoder.encode(body)
        return try await perform(request, retryOnUnauthorized: true)
    }

    // MARK: - POST (no response body)
    func postVoid<B: Encodable>(_ path: String, body: B) async throws {
        var request = try await buildRequest(method: "POST", path: path)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try encoder.encode(body)
        let _: EmptyResponse = try await perform(request, retryOnUnauthorized: true)
    }

    // MARK: - Request Builder
    private func buildRequest(method: String, path: String) async throws -> URLRequest {
        guard let url = URL(string: path, relativeTo: baseURL) else {
            throw APIError.invalidURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = method

        if let token = await authService.accessToken {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }

        return request
    }

    // MARK: - Perform Request
    private func perform<T: Decodable>(_ request: URLRequest, retryOnUnauthorized: Bool) async throws -> T {
        do {
            let (data, response) = try await session.data(for: request)

            guard let httpResponse = response as? HTTPURLResponse else {
                throw APIError.noData
            }

            switch httpResponse.statusCode {
            case 200...299:
                // Handle empty response body
                if data.isEmpty, let empty = EmptyResponse() as? T {
                    return empty
                }
                do {
                    return try decoder.decode(T.self, from: data)
                } catch {
                    throw APIError.decodingError(error)
                }

            case 401:
                if retryOnUnauthorized {
                    // Try to refresh token and retry
                    try await authService.refreshIfNeeded()
                    var retryRequest = request
                    if let token = await authService.accessToken {
                        retryRequest.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
                    }
                    return try await perform(retryRequest, retryOnUnauthorized: false)
                }
                throw APIError.unauthorized

            case 404:
                throw APIError.notFound

            default:
                let message = String(data: data, encoding: .utf8)
                throw APIError.serverError(httpResponse.statusCode, message)
            }
        } catch let error as APIError {
            throw error
        } catch {
            throw APIError.networkError(error)
        }
    }
}

// MARK: - Empty Response Helper
private struct EmptyResponse: Codable {
    init() {}
    init(from decoder: Decoder) throws {}
    func encode(to encoder: Encoder) throws {}
}
