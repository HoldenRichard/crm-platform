import SwiftUI

@main
struct SMSEnforcerApp: App {
    @State private var authService = AuthService.shared

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(authService)
                .preferredColorScheme(.dark)
        }
    }
}

// MARK: - Root View
struct RootView: View {
    @Environment(AuthService.self) private var authService

    var body: some View {
        Group {
            if authService.isAuthenticated {
                MainTabView()
            } else {
                LoginView()
            }
        }
        .onOpenURL { url in
            // Handle OAuth callback — ASWebAuthenticationSession handles this automatically,
            // but we need to handle deep links from the URL scheme if needed
            _ = url
        }
    }
}

// MARK: - Main Tab View
struct MainTabView: View {
    var body: some View {
        TabView {
            BusinessListView()
                .tabItem {
                    Label("Businesses", systemImage: "building.2")
                }
        }
        .tint(.brand)
        .toolbarBackground(Color.surface, for: .tabBar)
        .toolbarBackground(.visible, for: .tabBar)
    }
}
