import XCTest

/// Opt-in integration test. Requires the local bridge and the two enrolled desktop TEST chats.
/// Open the private connection link in this simulator before running. Never target a work chat.
final class LiveBridgeTests: XCTestCase {
    /// Tabs are found by their icon, because the invisible shortcut buttons share their names.
    @MainActor private func tab(_ icon:String,in app:XCUIApplication) {app.buttons[icon].firstMatch.tap()}

    @MainActor func testKeyboardShortcuts() throws {
        continueAfterFailure=false
        try XCTSkipUnless(UIDevice.current.userInterfaceIdiom == .pad)
        let environment=ProcessInfo.processInfo.environment
        let link=try XCTUnwrap(environment["ZCODER_TEST_LINK"] ?? environment["TEST_RUNNER_ZCODER_TEST_LINK"])
        let app=XCUIApplication();app.launchEnvironment["ZCODER_UI_TEST_CONNECTION"]=link
        app.terminate();app.launch()
        XCTAssertTrue(app.staticTexts["Where to ask you"].waitForExistence(timeout:25))
        app.typeKey("4",modifierFlags:.command);XCTAssertTrue(app.buttons["addComputer"].waitForExistence(timeout:5))
        app.typeKey("3",modifierFlags:.command);XCTAssertTrue(app.navigationBars["Usage"].waitForExistence(timeout:5))
        app.typeKey("2",modifierFlags:.command);let search=app.searchFields.firstMatch;XCTAssertTrue(search.waitForExistence(timeout:5))
        app.typeKey("f",modifierFlags:.command);app.typeText("zq");XCTAssertEqual(search.value as? String,"zq")
        app.typeKey("1",modifierFlags:.command);XCTAssertTrue(app.staticTexts["Where to ask you"].waitForExistence(timeout:5))
    }

    @MainActor func testLatestMessagesOnOpening() throws {
        continueAfterFailure=false
        let environment=ProcessInfo.processInfo.environment
        let link=try XCTUnwrap(environment["TEST_RUNNER_ZCODER_TEST_LINK"] ?? environment["ZCODER_TEST_LINK"])
        let sid=try XCTUnwrap(environment["TEST_RUNNER_ZCODER_TEST_CODEX_SESSION"] ?? environment["ZCODER_TEST_CODEX_SESSION"])
        let app=XCUIApplication();app.launchEnvironment["ZCODER_UI_TEST_CONNECTION"]=link;app.launchEnvironment["ZCODER_UI_TEST_SESSION"]="codex:"+sid
        app.terminate();app.launch()
        XCTAssertTrue(app.buttons["Details"].waitForExistence(timeout:25))
        let messageID=try XCTUnwrap(environment["TEST_RUNNER_ZCODER_TEST_LATEST_MESSAGE"] ?? environment["ZCODER_TEST_LATEST_MESSAGE"])
        let bottom=app.staticTexts["message-"+messageID]
        XCTAssertTrue(bottom.waitForExistence(timeout:15))
        let visible=NSPredicate(format:"hittable == true")
        expectation(for:visible,evaluatedWith:bottom)
        waitForExpectations(timeout:10)
        let scroll=app.scrollViews.firstMatch
        scroll.swipeDown(velocity:.slow)
        let latest=app.buttons["Latest"]
        XCTAssertTrue(latest.waitForExistence(timeout:5),"Reading older messages should reveal the return-to-latest button.")
        latest.tap()
        expectation(for:visible,evaluatedWith:bottom)
        waitForExpectations(timeout:10)
        let attachment=XCTAttachment(screenshot:app.screenshot());attachment.name="latest-messages-at-bottom";attachment.lifetime = .keepAlways;add(attachment)
        // Read-only: never dispatch a message or answer a provider question.
    }

