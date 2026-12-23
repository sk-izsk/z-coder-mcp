package com.izsk.zcoder.shared

import kotlin.test.*

class MarkdownTest {
    private fun flat(text:String)=Markdown.inline(text).joinToString("") {s->
        var t=s.text;if(s.code) t="<c>$t</c>";if(s.italic) t="<i>$t</i>";if(s.bold) t="<b>$t</b>";if(s.strike) t="<s>$t</s>";s.link?.let {t="<a $it>$t</a>"};t}
    @Test fun inlineStyles() {
        for((input,expected) in mapOf("a **b** c" to "a <b>b</b> c","*i* and _j_" to "<i>i</i> and <i>j</i>","***x***" to "<b><i>x</i></b>","**a `b*` c**" to "<b>a </b><b><c>b*</c></b><b> c</b>",
            "`` a`b ``" to "<c>a`b</c>","snake_case_name" to "snake_case_name","2 * 3 * 4" to "2 * 3 * 4","\\*no\\*" to "*no*","**open" to "**open","~~old~~ ~5" to "<s>old</s> ~5",
            "[docs](https://a.b/c)" to "<a https://a.b/c>docs</a>","[pay.py](src/pay.py:12)" to "pay.py","see https://a.b/c_(d)." to "see <a https://a.b/c_(d)>https://a.b/c_(d)</a>.","[x](javascript:alert)" to "x","a [b] c" to "a [b] c"))
            assertEquals(expected,flat(input),input)
    }
    @Test fun blocks() {
        val blocks=Markdown.parse("# Title\nLine one\nline two\n\n- a\n  more\n  - [x] b\n1. c\n\n> q\n> r\n\n---\n```kotlin\nval a = \"**\"\n\n```\n![Shot](out/a.png)\n| A | B |\n|---|:-:|\n| `x|y` | 1 |\n| only |\n\nend")
        assertEquals(listOf("heading","paragraph","item","item","item","quote","rule","code","image","table","paragraph"),blocks.map {it.kind})
        assertEquals("Line one\nline two",blocks[1].spans.single().text);assertEquals("a\nmore",blocks[2].spans.single().text)
        assertEquals(listOf("•","☑","1."),blocks.filter {it.kind=="item"}.map {it.marker});assertEquals(1,blocks[3].level)
        assertEquals("kotlin" to "val a = \"**\"\n",blocks[7].language to blocks[7].text);assertEquals("out/a.png",blocks[8].marker)
        assertEquals(listOf(2,2,2),blocks[9].rows.map {it.size});assertEquals("x|y",blocks[9].rows[1][0].single().text)
    }
    @Test fun anUnfinishedCodeBlockWhileStreamingStaysCode() {assertEquals(listOf("code"),Markdown.parse("```\nstill **typing**").map {it.kind})}
    @Test fun whatTheUserTypedIsNotReformatted() {
        val blocks=Markdown.message("# keep *this*\n\nAttachments saved on this computer (use file-reading tools when needed):\nmy shot.PNG (12 bytes): /tmp/a\nnotes.txt (3 bytes): /tmp/b",true)
        assertEquals(listOf("paragraph","image","file"),blocks.map {it.kind});assertEquals("# keep *this*",blocks[0].spans.single().text);assertEquals("my shot.PNG" to "/tmp/a",blocks[1].text to blocks[1].marker)
    }
    @Test fun oddInputNeverFailsOrHangs() {
        for(text in listOf("","*","**","[](","|","|\n|-|","```","`".repeat(5000),"*a ".repeat(6000),"[".repeat(5000),"> ".repeat(300),"_".repeat(9999)+"a")) {Markdown.parse(text);Markdown.message(text,true)}
    }
    @Test fun stepSummaries() {
        fun step(kind:String,title:String="",status:String="done",passed:Int?=null,failed:Int?=null)=BridgeStep(title+kind,kind,title,status=status,passed=passed,failed=failed)
        assertEquals("Ran 2 commands, edited 1 file. 24 tests passed.",BridgeCodec.stepSummary(listOf(step("command","a"),step("edit","p.py"),step("edit","p.py"),step("command","t",passed=24,failed=0))))
        assertEquals("Ran 1 command. 2 tests failed.",BridgeCodec.stepSummary(listOf(step("command","t","failed",5,2))))
    }
}
