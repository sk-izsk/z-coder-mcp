import XCTest

/// Opt-in integration test. Requires the local bridge and the two enrolled desktop TEST chats.
/// Open the private connection link in this simulator before running. Never target a work chat.
final class LiveBridgeTests: XCTestCase {
    @MainActor func testCompactConversationLayout() throws {
        continueAfterFailure=false
        let environment=ProcessInfo.processInfo.environment
        let link=try XCTUnwrap(environment["ZCODER_TEST_LINK"] ?? environment["TEST_RUNNER_ZCODER_TEST_LINK"])
        let app=XCUIApplication()
        app.launchEnvironment["ZCODER_UI_TEST_CONNECTION"]=link
        app.terminate();app.launch()
        let computer=app.descendants(matching:.any).matching(identifier:"connectedComputer").firstMatch
        XCTAssertTrue(computer.waitForExistence(timeout:25));computer.tap()
        let chat=app.staticTexts["chat-claude"]
        XCTAssertTrue(chat.waitForExistence(timeout:10));chat.tap()
        let composer=app.descendants(matching:.any).matching(identifier:"messageComposer").firstMatch
        XCTAssertTrue(composer.waitForExistence(timeout:15));composer.tap();composer.typeText("Phone layout check")
        let attachment=XCTAttachment(screenshot:app.screenshot());attachment.name="compact-conversation-draft";attachment.lifetime = .keepAlways;add(attachment)
        // Deliberately leave this as a draft: layout checks do not dispatch a message.
    }

    @MainActor func testOriginalDesktopChatsFromNativeComposer() throws {
        continueAfterFailure=false
        let app=XCUIApplication()
        let environment=ProcessInfo.processInfo.environment
        let link=try XCTUnwrap(environment["ZCODER_TEST_LINK"] ?? environment["TEST_RUNNER_ZCODER_TEST_LINK"],"Provide the test connection through the test-runner environment.")
        app.launchEnvironment["ZCODER_UI_TEST_CONNECTION"]=link
        addUIInterruptionMonitor(withDescription:"Local network") {alert in
            if alert.buttons["Open"].exists && alert.buttons["Cancel"].exists {alert.buttons["Cancel"].tap();return true}
            if alert.buttons["Allow"].exists {alert.buttons["Allow"].tap();return true}
            return false
        }
        for provider in ["claude","codex"] {
            app.terminate();app.launch()
            let computer=app.descendants(matching:.any).matching(identifier:"connectedComputer").firstMatch
            XCTAssertTrue(computer.waitForExistence(timeout:25),"Open the private connection link in the test simulator first.")
            computer.tap()
            let chat=app.staticTexts["chat-\(provider)"]
            XCTAssertTrue(chat.waitForExistence(timeout:10));chat.tap()
            let composer=app.descendants(matching:.any).matching(identifier:"messageComposer").firstMatch
            XCTAssertTrue(composer.waitForExistence(timeout:15))
            let marker="NATIVE_IPAD_\(provider.uppercased())_\(UUID().uuidString.prefix(8))"
            composer.tap();composer.typeText("Reply exactly \(marker). Do not run tools or modify files.")
            app.buttons["sendMessage"].tap()
            XCTAssertTrue(app.staticTexts[marker].waitForExistence(timeout:75),"The exact assistant reply must return from the original desktop conversation.")
            let attachment=XCTAttachment(screenshot:app.screenshot());attachment.name="native-\(provider)-roundtrip";attachment.lifetime = .keepAlways;add(attachment)
        }
    }
}
