import SwiftUI

struct SMSThreadView: View {
    let messages: [SMSMessage]

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(spacing: 12) {
                    if messages.isEmpty {
                        emptyThreadState
                    } else {
                        ForEach(messages) { message in
                            MessageBubble(message: message)
                                .id(message.id)
                        }
                    }
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
            }
            .onChange(of: messages.count) { _, _ in
                if let last = messages.last {
                    withAnimation(.easeOut(duration: 0.3)) {
                        proxy.scrollTo(last.id, anchor: .bottom)
                    }
                }
            }
            .onAppear {
                if let last = messages.last {
                    proxy.scrollTo(last.id, anchor: .bottom)
                }
            }
        }
    }

    private var emptyThreadState: some View {
        VStack(spacing: 12) {
            Image(systemName: "message.badge")
                .font(.system(size: 36))
                .foregroundStyle(.textMuted)
                .padding(.top, 40)
            Text("No messages yet")
                .font(.bodyText)
                .foregroundStyle(.textSecondary)
            Text("Send a message below to start the conversation.")
                .font(.caption1)
                .foregroundStyle(.textMuted)
                .multilineTextAlignment(.center)
        }
        .frame(maxWidth: .infinity)
        .padding(.bottom, 24)
    }
}

// MARK: - Message Bubble
struct MessageBubble: View {
    let message: SMSMessage

    var body: some View {
        VStack(alignment: message.isOutbound ? .trailing : .leading, spacing: 4) {
            // Purpose + timestamp header
            HStack(spacing: 6) {
                if message.isOutbound {
                    Spacer()
                }

                Text(message.purposeDisplayName)
                    .font(.caption2)
                    .foregroundStyle(.textMuted)

                Text("·")
                    .font(.caption2)
                    .foregroundStyle(.textMuted)

                Text(message.timestamp.formattedTime)
                    .font(.caption2)
                    .foregroundStyle(.textMuted)

                if message.isInbound {
                    Spacer()
                }
            }

            // Bubble
            HStack {
                if message.isOutbound { Spacer(minLength: 60) }

                Text(message.body)
                    .font(.footnoteText)
                    .foregroundStyle(.textPrimary)
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                    .background(
                        message.isOutbound
                            ? Color.brand.opacity(0.2)
                            : Color.white.opacity(0.06)
                    )
                    .clipShape(
                        BubbleShape(isOutbound: message.isOutbound)
                    )
                    .overlay(
                        BubbleShape(isOutbound: message.isOutbound)
                            .stroke(
                                message.isOutbound
                                    ? Color.brand.opacity(0.3)
                                    : Color.border,
                                lineWidth: 0.5
                            )
                    )

                if message.isInbound { Spacer(minLength: 60) }
            }

            // Status indicator (outbound only)
            if message.isOutbound {
                HStack {
                    Spacer()
                    HStack(spacing: 4) {
                        Circle()
                            .fill(statusColor)
                            .frame(width: 5, height: 5)
                        Text(message.status.uppercased())
                            .font(.system(size: 10, weight: .medium))
                            .foregroundStyle(statusColor)
                    }
                }
            }
        }
    }

    private var statusColor: Color {
        switch message.status.lowercased() {
        case "delivered", "sent": return .success
        case "failed", "undelivered": return .destructive
        default: return .textMuted
        }
    }
}

// MARK: - Bubble Shape
struct BubbleShape: Shape {
    let isOutbound: Bool
    let cornerRadius: CGFloat = 16
    let tailRadius: CGFloat = 4

    func path(in rect: CGRect) -> Path {
        var path = Path()

        if isOutbound {
            // Outbound: rounded corners, flat bottom-right
            path.addRoundedRect(
                in: rect,
                cornerRadii: RectangleCornerRadii(
                    topLeading: cornerRadius,
                    bottomLeading: cornerRadius,
                    bottomTrailing: tailRadius,
                    topTrailing: cornerRadius
                )
            )
        } else {
            // Inbound: rounded corners, flat bottom-left
            path.addRoundedRect(
                in: rect,
                cornerRadii: RectangleCornerRadii(
                    topLeading: cornerRadius,
                    bottomLeading: tailRadius,
                    bottomTrailing: cornerRadius,
                    topTrailing: cornerRadius
                )
            )
        }

        return path
    }
}

// MARK: - Date Formatting
extension Date {
    var formattedTime: String {
        let formatter = DateFormatter()
        let calendar = Calendar.current
        if calendar.isDateInToday(self) {
            formatter.dateFormat = "h:mm a"
        } else if calendar.isDateInYesterday(self) {
            formatter.dateFormat = "'Yesterday' h:mm a"
        } else {
            formatter.dateFormat = "MMM d, h:mm a"
        }
        return formatter.string(from: self)
    }
}

#Preview {
    let now = Date()
    let messages = [
        SMSMessage(
            id: "1",
            direction: "outbound",
            body: "Hi! We received your inquiry and will be in touch shortly.",
            purpose: "ACK",
            status: "delivered",
            timestamp: now.addingTimeInterval(-3600)
        ),
        SMSMessage(
            id: "2",
            direction: "inbound",
            body: "Sounds great, thanks!",
            purpose: "REPLY",
            status: "received",
            timestamp: now.addingTimeInterval(-3500)
        ),
        SMSMessage(
            id: "3",
            direction: "outbound",
            body: "Just following up — are you still interested in our services?",
            purpose: "FOLLOWUP_1",
            status: "sent",
            timestamp: now.addingTimeInterval(-600)
        )
    ]

    SMSThreadView(messages: messages)
        .background(Color.appBackground)
}
