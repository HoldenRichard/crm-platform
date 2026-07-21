import Foundation

@Observable
final class LeadDetailViewModel {
    var lead: Lead
    var messages: [SMSMessage] = []
    var timeline: [TimelineEvent] = []
    var isLoading: Bool = false
    var isSending: Bool = false
    var error: String?
    var composeText: String = ""
    var showTimeline: Bool = false

    private let api = APIClient.shared

    init(lead: Lead) {
        self.lead = lead
    }

    @MainActor
    func load() async {
        isLoading = true
        error = nil
        defer { isLoading = false }

        await withTaskGroup(of: Void.self) { group in
            group.addTask { await self.loadSMSThread() }
            group.addTask { await self.loadTimeline() }
        }
    }

    @MainActor
    private func loadSMSThread() async {
        do {
            let response: SMSThreadResponse = try await api.get("/crm/leads/\(lead.id)/sms-thread")
            messages = response.messages.sorted { $0.timestamp < $1.timestamp }
        } catch {
            self.error = error.localizedDescription
        }
    }

    @MainActor
    private func loadTimeline() async {
        do {
            timeline = try await api.get("/crm/leads/\(lead.id)/timeline")
        } catch {
            // Non-fatal
        }
    }

    @MainActor
    func sendMessage() async {
        let text = composeText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }

        isSending = true
        error = nil
        defer { isSending = false }

        do {
            let _: SMSMessage = try await api.post(
                "/crm/leads/\(lead.id)/sms",
                body: SendSMSRequest(body: text)
            )
            composeText = ""
            await loadSMSThread()
        } catch {
            self.error = error.localizedDescription
        }
    }

    @MainActor
    func markFollowUp() async {
        await updateState("FOLLOWUP_PENDING")
    }

    @MainActor
    func markComplete() async {
        do {
            let _: Lead = try await api.post(
                "/crm/leads/\(lead.id)/complete",
                body: EmptyBody()
            )
            lead = Lead(
                id: lead.id,
                phone: lead.phone,
                name: lead.name,
                source: lead.source,
                state: "COMPLETED",
                unsubscribed: lead.unsubscribed,
                lastTouchAt: lead.lastTouchAt,
                createdAt: lead.createdAt
            )
        } catch {
            self.error = error.localizedDescription
        }
    }

    @MainActor
    func markDone() async {
        await updateState("DONE")
    }

    @MainActor
    private func updateState(_ newState: String) async {
        do {
            let updated: Lead = try await api.post(
                "/crm/leads/\(lead.id)/state",
                body: StateChangeRequest(state: newState)
            )
            lead = updated
        } catch {
            self.error = error.localizedDescription
        }
    }

    @MainActor
    func refresh() async {
        await load()
    }
}

// MARK: - Empty Body Helper
private struct EmptyBody: Encodable {}
