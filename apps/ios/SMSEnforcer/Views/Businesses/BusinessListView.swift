import SwiftUI

struct BusinessListView: View {
    @State private var viewModel = BusinessListViewModel()
    @Environment(AuthService.self) private var authService

    var body: some View {
        NavigationStack {
            ZStack {
                Color.appBackground.ignoresSafeArea()

                Group {
                    if viewModel.isLoading && viewModel.businesses.isEmpty {
                        LoadingView(message: "Loading businesses...")
                    } else if let error = viewModel.error, viewModel.businesses.isEmpty {
                        ErrorView(message: error) {
                            Task { await viewModel.loadBusinesses() }
                        }
                    } else {
                        businessList
                    }
                }
            }
            .navigationTitle("Businesses")
            .navigationBarTitleDisplayMode(.large)
            .toolbarBackground(Color.appBackground, for: .navigationBar)
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button {
                        authService.signOut()
                    } label: {
                        Image(systemName: "rectangle.portrait.and.arrow.right")
                            .font(.system(size: 15))
                            .foregroundStyle(.textSecondary)
                    }
                }
            }
        }
        .task {
            await viewModel.loadBusinesses()
        }
    }

    private var businessList: some View {
        ScrollView {
            LazyVStack(spacing: 8) {
                if let error = viewModel.error {
                    ErrorBanner(message: error) {
                        viewModel.error = nil
                    }
                    .padding(.top, 8)
                }

                if viewModel.businesses.isEmpty {
                    emptyState
                } else {
                    ForEach(viewModel.businesses) { business in
                        NavigationLink(destination: LeadListView(business: business)) {
                            BusinessRowView(business: business)
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
        }
        .refreshable {
            await viewModel.refresh()
        }
    }

    private var emptyState: some View {
        VStack(spacing: 16) {
            Image(systemName: "building.2")
                .font(.system(size: 48))
                .foregroundStyle(.textMuted)
                .padding(.top, 60)
            Text("No businesses yet")
                .font(.titleText)
                .foregroundStyle(.textPrimary)
            Text("Businesses linked to your account will appear here.")
                .font(.footnoteText)
                .foregroundStyle(.textSecondary)
                .multilineTextAlignment(.center)
                .padding(.horizontal, 48)
        }
        .frame(maxWidth: .infinity)
    }
}

#Preview {
    BusinessListView()
        .environment(AuthService.shared)
}
