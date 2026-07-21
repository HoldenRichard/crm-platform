import SwiftUI

struct LeadListView: View {
    let business: Business
    @State private var viewModel: LeadListViewModel

    init(business: Business) {
        self.business = business
        _viewModel = State(wrappedValue: LeadListViewModel(business: business))
    }

    var body: some View {
        ZStack {
            Color.appBackground.ignoresSafeArea()

            Group {
                if viewModel.isLoading && viewModel.leads.isEmpty {
                    LoadingView(message: "Loading leads...")
                } else if let error = viewModel.error, viewModel.leads.isEmpty {
                    ErrorView(message: error) {
                        Task { await viewModel.load() }
                    }
                } else {
                    leadContent
                }
            }
        }
        .navigationTitle(business.name)
        .navigationBarTitleDisplayMode(.inline)
        .toolbarBackground(Color.appBackground, for: .navigationBar)
        .task {
            await viewModel.load()
        }
    }

    private var leadContent: some View {
        ScrollView {
            LazyVStack(spacing: 0, pinnedViews: [.sectionHeaders]) {
                // Metrics section
                if let metrics = viewModel.metrics {
                    MetricsRow(metrics: metrics)
                        .padding(.top, 12)
                        .padding(.bottom, 8)
                }

                // Filter tabs
                Section(header: filterHeader) {
                    if let error = viewModel.error {
                        ErrorBanner(message: error) {
                            viewModel.error = nil
                        }
                        .padding(.top, 8)
                    }

                    if viewModel.filteredLeads.isEmpty {
                        emptyFilterState
                    } else {
                        LazyVStack(spacing: 8) {
                            ForEach(viewModel.filteredLeads) { lead in
                                NavigationLink(destination: LeadDetailView(lead: lead)) {
                                    LeadRowView(lead: lead)
                                }
                                .buttonStyle(.plain)
                                .swipeActions(edge: .trailing, allowsFullSwipe: false) {
                                    Button {
                                        Task {
                                            await viewModel.updateLeadState(leadID: lead.id, newState: "DONE")
                                        }
                                    } label: {
                                        Label("Done", systemImage: "checkmark.circle")
                                    }
                                    .tint(.success)

                                    Button {
                                        Task {
                                            await viewModel.updateLeadState(leadID: lead.id, newState: "FOLLOWUP_PENDING")
                                        }
                                    } label: {
                                        Label("Snooze", systemImage: "clock.arrow.circlepath")
                                    }
                                    .tint(.warning)
                                }
                            }
                        }
                        .padding(.horizontal, 16)
                        .padding(.vertical, 8)
                    }
                }
            }
        }
        .refreshable {
            await viewModel.refresh()
        }
    }

    private var filterHeader: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 6) {
                ForEach(LeadFilter.allCases, id: \.self) { filter in
                    FilterTab(
                        title: filterTitle(filter),
                        isSelected: viewModel.selectedFilter == filter
                    ) {
                        viewModel.selectedFilter = filter
                    }
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
        }
        .background(Color.appBackground)
    }

    private func filterTitle(_ filter: LeadFilter) -> String {
        switch filter {
        case .all:
            return "All (\(viewModel.leads.count))"
        case .new:
            let count = viewModel.leads.filter { $0.state == "NEW" }.count
            return "New (\(count))"
        case .followUp:
            let count = viewModel.leads.filter { $0.state == "FOLLOWUP_PENDING" }.count
            return "Follow-up (\(count))"
        case .overdue:
            let cutoff = Date().addingTimeInterval(-86400)
            let count = viewModel.leads.filter { lead in
                lead.state != "DONE" && lead.state != "COMPLETED" &&
                (lead.lastTouchAt.map { $0 < cutoff } ?? true)
            }.count
            return "Overdue (\(count))"
        }
    }

    private var emptyFilterState: some View {
        VStack(spacing: 12) {
            Image(systemName: "checkmark.circle")
                .font(.system(size: 40))
                .foregroundStyle(.success)
                .padding(.top, 40)
            Text("All clear!")
                .font(.titleText)
                .foregroundStyle(.textPrimary)
            Text("No leads in this category right now.")
                .font(.footnoteText)
                .foregroundStyle(.textSecondary)
        }
        .frame(maxWidth: .infinity)
        .padding(.bottom, 40)
    }
}

// MARK: - Filter Tab
private struct FilterTab: View {
    let title: String
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.system(size: 13, weight: isSelected ? .semibold : .regular))
                .foregroundStyle(isSelected ? .brand : .textSecondary)
                .padding(.horizontal, 12)
                .padding(.vertical, 6)
                .background(
                    isSelected
                        ? Color.brand.opacity(0.12)
                        : Color.surface
                )
                .clipShape(Capsule())
                .overlay(
                    Capsule()
                        .stroke(
                            isSelected ? Color.brand.opacity(0.3) : Color.border,
                            lineWidth: 0.5
                        )
                )
        }
        .buttonStyle(.plain)
    }
}

#Preview {
    NavigationStack {
        LeadListView(business: Business(
            id: UUID(),
            name: "Acme Plumbing",
            smsNumber: "+15551234567",
            ownerPhone: "+15559876543",
            timezone: "America/New_York"
        ))
    }
}
