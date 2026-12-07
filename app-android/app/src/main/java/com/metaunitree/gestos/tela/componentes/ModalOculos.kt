package com.metaunitree.gestos.tela.componentes

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathFillType
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.path
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

val ICONE_OCULOS: ImageVector by lazy {
    ImageVector.Builder(
        name = "Oculos",
        defaultWidth = 24.dp,
        defaultHeight = 24.dp,
        viewportWidth = 24f,
        viewportHeight = 24f,
    ).path(
        fill = SolidColor(Color.Black),
        pathFillType = PathFillType.EvenOdd,
    ) {
        // Armação externa
        moveTo(2f, 9f)
        horizontalLineToRelative(20f)
        verticalLineToRelative(2f)
        horizontalLineToRelative(-1f)
        verticalLineToRelative(3f)
        curveToRelative(0f, 1.66f, -1.34f, 3f, -3f, 3f)
        horizontalLineToRelative(-2f)
        curveToRelative(-1.66f, 0f, -3f, -1.34f, -3f, -3f)
        verticalLineToRelative(-2f)
        horizontalLineToRelative(-2f)
        verticalLineToRelative(2f)
        curveToRelative(0f, 1.66f, -1.34f, 3f, -3f, 3f)
        horizontalLineTo(6f)
        curveToRelative(-1.66f, 0f, -3f, -1.34f, -3f, -3f)
        verticalLineToRelative(-3f)
        horizontalLineTo(2f)
        close()
        // Lente esquerda (recorte EvenOdd)
        moveTo(5f, 11f)
        verticalLineToRelative(3f)
        curveToRelative(0f, 0.55f, 0.45f, 1f, 1f, 1f)
        horizontalLineToRelative(2f)
        curveToRelative(0.55f, 0f, 1f, -0.45f, 1f, -1f)
        verticalLineToRelative(-3f)
        close()
        // Lente direita (recorte EvenOdd)
        moveTo(15f, 11f)
        verticalLineToRelative(3f)
        curveToRelative(0f, 0.55f, 0.45f, 1f, 1f, 1f)
        horizontalLineToRelative(2f)
        curveToRelative(0.55f, 0f, 1f, -0.45f, 1f, -1f)
        verticalLineToRelative(-3f)
        close()
    }.build()
}

/** Modal com ações de registro e atualização dos óculos no app Meta AI. */
@Composable
internal fun ModalOculos(
    estadoOculos: String,
    aoRegistrar: () -> Unit,
    aoAtualizarOculos: () -> Unit,
    aoFechar: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = aoFechar,
        title = { Text("Configurar óculos") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                if (estadoOculos.isNotEmpty()) {
                    Text(
                        estadoOculos,
                        fontSize = 13.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Text(
                    "As ações abaixo abrem o app Meta AI para parear/autorizar o app ou atualizar o componente do SDK nos óculos.",
                    fontSize = 13.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Button(
                    onClick = {
                        aoFechar()
                        aoRegistrar()
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("Registrar no Meta AI")
                }
                OutlinedButton(
                    onClick = {
                        aoFechar()
                        aoAtualizarOculos()
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("Atualizar óculos")
                }
            }
        },
        confirmButton = {
            TextButton(onClick = aoFechar) {
                Text("Fechar")
            }
        },
    )
}
