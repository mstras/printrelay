import SwiftUI

/// Small views shared by the app and the Share extension.

struct StatusDot: View {
    let state: String
    var online: Bool = true
    var color: Color {
        guard online else { return .gray }
        switch state {
        case "idle", "done": return .green
        case "printing", "queued", "dispatched", "received": return .orange
        case "stopped", "failed": return .red
        default: return .gray
        }
    }
    var body: some View { Circle().fill(color).frame(width: 9, height: 9) }
}

struct PrinterRow: View {
    let printer: PRPrinter
    var selected = false

    var body: some View {
        HStack(spacing: 12) {
            ZStack {
                RoundedRectangle(cornerRadius: 9, style: .continuous).fill(Color.accentColor.opacity(0.12))
                Image(systemName: "printer.fill").foregroundStyle(Color.accentColor)
            }
            .frame(width: 38, height: 38)
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 6) {
                    Text(printer.displayName).font(.body.weight(.semibold)).lineLimit(1)
                    if printer.isDefault {
                        Image(systemName: "star.fill").font(.caption2).foregroundStyle(.yellow)
                    }
                }
                HStack(spacing: 5) {
                    StatusDot(state: printer.state, online: printer.online)
                    Text(printer.statusText).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                }
            }
            Spacer(minLength: 0)
            if selected { Image(systemName: "checkmark.circle.fill").foregroundStyle(Color.accentColor).font(.title3) }
        }
        .opacity(printer.online ? 1 : 0.55)
        .contentShape(Rectangle())
    }
}

struct StatePill: View {
    let job: PRJob
    var tint: Color {
        switch job.state {
        case "done": return .green
        case "failed": return .red
        case "canceled": return .gray
        default: return .orange
        }
    }
    var body: some View {
        Text(job.stateText).font(.caption.weight(.semibold))
            .padding(.horizontal, 8).padding(.vertical, 3)
            .background(tint.opacity(0.15), in: Capsule()).foregroundStyle(tint)
    }
}

/// Printer picker grouped by location (used in the app and the Share sheet).
struct PrinterPickerList: View {
    let printers: [PRPrinter]
    @Binding var selection: String?

    var body: some View {
        ForEach(printers.byLocation, id: \.location.id) { group in
            Section {
                ForEach(group.printers) { p in
                    Button { selection = p.id } label: { PrinterRow(printer: p, selected: selection == p.id) }
                        .buttonStyle(.plain)
                }
            } header: {
                Label(group.location.name, systemImage: "mappin.and.ellipse")
            }
        }
    }
}
