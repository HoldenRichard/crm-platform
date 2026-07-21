import SwiftUI

struct LeadDetailView: View {
    @State private var viewModel: LeadDetailViewModel
    @FocusState private var isComposeFocused: Bool

    init(lead: Lead) {
        _viewModel = State(wrappedValue: LeadDetailViewModel(lead: lead))
    }

    var body: some View {
        ZStack {
            Color.appBackground.ignoresSafeArea()

            VStack(spacing: 0) {
                // Error banner
                if let error = viewModel.error {
                    ErrorBanner(message: error) {
                        viewModel.error = nil
                    }
                    .padding(.top, 8)
                }

                // SMS Thread
                if viewModel.isLoading && viewModel.messages.isEmpty {
                    LoadingView(message: "Loading conversation...")
                } else {
                    SMSThreadView(messages: viewModel.messages)
                }

                Divider()
                    .background(Color.border)

                // Action buttons row
                actionButtonsRow

                Divider()
                    .background(Color.border)

                // Compose bar
                composeBar
            }

            // Timeline overlay
            if viewModel.showTimeline {
                timelineOverlay
            }
        }
        .navigationTitle(viewModel.lead.phone)
        .navigationBarTitleDisplayMode(.inline)
        .toolbarBackground(Color.appBackground, for: .navigationBar)
        .toolbar {
            ToolbarItem(placement: .navigationBarTrailing) {
                HStack(spacing: 10) {
                    StatusChip(state: viewModel.lead.state, compact: true)

                    Button {
                        withAnimation(.spring(duration: 0.3)) {
                            viewModel.showTimeline.toggle()
                        }
                    } label: {
                        Image(systemName: viewModel.showTimeline ? "clock.fill" : "clock")
                            .font(.system(size: 15))
                            .foregroundStyle(viewModel.showTimeline ? .brand : .textSecondary)
                    }
                }
            }
        }
        .task {
            await viewModel.load()
        }
        .refreshable {
            await viewModel.refresh()
        }
    }

    // MARK: - Action Buttons
    private var actionButtonsRow: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ActionButton(
                    title: "Follow-up",
                    icon: "clock.arrow.circlepath",
                    color: .warning,
                    isDisabled: viewModel.lead.state == "FOLLOWUP_PENDING"
                ) {
                    Task { await viewModel.markFollowUp() }
                }

                ActionButton(
                    title: "Complete",
                    icon: "checkmark.circle",
                    color: .success,
                    isDisabled: ["COMPLETED", "DONE"].contains(viewModel.lead.state)
                ) {
                    Task { await viewModel.markComplete() }
                }

