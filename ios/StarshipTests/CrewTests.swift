import Foundation
import Testing
@testable import Starship

struct CrewTests {
    @Test func chatPageDecodesMessagesAndAProposal() throws {
        let json = #"""
        {"messages":[
          {"id":1,"role":"user","speaker":"You","content":"Push Bravado back?","kind":"chat","created_at":"2026-12-06T01:00:00+00:00","approval":null},
          {"id":2,"role":"assistant","speaker":"Eleanor","content":"Here's the change.","kind":"chat","created_at":"2026-12-06T01:00:05+00:00",
           "approval":{"tool":"update_project","title":"Change Bravado Score","lines":["Date → Sun 20 Dec"],"status":"pending","pending":true}}],
         "has_more":true}
        """#
        let page = try APIClient.decoder.decode(ChatPage.self, from: Data(json.utf8))
        #expect(page.hasMore)
        #expect(page.messages.first?.isMine == true)
        #expect(page.messages.last?.approval?.pending == true)
        #expect(page.messages.last?.approval?.lines == ["Date → Sun 20 Dec"])
    }

    @Test func chatRoutesRoundTrip() {
        #expect(ChatRoute.key(from: ChatRoute.value(for: "main")) == "main")
        #expect(ChatRoute.key(from: ChatRoute.value(for: "3")) == "3")
        #expect(ChatRoute.key(from: "studio") == nil)
        #expect(ChatRoute.key(from: ChatRoute.list) == nil)
    }

    @Test func sendBodyUsesSnakeCaseForTheServer() throws {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        let text = String(decoding: try encoder.encode(ChatSend(content: "Hi", clientId: "c-1")), as: UTF8.self)
        #expect(text.contains("\"client_id\":\"c-1\""))
    }

    @Test func roomNoteIsOptionalSoOldCachesStillOpen() throws {
        let note = try APIClient.decoder.decode(RoomNote.self, from: Data(#"{"text":"Score V1 first.","at":"2026-12-06T01:00:00+00:00"}"#.utf8))
        #expect(note.text == "Score V1 first." && note.at != nil)
    }
}
