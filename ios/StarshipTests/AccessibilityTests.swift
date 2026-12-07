import Testing
@testable import Starship

/// Catch-up E (D44): Reduce Motion.
struct AccessibilityTests {
    @Test func normalSwipeFollowsTheFlick() {
        #expect(Theme.Motion.landing(from: 2, translation: -100, predicted: -420, step: 200, reduced: false) == 4)
        #expect(Theme.Motion.landing(from: 2, translation: 60, predicted: 90, step: 200, reduced: false) == 2)
    }

    @Test func reducedSwipeMovesExactlyOneRoom() {
        #expect(Theme.Motion.landing(from: 2, translation: -100, predicted: -900, step: 200, reduced: true) == 3)
        #expect(Theme.Motion.landing(from: 2, translation: 100, predicted: 900, step: 200, reduced: true) == 1)
        // A tiny nudge stays put.
        #expect(Theme.Motion.landing(from: 2, translation: -10, predicted: -400, step: 200, reduced: true) == 2)
    }

    @Test func reducedMotionDoesNotSpin() {
        #expect(Theme.Motion.turn(reduced: true) == nil)
        #expect(Theme.Motion.turn(reduced: false) != nil)
    }
}