                ActionButton(
                    title: "Archive",
                    icon: "archivebox",
                    color: .textSecondary,
                    isDisabled: viewModel.lead.state == "DONE"
                ) {
                    Task { await viewModel.markDone() }
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
        }
        .background(Color.surface)
    }

    // MARK: - Compose Bar
    private var composeBar: some View {
        HStack(spacing: 10) {
            TextField("Send a message...", text: $viewModel.composeText, axis: .vertical)
                .font(.bodyText)
                .foregroundStyle(.textPrimary)
                .tint(.brand)
                .lineLimit(1...5)
                .focused($isComposeFocused)
                .padding(.horizontal, 14)
                .padding(.vertical, 10)
                .background(Color.surfaceElevated)
                .clipShape(RoundedRectangle(cornerRadius: 20))
                .overlay(
                    RoundedRectangle(cornerRadius: 20)
                        .stroke(isComposeFocused ? Color.brand.opacity(0.5) : Color.border, lineWidth: 0.5)
                )
                .disabled(viewModel.lead.unsubscribed || viewModel.isSending)

            Button {
                Task {
                    await viewModel.sendMessage()
                    isComposeFocused = false
                }
            } label: {
                ZStack {
                    if viewModel.isSending {
                        ProgressView()
                            .tint(.white)
                            .scaleEffect(0.8)
                    } else {
                        Image(systemName: "arrow.up")
                            .font(.system(size: 15, weight: .semibold))
                            .foregroundStyle(.white)
                    }
                }
                .frame(width: 36, height: 36)
                .background(
                    canSend ? Color.brand : Color.textMuted.opacity(0.3)
                )
                .clipShape(Circle())
            }
            .disabled(!canSend)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
        .background(Color.surface)
        .overlay(alignment: .top) {
            if viewModel.lead.unsubscribed {
                unsubscribedBanner
            }
        }
    }

    private var canSend: Bool {
        !viewModel.composeText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            && !viewModel.isSending
            && !viewModel.lead.unsubscribed
    }

    private var unsubscribedBanner: some View {
        Text("This lead has unsubscribed from SMS")
            .font(.caption1)
            .foregroundStyle(.destructive)
            .padding(.horizontal, 16)
            .padding(.vertical, 6)
            .background(Color.destructive.opacity(0.1))
            .clipShape(Capsule())
            .offset(y: -28)
    }

    // MARK: - Timeline Overlay
    private var timelineOverlay: some View {
        VStack(spacing: 0) {
            HStack {
                Text("Timeline")
                    .font(.bodyText)
                    .fontWeight(.semibold)
                    .foregroundStyle(.textPrimary)
                Spacer()
                Button {
                    withAnimation(.spring(duration: 0.3)) {
                        viewModel.showTimeline = false
                    }
                } label: {
                    Image(systemName: "xmark.circle.fill")
                        .font(.system(size: 22))
                        .foregroundStyle(.textSecondary)
                }
            }
            .padding(.horizontal, 20)
            .padding(.top, 20)
            .padding(.bottom, 12)

            if viewModel.timeline.isEmpty {
                Text("No timeline events")
                    .font(.footnoteText)
                    .foregroundStyle(.textMuted)
                    .padding()
            } else {
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 0) {
                        ForEach(viewModel.timeline) { event in
                            TimelineEventRow(event: event)
                        }
                    }
                    .padding(.horizontal, 20)
                    .padding(.bottom, 20)
                }
            }
        }
        .background(Color.surface)
        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 20, style: .continuous)
                .stroke(Color.border, lineWidth: 0.5)
        )
        .shadow(color: .black.opacity(0.4), radius: 20, x: 0, y: 4)
        .padding(.horizontal, 12)
        .padding(.bottom, 12)
        .frame(maxHeight: 360)
        .transition(.move(edge: .bottom).combined(with: .opacity))
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
    }
}

// MARK: - Action Button
private struct ActionButton: View {
    let title: String
    let icon: String
    let color: Color
    var isDisabled: Bool = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 5) {
                Image(systemName: icon)
                    .font(.system(size: 12))
                Text(title)
                    .font(.system(size: 13, weight: .medium))
            }
            .foregroundStyle(isDisabled ? .textMuted : color)
            .padding(.horizontal, 12)
            .padding(.vertical, 8)
            .background((isDisabled ? Color.textMuted : color).opacity(0.1))
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .overlay(
                RoundedRectangle(cornerRadius: 8)
                    .stroke((isDisabled ? Color.textMuted : color).opacity(0.2), lineWidth: 0.5)
            )
        }
        .disabled(isDisabled)
    }
}

// MARK: - Timeline Event Row
private struct TimelineEventRow: View {
    let event: TimelineEvent

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            VStack(spacing: 0) {
                Circle()
                    .fill(Color.brand.opacity(0.5))
                    .frame(width: 8, height: 8)
                    .padding(.top, 4)
                Rectangle()
                    .fill(Color.border)
                    .frame(width: 1)
                    .frame(maxHeight: .infinity)
            }

            VStack(alignment: .leading, spacing: 4) {
                Text(event.eventType.replacingOccurrences(of: "_", with: " ").capitalized)
                    .font(.footnoteText)
                    .fontWeight(.medium)
                    .foregroundStyle(.textPrimary)

                if let note = event.note {
                    Text(note)
                        .font(.caption1)
                        .foregroundStyle(.textSecondary)
                }

                Text(event.createdAt.formattedTime)
                    .font(.caption2)
                    .foregroundStyle(.textMuted)
            }
            .padding(.bottom, 16)
        }
    }
}

#Preview {
    NavigationStack {
        LeadDetailView(lead: Lead(
            id: UUID(),
            phone: "+15551234567",
            name: "John Smith",
            source: "missed_call",
            state: "FOLLOWUP_PENDING",
            unsubscribed: false,
            lastTouchAt: Date().addingTimeInterval(-7200),
            createdAt: Date().addingTimeInterval(-86400)
        ))
    }
}
