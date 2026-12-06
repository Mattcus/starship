import SwiftUI
import UIKit

/// Clothes photos on the phone. A photo taken here is kept under its piece's client id until the ship has it,
/// so a piece added offline shows its photo straight away. Photos from the ship are kept for good: a stored photo
/// never changes (a new photo gets a new name), so the cached copy is always right.
@MainActor
enum WardrobePhotos {
    private static let memory = NSCache<NSString, UIImage>()

    private static func folder(_ name: String) -> URL {
        let base = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].appending(path: name, directoryHint: .isDirectory)
        try? FileManager.default.createDirectory(at: base, withIntermediateDirectories: true)
        return base
    }

    private static func localURL(_ clientId: String) -> URL { folder("wardrobe-local").appending(path: "\(clientId).jpg") }
    private static func remoteURL(_ path: String) -> URL { folder("wardrobe").appending(path: (path as NSString).lastPathComponent) }

    /// Keep a just-picked photo for a piece that may not have reached the ship yet.
    static func keepLocal(_ data: Data, clientId: String) {
        try? data.write(to: localURL(clientId), options: .atomic)
        memory.removeObject(forKey: clientId as NSString)
    }

    static func cached(path: String?, clientId: String?) -> UIImage? {
        if let path, let image = image(at: remoteURL(path), key: path) { return image }
        if let clientId, !clientId.isEmpty, let image = image(at: localURL(clientId), key: clientId) { return image }
        return nil
    }

    static func load(path: String, using app: AppModel) async -> UIImage? {
        if let image = image(at: remoteURL(path), key: path) { return image }
        guard let data = try? await app.fetch(path), let image = UIImage(data: data) else { return nil }
        try? data.write(to: remoteURL(path), options: .atomic)
        memory.setObject(image, forKey: path as NSString)
        return image
    }

    private static func image(at url: URL, key: String) -> UIImage? {
        if let image = memory.object(forKey: key as NSString) { return image }
        guard let data = try? Data(contentsOf: url), let image = UIImage(data: data) else { return nil }
        memory.setObject(image, forKey: key as NSString)
        return image
    }

    /// Shrink a photo for the ship: the longest side at most 1200 points, as a JPEG. Keeps uploads small and quick.
    nonisolated static func shrink(_ data: Data, longest: CGFloat = 1200) -> Data? {
        guard let image = UIImage(data: data) else { return nil }
        let scale = min(1, longest / max(image.size.width, image.size.height))
        let size = CGSize(width: (image.size.width * scale).rounded(), height: (image.size.height * scale).rounded())
        let format = UIGraphicsImageRendererFormat.default()
        format.scale = 1
        let resized = UIGraphicsImageRenderer(size: size, format: format).image { _ in image.draw(in: CGRect(origin: .zero, size: size)) }
        return resized.jpegData(compressionQuality: 0.72)
    }
}

/// A piece's photo, filling its frame: the local copy or the cached one straight away, then from the ship.
struct WardrobePhotoView: View {
    @Environment(AppModel.self) private var app
    let path: String?
    let clientId: String?
    var layer = ""
    @State private var image: UIImage?

    var body: some View {
        ZStack {
            Theme.Palette.surfaceRaised
            if let image = image ?? WardrobePhotos.cached(path: path, clientId: clientId) {
                Image(uiImage: image).resizable().scaledToFill()
            } else {
                Image(systemName: Wardrobe.layerSymbols[layer] ?? "hanger")
                    .font(.system(size: 34, weight: .semibold))
                    .foregroundStyle(Theme.Palette.textFaint)
            }
        }
        .clipped()
        .accessibilityHidden(true)
        .task(id: path) {
            guard let path, WardrobePhotos.cached(path: path, clientId: nil) == nil else { return }
            image = await WardrobePhotos.load(path: path, using: app)
        }
    }
}
