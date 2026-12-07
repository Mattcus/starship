import SwiftUI

/// Decorations unlocked in the trophy room (Phase 5 slice I), drawn into a room's diorama in one of two spots:
/// front left, and back right (clear of the crew member, who stands front right).
nonisolated enum Decor {
    static let spots: [(u: CGFloat, t: CGFloat)] = [(0.08, 0.62), (0.9, 0.16)]

    static func draw(_ pieces: [RoomDecor], in sketch: Sketch) {
        // Rugs lie flat, so they go down first
        for piece in pieces.sorted(by: { ($0.key == "rug" ? 0 : 1, $0.spot) < ($1.key == "rug" ? 0 : 1, $1.spot) }) {
            let spot = spots[min(max(piece.spot, 0), spots.count - 1)]
            draw(piece.key, u: spot.u, t: spot.t, in: sketch)
        }
    }

    static func draw(_ key: String, u: CGFloat, t: CGFloat, in k: Sketch) {
        let s = k.scale(t), w = k.size.width, h = k.size.height
        let x = k.floorX(u, t), floor = k.floorY(t)
        switch key {
        case "plant":
            k.plant(u: u, t: t, height: 0.2)
        case "lamp":
            k.oval(CGRect(x: x - w * 0.04 * s, y: floor - h * 0.01 * s, width: w * 0.08 * s, height: h * 0.02 * s), Theme.Palette.furnitureShade)
            k.line([CGPoint(x: x, y: floor), CGPoint(x: x, y: floor - h * 0.26 * s)], Theme.Palette.metal, 2)
            let shade = CGRect(x: x - w * 0.05 * s, y: floor - h * 0.32 * s, width: w * 0.1 * s, height: h * 0.07 * s)
            k.context.fill(Path(ellipseIn: shade.insetBy(dx: -shade.width * 0.8, dy: -shade.height * 0.8)),
                           with: .color(k.accent.opacity(0.16 * k.glow)))
            k.fill([CGPoint(x: shade.minX + shade.width * 0.2, y: shade.minY), CGPoint(x: shade.maxX - shade.width * 0.2, y: shade.minY),
                    CGPoint(x: shade.maxX, y: shade.maxY), CGPoint(x: shade.minX, y: shade.maxY)], Theme.Palette.furnitureTop)
            k.line([CGPoint(x: shade.minX + 2, y: shade.maxY), CGPoint(x: shade.maxX - 2, y: shade.maxY)], k.accent.opacity(0.9 * k.glow), 2)
        case "rug":
            let rx = w * 0.2 * s, ry = h * 0.05 * s
            let rug = CGRect(x: x - rx, y: floor - ry, width: rx * 2, height: ry * 2)
            k.oval(rug, k.accent.opacity(0.28))
            k.ring(rug.insetBy(dx: rx * 0.18, dy: ry * 0.18), Theme.Palette.textPrimary.opacity(0.18), 1.5)
        case "trophy":
            let stand = k.box(u0: u - 0.04, u1: u + 0.04, t: t, height: 0.1, body: Theme.Palette.furnitureShade, top: Theme.Palette.furniture)
            let cup = CGRect(x: stand.midX - stand.width * 0.32, y: stand.minY - stand.width * 0.75, width: stand.width * 0.64, height: stand.width * 0.5)
            k.fill([CGPoint(x: cup.minX, y: cup.minY), CGPoint(x: cup.maxX, y: cup.minY),
                    CGPoint(x: cup.midX + cup.width * 0.18, y: cup.maxY), CGPoint(x: cup.midX - cup.width * 0.18, y: cup.maxY)], Theme.Palette.gold)
            k.ring(CGRect(x: cup.minX - cup.width * 0.2, y: cup.minY + 1, width: cup.width * 0.3, height: cup.height * 0.5), Theme.Palette.gold, 1.5)
            k.ring(CGRect(x: cup.maxX - cup.width * 0.1, y: cup.minY + 1, width: cup.width * 0.3, height: cup.height * 0.5), Theme.Palette.gold, 1.5)
            k.rounded(CGRect(x: cup.midX - cup.width * 0.06, y: cup.maxY, width: cup.width * 0.12, height: stand.minY - cup.maxY), 1, Theme.Palette.gold)
        case "globe":
            let stand = k.box(u0: u - 0.03, u1: u + 0.03, t: t, height: 0.04, body: Theme.Palette.furnitureShade, top: Theme.Palette.furniture)
            let d = w * 0.09 * s
            let ball = CGRect(x: stand.midX - d / 2, y: stand.minY - d * 1.15, width: d, height: d)
            k.line([CGPoint(x: stand.midX, y: stand.minY), CGPoint(x: stand.midX, y: ball.maxY)], Theme.Palette.metal, 2)
            k.oval(ball, Theme.Palette.water)
            k.oval(CGRect(x: ball.minX + d * 0.22, y: ball.minY + d * 0.2, width: d * 0.32, height: d * 0.38), Theme.Palette.leaf)
            k.oval(CGRect(x: ball.minX + d * 0.58, y: ball.minY + d * 0.55, width: d * 0.22, height: d * 0.2), Theme.Palette.leaf)
            k.ring(ball.insetBy(dx: -2, dy: -2), Theme.Palette.metal, 1.5)
        case "beanbag":
            let bag = CGRect(x: x - w * 0.08 * s, y: floor - h * 0.08 * s, width: w * 0.16 * s, height: h * 0.085 * s)
            k.shadow(under: bag)
            k.context.fill(Path(roundedRect: bag, cornerRadius: bag.height * 0.48), with: .color(k.accent.opacity(0.75)))
            k.oval(CGRect(x: bag.minX + bag.width * 0.2, y: bag.minY + bag.height * 0.12, width: bag.width * 0.6, height: bag.height * 0.4),
                   Theme.Palette.textPrimary.opacity(0.12))
        case "tank":
            let cabinet = k.box(u0: u - 0.07, u1: u + 0.07, t: t, height: 0.07, body: Theme.Palette.furnitureShade, top: Theme.Palette.furniture)
            let tank = CGRect(x: cabinet.minX + 2, y: cabinet.minY - cabinet.width * 0.6, width: cabinet.width - 4, height: cabinet.width * 0.6)
            k.rounded(tank, 2, Theme.Palette.water.opacity(0.55))
            k.rounded(CGRect(x: tank.minX, y: tank.maxY - tank.height * 0.18, width: tank.width, height: tank.height * 0.18), 1,
                      Theme.Palette.furnitureTop.opacity(0.6))
            for (fx, fy) in [(0.3, 0.35), (0.65, 0.55)] as [(CGFloat, CGFloat)] {
                let fish = CGRect(x: tank.minX + tank.width * fx, y: tank.minY + tank.height * fy, width: tank.width * 0.16, height: tank.height * 0.14)
                k.oval(fish, Theme.Palette.fish)
                k.fill([CGPoint(x: fish.maxX - 1, y: fish.midY), CGPoint(x: fish.maxX + fish.width * 0.35, y: fish.minY),
                        CGPoint(x: fish.maxX + fish.width * 0.35, y: fish.maxY)], Theme.Palette.fish)
            }
            k.context.stroke(Path(roundedRect: tank, cornerRadius: 2), with: .color(Theme.Palette.textPrimary.opacity(0.35)), lineWidth: 1)
        case "neon":
            let pole = k.box(u0: u - 0.01, u1: u + 0.01, t: t, height: 0.14, body: Theme.Palette.metal, top: Theme.Palette.metal)
            let sign = CGRect(x: pole.midX - w * 0.07 * s, y: pole.minY - h * 0.07 * s, width: w * 0.14 * s, height: h * 0.07 * s)
            k.rounded(sign, 4, Theme.Palette.hullShade)
            k.context.stroke(Path(roundedRect: sign.insetBy(dx: 3, dy: 3), cornerRadius: 3), with: .color(k.accent.opacity(0.95 * max(k.glow, 0.5))), lineWidth: 2)
            k.context.fill(Path(ellipseIn: sign.insetBy(dx: -sign.width * 0.3, dy: -sign.height * 0.6)), with: .color(k.accent.opacity(0.1 * k.glow)))
            let star = CGRect(x: sign.midX - sign.height * 0.2, y: sign.midY - sign.height * 0.2, width: sign.height * 0.4, height: sign.height * 0.4)
            k.oval(star, k.accent.opacity(0.95 * max(k.glow, 0.5)))
        default:
            break
        }
    }
}
