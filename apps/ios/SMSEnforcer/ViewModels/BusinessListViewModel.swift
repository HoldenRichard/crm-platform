import Foundation

@Observable
final class BusinessListViewModel {
    var businesses: [Business] = []
    var isLoading: Bool = false
    var error: String?

    private let api = APIClient.shared

    @MainActor
    func loadBusinesses() async {
        isLoading = true
        error = nil
        defer { isLoading = false }

        do {
            businesses = try await api.get("/crm/businesses")
        } catch {
            self.error = error.localizedDescription
        }
    }

    @MainActor
    func refresh() async {
        await loadBusinesses()
    }
}