    @MainActor func testChatDetailsRetainsSelectedConversation() throws {
        continueAfterFailure=false
        let environment=ProcessInfo.processInfo.environment
        let link=try XCTUnwrap(environment["TEST_RUNNER_ZCODER_TEST_LINK"] ?? environment["ZCODER_TEST_LINK"])
        let sid=try XCTUnwrap(environment["TEST_RUNNER_ZCODER_TEST_CODEX_SESSION"] ?? environment["ZCODER_TEST_CODEX_SESSION"])
        let app=XCUIApplication();app.launchEnvironment["ZCODER_UI_TEST_CONNECTION"]=link;app.launchEnvironment["ZCODER_UI_TEST_SESSION"]="codex:"+sid
        app.terminate();app.launch()
        XCTAssertTrue(app.buttons["Details"].waitForExistence(timeout:25));app.buttons["Details"].tap()
        XCTAssertTrue(app.staticTexts["Provider total"].waitForExistence(timeout:10))
        let attachment=XCTAttachment(screenshot:app.screenshot());attachment.name="real-chat-diagnostics";attachment.lifetime = .keepAlways;add(attachment)
    }

    @MainActor func testPairingFallbackAndRealUsage() throws {
        continueAfterFailure=false
        let environment=ProcessInfo.processInfo.environment
        let link=try XCTUnwrap(environment["ZCODER_TEST_LINK"] ?? environment["TEST_RUNNER_ZCODER_TEST_LINK"])
        let app=XCUIApplication();app.launchEnvironment["ZCODER_UI_TEST_CONNECTION"]=link
        app.terminate();app.launch()
        XCTAssertTrue(app.staticTexts["Where to ask you"].waitForExistence(timeout:25))
        tab("desktopcomputer",in:app)
        XCTAssertTrue(app.descendants(matching:.any).matching(identifier:"connectedComputer").firstMatch.waitForExistence(timeout:10))
        app.buttons["addComputer"].tap()
        let toggle=app.switches["Use connection code"]
        XCTAssertTrue(toggle.waitForExistence(timeout:5));toggle.tap()
        XCTAssertTrue(app.textFields["pairAddress"].waitForExistence(timeout:5));XCTAssertEqual(app.textFields["pairAddress"].label,"Computer address")
        XCTAssertTrue(app.textFields["pairCode"].exists);XCTAssertEqual(app.textFields["pairCode"].label,"6-character code")
        let pairing=XCTAttachment(screenshot:app.screenshot());pairing.name="manual-code-pairing";pairing.lifetime = .keepAlways;add(pairing)
        app.buttons["Cancel"].firstMatch.tap()
        tab("gauge.with.needle",in:app)
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format:"label CONTAINS '% used'")).firstMatch.waitForExistence(timeout:20))
        let usage=XCTAttachment(screenshot:app.screenshot());usage.name="real-provider-usage";usage.lifetime = .keepAlways;add(usage)
        // Do not redeem a reset or send to any conversation during this read-only check.
    }

    @MainActor func testCompactConversationLayout() throws {
        continueAfterFailure=false
        let environment=ProcessInfo.processInfo.environment
        let link=try XCTUnwrap(environment["ZCODER_TEST_LINK"] ?? environment["TEST_RUNNER_ZCODER_TEST_LINK"])
        let app=XCUIApplication()
        app.launchEnvironment["ZCODER_UI_TEST_CONNECTION"]=link
        app.terminate();app.launch()
        XCTAssertTrue(app.staticTexts["Where to ask you"].waitForExistence(timeout:25));tab("bubble.left.and.text.bubble.right",in:app)
        let testID=try XCTUnwrap(environment["ZCODER_TEST_CLAUDE_SESSION"] ?? environment["TEST_RUNNER_ZCODER_TEST_CLAUDE_SESSION"])
        let chat=app.staticTexts["chat-claude:\(testID)"].firstMatch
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
            XCTAssertTrue(app.staticTexts["Where to ask you"].waitForExistence(timeout:25),"The app did not connect.")
            tab("bubble.left.and.text.bubble.right",in:app)
            let variable="ZCODER_TEST_\(provider.uppercased())_SESSION"
            let testID=try XCTUnwrap(environment[variable] ?? environment["TEST_RUNNER_"+variable])
            let chat=app.staticTexts["chat-\(provider):\(testID)"].firstMatch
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
