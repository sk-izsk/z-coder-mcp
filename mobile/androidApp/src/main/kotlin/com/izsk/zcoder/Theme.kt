package com.izsk.zcoder

import androidx.annotation.DrawableRes
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp

/** Marigold (tertiary) means one thing everywhere: something is waiting for the user. */
private val light = lightColorScheme(
    primary=Color(0xFF4351CC),onPrimary=Color.White,primaryContainer=Color(0xFFE0E4FF),onPrimaryContainer=Color(0xFF1A2370),
    secondaryContainer=Color(0xFFE0E4FF),onSecondaryContainer=Color(0xFF1A2370),
    tertiary=Color(0xFF875100),onTertiary=Color.White,tertiaryContainer=Color(0xFFFFEBC7),onTertiaryContainer=Color(0xFF3B2400),
    background=Color(0xFFF5F6FC),onBackground=Color(0xFF14172B),surface=Color.White,onSurface=Color(0xFF14172B),
    surfaceVariant=Color(0xFFE9EBF6),onSurfaceVariant=Color(0xFF545A75),surfaceContainer=Color(0xFFECEEF8),
    surfaceContainerHigh=Color(0xFFE6E9F5),surfaceContainerHighest=Color(0xFFE0E3F1),outline=Color(0xFF7C829D),outlineVariant=Color(0xFFD3D7E8),
    error=Color(0xFFB3261E),
)
private val dark = darkColorScheme(
    primary=Color(0xFFA9B4FF),onPrimary=Color(0xFF141B5A),primaryContainer=Color(0xFF242D78),onPrimaryContainer=Color(0xFFE0E4FF),
    secondaryContainer=Color(0xFF242D78),onSecondaryContainer=Color(0xFFE0E4FF),
    tertiary=Color(0xFFF2A93B),onTertiary=Color(0xFF3B2400),tertiaryContainer=Color(0xFF3A2806),onTertiaryContainer=Color(0xFFFFE0AC),
    background=Color.Black,onBackground=Color(0xFFEFF0FA),surface=Color.Black,onSurface=Color(0xFFEFF0FA),
    surfaceVariant=Color(0xFF1D2030),onSurfaceVariant=Color(0xFFB0B5CC),surfaceContainer=Color(0xFF141621),
    surfaceContainerHigh=Color(0xFF1B1E2C),surfaceContainerHighest=Color(0xFF232738),outline=Color(0xFF7B819C),outlineVariant=Color(0xFF2B2F42),
    error=Color(0xFFFF9B94),
)
/** Chart colours, checked together for colour blindness in both modes. Text never wears them. */
internal fun providerColor(provider:String,dark:Boolean):Color = if(provider=="claude") {if(dark) Color(0xFFD9607F) else Color(0xFFC2476B)} else if(dark) Color(0xFF7483F2) else Color(0xFF4351CC)
internal val Color.Companion.Online:Color @Composable get() = if(isSystemInDarkTheme()) Color(0xFF4CC38A) else Color(0xFF237A52)

@Composable internal fun ZCoderTheme(content:@Composable ()->Unit) =
    MaterialTheme(colorScheme=if(isSystemInDarkTheme()) dark else light,content=content)

@Composable internal fun Glyph(@DrawableRes icon:Int,label:String?=null,modifier:Modifier=Modifier,tint:Color=LocalContentColor.current) =
    Icon(painterResource(icon),label,modifier.size(24.dp),tint)

/** 48dp target; every icon-only control has a spoken name. */
@Composable internal fun GlyphButton(@DrawableRes icon:Int,label:String,modifier:Modifier=Modifier,enabled:Boolean=true,onClick:()->Unit) =
    IconButton(onClick,modifier.size(48.dp),enabled) {Glyph(icon,label)}

@Composable internal fun Panel(modifier:Modifier=Modifier,needsYou:Boolean=false,content:@Composable ColumnScope.()->Unit) {
    val c=MaterialTheme.colorScheme;val shape=RoundedCornerShape(20.dp)
    val back=if(needsYou) c.tertiaryContainer else c.surfaceContainer
    CompositionLocalProvider(LocalContentColor provides if(needsYou) c.onTertiaryContainer else c.onSurface) {
        Column(modifier.fillMaxWidth().clip(shape).background(back).then(if(needsYou) Modifier.border(1.dp,c.tertiary.copy(alpha=.5f),shape) else Modifier).padding(16.dp),
            verticalArrangement=Arrangement.spacedBy(8.dp),content=content)
    }
}

/** The dot from the app icon. */
@Composable internal fun NeedsYouDot(modifier:Modifier=Modifier) = Box(modifier.size(10.dp).background(MaterialTheme.colorScheme.tertiary,CircleShape))

@Composable internal fun ProviderMark(provider:String,size:Int=40) {
    val c=MaterialTheme.colorScheme;val claude=provider=="claude"
    Box(Modifier.size(size.dp).clip(RoundedCornerShape((size*0.3f).dp)).background(if(claude) c.surfaceContainerHighest else c.primaryContainer),contentAlignment=Alignment.Center) {
        Text(if(claude) "Cl" else "Cx",color=if(claude) c.onSurface else c.onPrimaryContainer,style=MaterialTheme.typography.labelLarge)
    }
}

@Composable internal fun Quiet(text:String,modifier:Modifier=Modifier) = Text(text,modifier,style=MaterialTheme.typography.bodyMedium,color=MaterialTheme.colorScheme.onSurfaceVariant)
