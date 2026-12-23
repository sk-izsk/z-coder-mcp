package com.izsk.zcoder.shared

/** Consecutive characters that share one style. `link` is only ever a web or mail address. */
data class MarkdownSpan(val text:String,val bold:Boolean=false,val italic:Boolean=false,val code:Boolean=false,val strike:Boolean=false,val link:String?=null)

/** `kind`: paragraph, heading, item, quote, code, table, rule, image or file. One flat type reads the same from Swift. */
data class MarkdownBlock(val kind:String,val spans:List<MarkdownSpan> = emptyList(),val level:Int=0,val marker:String="",
    val text:String="",val language:String="",val rows:List<List<List<MarkdownSpan>>> = emptyList())

/** The part of Markdown that coding assistants write. Anything else stays visible as plain text. */
object Markdown {
    private const val ATTACHMENTS="Attachments saved on this computer (use file-reading tools when needed):\n"
    private val fence=Regex("^(\\s*)(`{3,}|~{3,})\\s*([^\\s`]*).*$")
    private val heading=Regex("^ {0,3}(#{1,6})\\s+(.*?)\\s*#*$")
    // Plain checks: a repeated regex group overflows the stack on a very long line.
    private fun rule(line:String)=line.filterNot {it.isWhitespace()}.let {it.length>=3 && it[0] in "-*_" && it.all {c->c==it[0]}}
    private fun divider(line:String)='-' in line && line.all {it in "|:- \t"}
    private val item=Regex("^(\\s*)([-*+]|\\d{1,9}[.)])\\s+(.*)$")
    private val image=Regex("^\\s*!\\[([^\\]]*)]\\(<?([^)>]+)>?\\)\\s*$")
    private val attachment=Regex("^(.*) \\(\\d+ bytes\\): (/.*)$")

    /** A whole message. What the user typed is shown as typed; files they attached become blocks. */
    fun message(text:String,outgoing:Boolean):List<MarkdownBlock> {
        val at=if(outgoing) text.indexOf(ATTACHMENTS) else -1
        if(at<0) return if(outgoing) plain(text) else parse(text)
        return plain(text.take(at))+text.drop(at+ATTACHMENTS.length).lines().mapNotNull {line->attachment.matchEntire(line)?.let {
            val (name,path)=it.destructured
            MarkdownBlock(if(name.substringAfterLast('.').lowercase() in setOf("png","jpg","jpeg","gif","webp")) "image" else "file",text=name,marker=path)
        }}
    }
    private fun plain(text:String)=if(text.isBlank()) emptyList() else listOf(MarkdownBlock("paragraph",listOf(MarkdownSpan(text.trim()))))

    fun parse(text:String):List<MarkdownBlock> {
        val lines=text.replace("\r\n","\n").lines();val blocks=mutableListOf<MarkdownBlock>();val paragraph=mutableListOf<String>();var i=0
        fun flush() {if(paragraph.isNotEmpty()) blocks+=MarkdownBlock("paragraph",inline(paragraph.joinToString("\n")));paragraph.clear()}
        while(i<lines.size) {
            val line=lines[i];val open=fence.matchEntire(line)
            when {
                open!=null->{
                    flush();val (indent,mark,language)=open.destructured;val body=mutableListOf<String>();i++
                    while(i<lines.size && !(lines[i].trim().let {it.length>=mark.length && it.all {c->c==mark[0]}})) body+=lines[i++].let {if(it.startsWith(indent)) it.drop(indent.length) else it.trimStart()}
                    blocks+=MarkdownBlock("code",text=body.joinToString("\n"),language=language)
                }
                line.isBlank()->flush()
                heading.matches(line)->{flush();val (marks,title)=heading.matchEntire(line)!!.destructured;blocks+=MarkdownBlock("heading",inline(title),marks.length)}
                rule(line)->{flush();blocks+=MarkdownBlock("rule")}
                image.matches(line)->{flush();val (alt,path)=image.matchEntire(line)!!.destructured;blocks+=MarkdownBlock("image",text=alt.ifBlank {path.substringAfterLast('/')},marker=path.trim())}
                '|' in line && i+1<lines.size && '|' in lines[i+1] && divider(lines[i+1])->{
                    flush();val rows=mutableListOf(cells(line));i+=2
                    while(i<lines.size && '|' in lines[i]) rows+=cells(lines[i++])
                    i--;val width=rows[0].size
                    blocks+=MarkdownBlock("table",rows=rows.map {row->List(width) {inline(row.getOrElse(it) {""})}})
                }
                item.matches(line)->{
                    flush();val (indent,mark,first)=item.matchEntire(line)!!.destructured;val body=mutableListOf(first)
                    // Indented lines belong to the item, unless they start something of their own.
                    while(i+1<lines.size && lines[i+1].isNotBlank() && lines[i+1].first().isWhitespace() && !item.matches(lines[i+1]) && !fence.matches(lines[i+1])) body+=lines[++i].trim()
                    val joined=body.joinToString("\n");val box=Regex("^\\[([ xX])]\\s+").find(joined)
                    blocks+=MarkdownBlock("item",inline(joined.drop(box?.value?.length ?: 0)),(indent.replace("\t","    ").length/2).coerceAtMost(6),
                        when {box==null->if(mark[0].isDigit()) mark else "•";box.groupValues[1]==" "->"☐";else->"☑"})
                }
                line.trimStart().startsWith(">")->{
                    flush();val body=mutableListOf<String>()
                    while(i<lines.size && lines[i].trimStart().startsWith(">")) body+=lines[i++].trimStart().drop(1).removePrefix(" ")
                    i--;blocks+=MarkdownBlock("quote",inline(body.joinToString("\n").trim()))
                }
                else->paragraph+=line.trimEnd()
            }
            i++
        }
        flush();return blocks
    }

