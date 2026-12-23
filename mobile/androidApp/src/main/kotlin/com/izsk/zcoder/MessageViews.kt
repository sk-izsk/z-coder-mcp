package com.izsk.zcoder

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.*
import androidx.compose.ui.text.font.*
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import com.izsk.zcoder.shared.*

@Composable private fun styled(spans:List<MarkdownSpan>):AnnotatedString {
    val c=MaterialTheme.colorScheme;val tint=c.onSurface.copy(alpha=.1f);val link=TextLinkStyles(SpanStyle(color=c.primary,textDecoration=TextDecoration.Underline))
    return remember(spans,c) {buildAnnotatedString {spans.forEach {span->
        val style=SpanStyle(fontWeight=if(span.bold) FontWeight.Bold else null,fontStyle=if(span.italic) FontStyle.Italic else null,fontFamily=if(span.code) FontFamily.Monospace else null,
            background=if(span.code) tint else Color.Unspecified,textDecoration=if(span.strike) TextDecoration.LineThrough else null)
        withStyle(style) {span.link?.let {withLink(LinkAnnotation.Url(it,link)) {append(span.text)}} ?: append(span.text)}
    }}}
}

@Composable internal fun MessageBody(text:String,outgoing:Boolean,image:suspend (String)->android.graphics.Bitmap?) {
    val blocks=remember(text) {Markdown.message(text,outgoing)};val type=MaterialTheme.typography;val c=MaterialTheme.colorScheme
    SelectionContainer {Column(verticalArrangement=Arrangement.spacedBy(10.dp)) {blocks.forEach {block->when(block.kind) {
        "heading"->Text(styled(block.spans),Modifier.padding(top=4.dp).semantics {heading()},style=if(block.level==1) type.titleLarge else if(block.level==2) type.titleMedium else type.titleSmall)
        "item"->Row(Modifier.padding(start=(block.level*16).dp),horizontalArrangement=Arrangement.spacedBy(8.dp)) {Text(block.marker,color=c.onSurfaceVariant);Text(styled(block.spans),Modifier.weight(1f))}
        "quote"->Row(Modifier.height(IntrinsicSize.Min),horizontalArrangement=Arrangement.spacedBy(12.dp)) {Box(Modifier.width(3.dp).fillMaxHeight().background(c.outlineVariant));Text(styled(block.spans),color=c.onSurfaceVariant)}
        "rule"->HorizontalDivider(color=c.outlineVariant)
        "code"->Code(block)
        "table"->Table(block.rows)
        "image"->Picture(block,image)
        "file"->Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {Glyph(R.drawable.ic_attach);Text(block.text)}
        else->Text(styled(block.spans))
    }}}}
}

@Composable private fun Code(block:MarkdownBlock) {
    val clipboard=LocalClipboardManager.current;val c=MaterialTheme.colorScheme
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(c.background)) {
        Row(Modifier.fillMaxWidth().padding(start=12.dp),verticalAlignment=Alignment.CenterVertically) {
            Text(block.language.ifEmpty {"Code"},Modifier.weight(1f),style=MaterialTheme.typography.labelMedium,color=c.onSurfaceVariant)
            TextButton({clipboard.setText(AnnotatedString(block.text))}) {Text("Copy")}
        }
        Text(block.text,Modifier.horizontalScroll(rememberScrollState()).padding(start=12.dp,end=12.dp,bottom=12.dp),softWrap=false,fontFamily=FontFamily.Monospace,style=MaterialTheme.typography.bodySmall)
    }
}

@Composable private fun Table(rows:List<List<List<MarkdownSpan>>>) {
    val c=MaterialTheme.colorScheme
    // Column widths follow their longest cell, so every row lines up without measuring twice.
    val widths=remember(rows) {rows[0].indices.map {column->(rows.maxOf {row->row[column].sumOf {it.text.length}}*8+24).coerceIn(64,240)}}
    Column(Modifier.horizontalScroll(rememberScrollState())) {rows.forEachIndexed {index,row->
        Row {row.forEachIndexed {column,cell->Text(styled(cell),Modifier.width(widths[column].dp).padding(end=12.dp,top=6.dp,bottom=6.dp),style=MaterialTheme.typography.bodyMedium,fontWeight=if(index==0) FontWeight.SemiBold else null)}}
        HorizontalDivider(Modifier.width(widths.sum().dp),color=if(index==0) c.outline else c.outlineVariant)
    }}
}

@Composable private fun Picture(block:MarkdownBlock,load:suspend (String)->android.graphics.Bitmap?) {
    var bitmap by remember(block.marker) {mutableStateOf<android.graphics.Bitmap?>(null)};var missing by remember(block.marker) {mutableStateOf(false)}
    LaunchedEffect(block.marker) {bitmap=load(block.marker);missing=bitmap==null}
    bitmap?.let {Image(it.asImageBitmap(),block.text,Modifier.fillMaxWidth().heightIn(max=420.dp).clip(RoundedCornerShape(12.dp)),contentScale=ContentScale.Fit)}
        ?: Quiet(if(missing) "${block.text} can’t be shown here." else "Loading ${block.text}…")
}

