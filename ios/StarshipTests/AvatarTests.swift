import Foundation
import Testing
@testable import Starship

struct AvatarTests {
    @Test func aDefaultLookIsFullAndSteadyForEachCrewMember() {
        let first = AvatarSpec().resolved(seed: 2)
        #expect(first == AvatarSpec().resolved(seed: 2))
        for part in AvatarPart.allCases {
            #expect(part.keys.contains(first[part] ?? ""), "\(part) should be a known option")
        }
        let others = (3...12).map { AvatarSpec().resolved(seed: $0) }
        #expect(others.contains { $0 != first })  // not everyone looks the same
        #expect(Set((1...3).map { AvatarSpec().resolved(seed: $0).collarColor }).count > 1)  // neighbours differ
    }

    @Test func chosenPartsStayAndUnknownOnesAreFilledIn() {
        var spec = AvatarSpec()
        spec.hair = "afro"
        spec.eyewear = "jetpack"  // an option from a newer version
        let look = spec.resolved(seed: 1)
        #expect(look.hair == "afro")
        #expect(AvatarPart.eyewear.keys.contains(look.eyewear ?? ""))
    }

    @Test func decodingFromTheShipIsTolerant() throws {
        let json = ##"{"id":1,"name":"Clara","role":"Studio lead","seat":"lead","color":"#E7B43C","avatar_spec":{"hair_color":"pink","hair":3}}"##
        let crew = try APIClient.decoder.decode(CrewInfo.self, from: Data(json.utf8))
        #expect(crew.avatarSpec?.hairColor == "pink")
        #expect(crew.avatarSpec?.hair == nil)
        let bare = try APIClient.decoder.decode(CrewInfo.self, from: Data(#"{"id":2,"name":"Maya","role":"Scout"}"#.utf8))
        #expect(bare.avatarSpec == nil)
    }

    @Test func randomLooksUseOnlyKnownOptions() {
        var generator = SeededGenerator(seed: 42)
        for _ in 0..<50 {
            let look = AvatarSpec.random(using: &generator)
            #expect(AvatarPart.allCases.allSatisfy { $0.keys.contains(look[$0] ?? "") })
        }
        #expect(LookRoute.id(from: LookRoute.value(3)) == 3)
        #expect(LookRoute.id(from: "chat:3") == nil)
    }
}
