package com.izsk.zcoder.shared

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse

class ModelsTest {
    @Test fun onlyOnlineAllowsChatEntry() {
        ConnectionState.entries.filter { it != ConnectionState.ONLINE }.forEach { assertFalse(it.canOpenChats) }
    }
    @Test fun searchMatchesAcrossFieldsAndFiltersProvider() {
        assertEquals(listOf("demo-claude"), DemoCatalog.search(DemoCatalog.chats(), "companion layout", "Claude").map { it.id })
        assertEquals(emptyList(), DemoCatalog.search(DemoCatalog.chats(), "companion", "Codex"))
    }
}