/** Commands, edits and tests between two messages, folded into one line. */
@Composable internal fun Activity(steps:List<BridgeStep>,working:Boolean) {
    val c=MaterialTheme.colorScheme;var open by remember {mutableStateOf(false)};val failing=(steps.lastOrNull {it.passed!=null}?.failed ?: 0)>0
    Column(Modifier.fillMaxWidth().widthIn(max=620.dp)) {
        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).clickable(onClickLabel=if(open) "Hide activity" else "Show activity") {open=!open}.semantics {stateDescription=if(open) "Expanded" else "Collapsed"}.heightIn(min=48.dp).padding(horizontal=12.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
            val running=steps.lastOrNull()?.takeIf {working && it.status=="running"}
            Text(running?.let {"${it.verb} ${it.title}"} ?: BridgeCodec.stepSummary(steps),Modifier.weight(1f),style=MaterialTheme.typography.bodyMedium,maxLines=2,color=if(failing) c.error else c.onSurfaceVariant)
            Glyph(R.drawable.ic_down,modifier=Modifier.rotate(if(open) 180f else 0f),tint=c.onSurfaceVariant)
        }
        if(open) Column(Modifier.padding(start=12.dp,end=12.dp,bottom=8.dp),verticalArrangement=Arrangement.spacedBy(10.dp)) {steps.forEach {step->Column(verticalArrangement=Arrangement.spacedBy(2.dp)) {
            Text("${step.verb} ${step.title}",style=MaterialTheme.typography.bodyMedium)
            if(step.detail.isNotEmpty() && step.detail!=step.title) SelectionContainer {Text(step.detail,style=MaterialTheme.typography.bodySmall,fontFamily=FontFamily.Monospace,color=c.onSurfaceVariant,maxLines=8)}
            if(step.passed!=null) Text(if((step.failed ?: 0)>0) "${step.failed} failed, ${step.passed} passed" else "${step.passed} passed",style=MaterialTheme.typography.bodySmall,color=if((step.failed ?: 0)>0) c.error else c.onSurfaceVariant)
            else if(step.status=="failed") Text("Failed",style=MaterialTheme.typography.bodySmall,color=c.error)
            if(step.result.isNotEmpty()) Text(step.result,style=MaterialTheme.typography.bodySmall,fontFamily=FontFamily.Monospace,color=c.error,maxLines=8)
        }}}
    }
}

@Composable internal fun Changes(state:BridgeUiState,model:BridgeViewModel) {
    LaunchedEffect(state.activeKey) {model.loadChanges()}
    val changes=state.changes;val c=MaterialTheme.colorScheme;var open by remember(state.activeKey) {mutableStateOf(emptySet<String>())}
    if(changes==null) {LinearProgressIndicator(Modifier.fillMaxWidth());return}
    LazyColumn(contentPadding=PaddingValues(16.dp)) {
        item {Row(verticalAlignment=Alignment.CenterVertically) {
            Quiet(if(!changes.available) changes.reason else if(changes.files.isEmpty()) "Nothing has changed since the last commit." else "${changes.files.size}${if(changes.truncated) " or more" else ""} changed since the last commit${if(changes.branch.isEmpty()) "" else " on ${changes.branch}"}",Modifier.weight(1f))
            TextButton(model::loadChanges) {Text("Refresh")}
        }}
        changes.files.forEach {file->
            val shown=file.path in open
            item(key=file.path) {Row(Modifier.fillMaxWidth().clickable {open=if(shown) open-file.path else open+file.path}.heightIn(min=56.dp).padding(vertical=8.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(12.dp)) {
                Column(Modifier.weight(1f)) {Text(file.path.substringAfterLast('/'),style=MaterialTheme.typography.titleSmall);Text(file.path.substringBeforeLast('/',"")+(if(file.status=="changed") "" else if('/' in file.path) ", ${file.status}" else file.status),style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant)}
                if(file.added>0) Text("+${file.added}",color=Color.Online);if(file.removed>0) Text("−${file.removed}",color=c.error)
                Glyph(R.drawable.ic_down,if(shown) "Hide changes" else "Show changes",Modifier.rotate(if(shown) 180f else 0f),c.onSurfaceVariant)
            }}
            if(shown) {
                if(file.note.isNotEmpty() || file.diff.isEmpty()) item(key="note:"+file.path) {Quiet(file.note.ifEmpty {"No text changes to show."},Modifier.padding(bottom=12.dp))}
                else items(file.diff.lines().chunked(200)) {lines->
                    Box(Modifier.fillMaxWidth().background(c.surfaceContainer).horizontalScroll(rememberScrollState())) {Text(buildAnnotatedString {lines.forEach {line->
                        withStyle(SpanStyle(color=when {line.startsWith("+")->Color.Online;line.startsWith("-")->c.error;line.startsWith("@@")->c.primary;else->c.onSurface})) {append(line+"\n")}
                    }},Modifier.padding(horizontal=12.dp),softWrap=false,fontFamily=FontFamily.Monospace,style=MaterialTheme.typography.bodySmall)}
                }
            }
            item {HorizontalDivider(color=c.outlineVariant)}
        }
    }
}
