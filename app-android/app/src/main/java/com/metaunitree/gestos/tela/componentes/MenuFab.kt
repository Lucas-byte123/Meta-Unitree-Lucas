package com.metaunitree.gestos.tela.componentes

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.FloatingActionButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SmallFloatingActionButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

data class AcaoFab(
    val rotulo: String,
    val icone: ImageVector,
    val aoClicar: () -> Unit,
)

/** Botão FAB principal que alterna a expansão do menu de ações. */
@Composable
internal fun BotaoMenuFab(
    expandido: Boolean,
    aoAlternar: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val rotacao by animateFloatAsState(if (expandido) 45f else 0f, label = "rotacaoFab")
    FloatingActionButton(
        onClick = aoAlternar,
        shape = RoundedCornerShape(16.dp),
        containerColor = MaterialTheme.colorScheme.secondaryContainer,
        contentColor = MaterialTheme.colorScheme.onSecondaryContainer,
        elevation = FloatingActionButtonDefaults.elevation(defaultElevation = 4.dp),
        modifier = modifier.size(64.dp),
    ) {
        Icon(
            imageVector = Icons.Default.Add,
            contentDescription = if (expandido) "Fechar menu" else "Abrir menu",
            modifier = Modifier.graphicsLayer { rotationZ = rotacao },
        )
    }
}

/** Lista de botões que expande acima do FAB quando aberto. */
@Composable
internal fun AcoesFabExpandidas(
    visivel: Boolean,
    acoes: List<AcaoFab>,
    modifier: Modifier = Modifier,
) {
    AnimatedVisibility(
        visible = visivel,
        enter = fadeIn() + expandVertically(expandFrom = Alignment.Bottom),
        exit = fadeOut() + shrinkVertically(shrinkTowards = Alignment.Bottom),
        modifier = modifier,
    ) {
        Column(
            horizontalAlignment = Alignment.End,
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            for (acao in acoes) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    modifier = Modifier.clickable(onClick = acao.aoClicar),
                ) {
                    Surface(
                        color = Color(0xEE1F1F1F),
                        contentColor = Color.White,
                        shape = RoundedCornerShape(10.dp),
                        tonalElevation = 4.dp,
                    ) {
                        Text(
                            text = acao.rotulo,
                            fontSize = 14.sp,
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                        )
                    }
                    SmallFloatingActionButton(
                        onClick = acao.aoClicar,
                        containerColor = MaterialTheme.colorScheme.primaryContainer,
                        contentColor = MaterialTheme.colorScheme.onPrimaryContainer,
                    ) {
                        Icon(imageVector = acao.icone, contentDescription = acao.rotulo)
                    }
                }
            }
        }
    }
}