    private fun cells(line:String):List<String> {
        val row=line.trim().removePrefix("|").let {if(it.endsWith("|") && !it.endsWith("\\|")) it.dropLast(1) else it}
        val result=mutableListOf(StringBuilder());var code=false;var i=0
        while(i<row.length) {
            when {
                row[i]=='\\' && row.getOrNull(i+1)=='|'->{result.last().append('|');i++}
                row[i]=='|' && !code->result+=StringBuilder()
                else->{if(row[i]=='`') code=!code;result.last().append(row[i])}
            }
            i++
        }
        return result.map {it.trim().toString()}
    }

    fun inline(text:String):List<MarkdownSpan> {
        // Matching markers looks ahead, so an enormous paragraph is shown as it is.
        if(text.length>20000) return listOf(MarkdownSpan(text))
        val out=mutableListOf<MarkdownSpan>();read(text,MarkdownSpan(""),out,0);return out
    }
    private fun read(s:String,style:MarkdownSpan,out:MutableList<MarkdownSpan>,depth:Int) {
        val buffer=StringBuilder();var i=0
        fun flush() {if(buffer.isNotEmpty()) out+=style.copy(text=buffer.toString());buffer.clear()}
        fun nested(content:String,next:MarkdownSpan,end:Int) {flush();read(content,next,out,depth+1);i=end}
        while(i<s.length) {
            val c=s[i];val before=s.getOrNull(i-1)
            if(c=='\\' && i+1<s.length && s[i+1] in "\\`*_{}[]()#+-.!|~<>") {buffer.append(s[i+1]);i+=2;continue}
            if(c=='`') {
                var n=1;while(s.getOrNull(i+n)=='`') n++
                val end=close(s,i+n,'`',n)
                if(end>0) {flush();out+=style.copy(text=s.substring(i+n,end).let {if(it.length>2 && it.startsWith(" ") && it.endsWith(" ")) it.trim() else it},code=true);i=end+n;continue}
                buffer.append("`".repeat(n));i+=n;continue
            }
            if((c=='*' || c=='_' || c=='~') && depth<8) {
                var n=1;while(n<3 && s.getOrNull(i+n)==c) n++
                val opens=s.getOrNull(i+n)?.isWhitespace()==false && (c!='_' || before?.isLetterOrDigit()!=true) && (c!='~' || n==2)
                val end=if(opens) close(s,i+n,c,n,true) else -1
                if(end>0) {nested(s.substring(i+n,end),if(c=='~') style.copy(strike=true) else style.copy(bold=style.bold || n>1,italic=style.italic || n!=2),end+n);continue}
                buffer.append(s,i,i+n);i+=n;continue
            }
            if(c=='[' && style.link==null) {
                val middle=s.indexOf("](",i);val end=if(middle>0) s.indexOf(')',middle) else -1
                if(end>0 && s.indexOf('\n',i).let {it<0 || it>end}) {nested(s.substring(i+1,middle),style.copy(link=web(s.substring(middle+2,end).trim().substringBefore(' ').trim('<','>'))),end+1);continue}
            }
            if(c=='h' && style.link==null && before?.isLetterOrDigit()!=true && (s.startsWith("https://",i) || s.startsWith("http://",i))) {
                var end=i;while(end<s.length && !s[end].isWhitespace() && s[end] !in "<>\"`|") end++
                while(end>i && (s[end-1] in ".,;:!?'*_" || s[end-1]==')' && s.substring(i,end).count {it==')'}>s.substring(i,end).count {it=='('})) end--
                flush();out+=style.copy(text=s.substring(i,end),link=s.substring(i,end));i=end;continue
            }
            buffer.append(c);i++
        }
        flush()
    }
    /** Where a run of exactly `n` markers closes, or -1. */
    private fun close(s:String,from:Int,c:Char,n:Int,emphasis:Boolean=false):Int {
        var i=from
        while(i<s.length) {
            if(emphasis && s[i]=='\\') {i+=2;continue}
            // Markers inside `code` never close emphasis.
            if(emphasis && s[i]=='`') {val end=s.indexOf('`',i+1);if(end>0) {i=end+1;continue}}
            if(s[i]!=c) {i++;continue}
            var run=1;while(s.getOrNull(i+run)==c) run++
            if(run==n && i>from && (!emphasis || !s[i-1].isWhitespace() && (c!='_' || s.getOrNull(i+n)?.isLetterOrDigit()!=true))) return i
            i+=run
        }
        return -1
    }
    private fun web(address:String)=address.takeIf {it.startsWith("https://") || it.startsWith("http://") || it.startsWith("mailto:")}
}
