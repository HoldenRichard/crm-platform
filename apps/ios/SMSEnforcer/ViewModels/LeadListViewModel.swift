import Foundation

enum LeadFilter: String, CaseIterable {
    case all = "All"
    case new = "New"
    case followUp = "Follow-up"
    case overdue = "Overdue"
}

@Observable
final class LeadListViewModel {
    var leads: [Lead] = []
    var metrics: Metrics?
    var isLoading: Bool = false
    var error: String?
    var selectedFilter: LeadFilter = .all

    let business: Business
    private let api = APIClient.shared

    init(business: Business) {
        self.business = business
    }

    var filteredLeads: [Lead] {
        switch selectedFilter {
        case .all:
            return leads
        case .new:
            return leads.filter { $0.state == "NEW" }
        case .followUp:
            return leads.filter { $0.state == "FOLLOWUP_PENDING" }
        case .overdue:
            // Overdue: last touch was more than 24 hours ago and not done
            let cutoff = Date().addingTimeInterval(-86400)
            return leads.filter { lead in
                lead.state != "DONE" && lead.state != "COMPLETED" &&
                (lead.lastTouchAt.map { $0 < cutoff } ?? true)
            }
        }
    }

    @MainActor
    func load() async {
        isLoading = true
        error = nil
        defer { isLoading = false }

        await withTaskGroup(of: Void.self) { group in
            group.addTask { await self.loadLeads() }
            group.addTask { await self.loadMetrics() }
        }
    }

    @MainActor
    private func loadLeads() async {
        do {
            leads = try await api.get("/crm/businesses/\(business.id)/leads")
        } catch {
            self.error = error.localizedDescription
        }
    }

    @MainActor
    private func loadMetrics() async {
        do {
            metrics = try await api.get("/crm/businesses/\(business.id)/metrics")
        } catch {
            // Non-fatal — metrics are optional UI enhancement
        }
    }

    @MainActor
    func updateLeadState(leadID: UUID, newState: String) async {
        do {
            let _: Lead = try await api.post(
                "/crm/leads/\(leadID)/state",
                body: StateChangeRequest(state: newState)
            )
            // Update local state optimistically
            if let index = leads.firstIndex(where: { $0.id == leadID }) {
                // Reload to get fresh data
                await loadLeads()
            }
        } catch {
            self.error = error.localizedDescription
        }
    }

    @MainActor
    func refresh() async {
        await load()
    }
}
