package com.metaunitree.gestos.tela.componentes

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.path
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.metaunitree.gestos.camera.QUALIDADES
import com.metaunitree.gestos.tela.FONTES

val ICONE_CAMERA: ImageVector by lazy {
    ImageVector.Builder(
        name = "Camera",
        defaultWidth = 24.dp,
        defaultHeight = 24.dp,
        viewportWidth = 24f,
        viewportHeight = 24f,
    ).path(fill = SolidColor(Color.Black)) {
        moveTo(17f, 10.5f)
        verticalLineTo(7f)
        curveToRelative(0f, -0.55f, -0.45f, -1f, -1f, -1f)
        horizontalLineTo(4f)
        curveToRelative(-0.55f, 0f, -1f, 0.45f, -1f, 1f)
        verticalLineToRelative(10f)
        curveToRelative(0f, 0.55f, 0.45f, 1f, 1f, 1f)
        horizontalLineToRelative(12f)
        curveToRelative(0.55f, 0f, 1f, -0.45f, 1f, -1f)
        verticalLineToRelative(-3.5f)
        lineToRelative(4f, 4f)
        verticalLineToRelative(-11f)
        lineToRelative(-4f, 4f)
        close()
    }.build()
}

private fun descricaoFonte(fonte: String): String = when (fonte) {
    "celular" -> "Câmera do próprio celular"
    "óculos" -> "Ray-Ban Meta pelo Meta DAT SDK"
    "falsos" -> "Simulador do SDK (câmera traseira)"
    else -> ""
}

/**
 * Modal para selecionar a fonte de vídeo (celular, óculos ou falsos) e, nos óculos,
 * a resolução (baixa, média ou alta; docs/apontar.md, E1).
 */
@Composable
internal fun ModalCamera(
    fonteAtual: String,
    qualidadeAtual: String,
    aoSelecionar: (fonte: String, qualidade: String) -> Unit,
    aoFechar: () -> Unit,
) {
    var selecionada by remember(fonteAtual) { mutableStateOf(fonteAtual) }
    var qualidade by remember(qualidadeAtual) { mutableStateOf(qualidadeAtual) }

    AlertDialog(
        onDismissRequest = aoFechar,
        title = { Text("Configurar câmera") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                for (f in FONTES) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable(role = Role.RadioButton) { selecionada = f }
                            .padding(vertical = 6.dp),
                    ) {
                        RadioButton(selected = selecionada == f, onClick = null)
                        Column(modifier = Modifier.padding(start = 10.dp)) {
                            Text(f, style = MaterialTheme.typography.bodyLarge)
                            val desc = descricaoFonte(f)
                            if (desc.isNotEmpty()) {
                                Text(
                                    desc,
                                    fontSize = 12.sp,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                        }
                    }
                }
                // a câmera do celular tem resolução fixa (640x480); só os óculos têm escolha
                if (selecionada != "celular") {
                    Text("Resolução dos óculos", style = MaterialTheme.typography.bodyLarge, modifier = Modifier.padding(top = 8.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        for (q in QUALIDADES.keys) {
                            FilterChip(selected = qualidade == q, onClick = { qualidade = q }, label = { Text(q) })
                        }
                    }
                    Text(
                        "Baixa (360x640) basta para os gestos; média e alta são para o apontar.",
                        fontSize = 12.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        },
        confirmButton = {
            Button(onClick = { aoSelecionar(selecionada, qualidade) }) {
                Text("Aplicar")
            }
        },
        dismissButton = {
            TextButton(onClick = aoFechar) {
                Text("Cancelar")
            }
        },
    )
}
