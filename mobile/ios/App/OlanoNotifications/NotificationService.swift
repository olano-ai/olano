import Intents
import UIKit
import UserNotifications

/// Puts the agent's picture on a notification before iOS shows it.
///
/// The deployment names the agent (`sender`), a path to its picture (`avatar`)
/// and the reason (the subtitle) in the push (olano/push/events.py); the relay
/// marks it mutable, so iOS hands it here first. The picture is fetched from
/// the person's own deployment with the session the app shares with its
/// extensions (`SharedSession`): it never passes through Apple or Olano Cloud.
///
/// iOS draws a picture in place of the app's icon only for a "communication
/// notification": one whose content was updated from an `INSendMessageIntent`.
/// That style puts the sender's name in the title and shows no subtitle, so the
/// reason becomes the first line of the text. Whatever fails, the notification
/// is shown as it arrived.
final class NotificationService: UNNotificationServiceExtension {
    private var deliver: ((UNNotificationContent) -> Void)?
    private var original: UNNotificationContent?
    private var work: Task<Void, Never>?
    private let lock = NSLock()

    override func didReceive(
        _ request: UNNotificationRequest,
        withContentHandler contentHandler: @escaping (UNNotificationContent) -> Void
    ) {
        let content = request.content
        deliver = contentHandler
        original = content
        let info = content.userInfo
        guard let sender = info["sender"] as? String, !sender.isEmpty else {
            finish(content)
            return
        }
        let agent = info["agent"] as? String ?? sender
        work = Task {
            let picture = await Self.picture(info) ?? Self.initial(of: sender, seed: agent)
            self.finish(Self.from(sender, agent: agent, picture: picture, content: content))
        }
    }

    /// About 30 seconds are up (a slow deployment): show it without the picture.
    override func serviceExtensionTimeWillExpire() {
        work?.cancel()
        if let original { finish(original) }
    }

    /// Hands the content over once, whichever of the two callers is first.
    private func finish(_ content: UNNotificationContent) {
        lock.lock()
        let handler = deliver
        deliver = nil
        lock.unlock()
        handler?(content)
    }

    private static func from(_ sender: String, agent: String, picture: Data?, content: UNNotificationContent) -> UNNotificationContent {
        guard let edited = content.mutableCopy() as? UNMutableNotificationContent else { return content }
        if !content.subtitle.isEmpty {
            edited.body = content.body.isEmpty ? content.subtitle : "\(content.subtitle)\n\(content.body)"
            edited.subtitle = ""
        }
        let person = INPerson(
            personHandle: INPersonHandle(value: agent, type: .unknown),
            nameComponents: nil,
            displayName: sender,
            image: picture.map { INImage(imageData: $0) },
            contactIdentifier: nil,
            customIdentifier: agent
        )
        let intent = INSendMessageIntent(
            recipients: nil,
            outgoingMessageType: .outgoingMessageText,
            content: edited.body,
            speakableGroupName: nil,
            conversationIdentifier: content.threadIdentifier.isEmpty ? agent : content.threadIdentifier,
            serviceName: nil,
            sender: person,
            attachments: nil
        )
        // Not donated: a donation would offer the agent as a contact to share
        // with and to let through a Focus, which nobody asked for.
        return (try? edited.updating(from: intent)) ?? content
    }

    // MARK: the picture

    private static func picture(_ info: [AnyHashable: Any]) async -> Data? {
        // The path is joined to the deployment's address and sent its cookie,
        // so only the avatar route is accepted, and only from the deployment
        // this phone is signed in to.
        guard let path = info["avatar"] as? String, path.hasPrefix("/api/agents/"),
              isOurs(info["host"] as? String),
              var request = SharedSession.request(path, timeout: 8) else { return nil }
        // The address changes with the picture, so a kept copy is never stale.
        request.cachePolicy = .returnCacheDataElseLoad
        guard let (data, response) = try? await URLSession.shared.data(for: request),
              (response as? HTTPURLResponse)?.statusCode == 200,
              let image = UIImage(data: data) else { return nil }
        // The deployment serves WebP, which the notification does not draw.
        return image.pngData()
    }

    private static func isOurs(_ host: String?) -> Bool {
        guard let host, !host.isEmpty else { return true }
        guard let origin = SharedSession.origin, let ours = URL(string: origin)?.host else { return false }
        return ours.lowercased() == host.lowercased()
    }

    /// An agent without a picture gets its initial on a colour of its own, the
    /// one the widgets draw it in (OlanoWidgets/Theme.swift).
    private static func initial(of name: String, seed: String) -> Data? {
        var hash: UInt32 = 2166136261
        for byte in seed.utf8 {
            hash ^= UInt32(byte)
            hash = hash &* 16777619
        }
        let colour = UIColor(hue: CGFloat(hash % 360) / 360, saturation: 0.55, brightness: 0.78, alpha: 1)
        let size = CGSize(width: 160, height: 160)
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        return UIGraphicsImageRenderer(size: size, format: format).pngData { context in
            colour.setFill()
            context.fill(CGRect(origin: .zero, size: size))
            let text = String(name.prefix(1)).uppercased() as NSString
            let style: [NSAttributedString.Key: Any] = [
                .font: UIFont.systemFont(ofSize: 80, weight: .semibold),
                .foregroundColor: UIColor.white,
            ]
            let box = text.size(withAttributes: style)
            text.draw(at: CGPoint(x: (size.width - box.width) / 2, y: (size.height - box.height) / 2), withAttributes: style)
        }
    }
}
