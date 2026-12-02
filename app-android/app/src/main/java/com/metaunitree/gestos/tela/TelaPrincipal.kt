package com.metaunitree.gestos.tela

import android.graphics.Bitmap
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.metaunitree.gestos.tela.componentes.Esqueleto
import com.metaunitree.gestos.visao.MAPAS
import com.metaunitree.gestos.visao.PontoMao

val VERDE = Color(0xFF50C850)
val VERMELHO = Color(0xFFE63C3C)
val AMARELO = Color(0xFFFFC800)

/** Tudo que a tela mostra. */
data class EstadoTela(
    val gesto: String = "sem mão",
    val acaoDoGesto: String? = null,
    val gestoValido: Boolean = false,
    val progresso: Float = 0f,
    val ultima: String = "-",
    val corUltima: Color = Color.White,
    val ponte: String = "desconectada",
    val fps: Int = 0,
    val maos: List<List<PontoMao>> = emptyList(),
    val larguraImagem: Int = 0,
    val alturaImagem: Int = 0,
    val espelhar: Boolean = false, // a pré-visualização da câmera frontal é espelhada; a imagem analisada, não
    val fonte: String = "celular",
    val oculos: String = "",          // estado do SDK dos óculos, para mostrar na tela
    val quadro: Bitmap? = null, // último quadro dos óculos (no celular, a tela usa o PreviewView)
)

// De onde vêm os quadros: câmera do celular, óculos, ou óculos falsos do SDK (câmera do celular passando pelo SDK).
val FONTES = listOf("celular", "óculos", "falsos")

@Composable
fun Tela(
    e: EstadoTela,
    preview: PreviewView,
    enderecoInicial: String,
    roboInicial: String,
    aoConectar: (String) -> Unit,
    aoTrocarRobo: (String) -> Unit,
    aoTrocarCamera: () -> Unit,
    fonteInicial: String,
    aoTrocarFonte: (String) -> Unit,
    aoRegistrar: () -> Unit,
    aoAtualizarOculos: () -> Unit,
    aoParar: () -> Unit,
) {
    var endereco by remember { mutableStateOf(enderecoInicial) }
    var robo by remember { mutableStateOf(roboInicial) }
    var fonte by remember { mutableStateOf(fonteInicial) }

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        if (fonte == "celular") {
            AndroidView(factory = { preview }, modifier = Modifier.fillMaxSize())
        } else {
            // Crop = o mesmo corte do PreviewView (FILL_CENTER), então o Esqueleto alinha igual
            e.quadro?.let { Image(it.asImageBitmap(), null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop) }
        }
        Esqueleto(e, cor = if (e.gestoValido && e.acaoDoGesto != null) VERDE else AMARELO)

        Column(
            Modifier.fillMaxWidth().background(Color(0xAA000000)).systemBarsPadding().padding(12.dp)
        ) {
            val linha = e.gesto + (e.acaoDoGesto?.let { "  →  $it" } ?: "")
            Text(
                linha,
                color = if (e.gestoValido && e.acaoDoGesto != null) VERDE else Color.White,
                fontSize = 22.sp,
                fontWeight = FontWeight.Bold,
            )
            Spacer(Modifier.height(6.dp))
            LinearProgressIndicator(
                progress = { e.progresso },
                modifier = Modifier.fillMaxWidth().height(8.dp),
                color = VERDE,
            )
            Spacer(Modifier.height(6.dp))
            Text("última: ${e.ultima}", color = e.corUltima, fontSize = 16.sp)
            Text("ponte: ${e.ponte}   ${e.fps} fps", color = Color.White, fontSize = 14.sp)
            if (e.oculos.isNotEmpty()) Text(e.oculos, color = AMARELO, fontSize = 14.sp)
        }

        Column(
            Modifier.align(Alignment.BottomCenter).fillMaxWidth().background(Color(0xAA000000))
                .systemBarsPadding().imePadding().padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(
                    value = endereco,
                    onValueChange = { endereco = it },
                    label = { Text("ponte") },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                    colors = TextFieldDefaults.colors(
                        focusedContainerColor = Color.Transparent,
                        unfocusedContainerColor = Color.Transparent,
                    ),
                    modifier = Modifier.weight(1f),
                )
                Spacer(Modifier.width(8.dp))
                Button(onClick = { aoConectar(endereco.trim()) }) { Text("Conectar") }
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for (f in FONTES) {
                    FilterChip(selected = fonte == f, onClick = { fonte = f; aoTrocarFonte(f) }, label = { Text(f) })
                }
            }
            // linha própria: ao lado das fontes, não cabia na largura do celular
            if (fonte == "óculos") {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = aoRegistrar, modifier = Modifier.weight(1f)) { Text("Registrar") }
                    OutlinedButton(onClick = aoAtualizarOculos, modifier = Modifier.weight(1f)) { Text("Atualizar óculos") }
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for (r in MAPAS.keys) {
                    FilterChip(
                        selected = robo == r,
                        onClick = { robo = r; aoTrocarRobo(r) },
                        label = { Text(r) },
                    )
                }
                Spacer(Modifier.weight(1f))
                if (fonte == "celular") OutlinedButton(onClick = aoTrocarCamera) { Text("Trocar câmera") }
            }
            Button(
                onClick = aoParar,
                colors = ButtonDefaults.buttonColors(containerColor = VERMELHO, contentColor = Color.White),
                modifier = Modifier.fillMaxWidth().height(72.dp),
            ) {
                Text("PARAR", fontSize = 28.sp, fontWeight = FontWeight.Bold)
            }
        }
    }
}
