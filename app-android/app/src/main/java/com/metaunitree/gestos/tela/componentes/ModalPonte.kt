package com.metaunitree.gestos.tela.componentes

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** Modal para editar o endereço WebSocket da ponte e conectar. */
@Composable
internal fun ModalPonte(
    enderecoAtual: String,
    estadoPonte: String,
    aoConectar: (String) -> Unit,
    aoFechar: () -> Unit,
) {
    var texto by remember(enderecoAtual) { mutableStateOf(enderecoAtual) }
    val conectar = {
        val limpo = texto.trim()
        if (limpo.isNotEmpty()) aoConectar(limpo)
    }

    AlertDialog(
        onDismissRequest = aoFechar,
        title = { Text("Configurar ponte") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("Estado: $estadoPonte", fontSize = 14.sp)
                OutlinedTextField(
                    value = texto,
                    onValueChange = { texto = it },
                    label = { Text("Endereço WebSocket") },
                    placeholder = { Text("ws://localhost:8765") },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(
                        keyboardType = KeyboardType.Uri,
                        imeAction = ImeAction.Done,
                    ),
                    keyboardActions = KeyboardActions(onDone = { conectar() }),
                    modifier = Modifier.fillMaxWidth(),
                )
            }
        },
        confirmButton = {
            Button(onClick = conectar, enabled = texto.isNotBlank()) {
                Text("Conectar")
            }
        },
        dismissButton = {
            TextButton(onClick = aoFechar) {
                Text("Cancelar")
            }
        },
    )
}
