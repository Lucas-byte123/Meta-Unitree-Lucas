package com.metaunitree.gestos.tela

import android.graphics.Bitmap
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Place
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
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
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.metaunitree.gestos.tela.componentes.AcaoFab
import com.metaunitree.gestos.tela.componentes.AcoesFabExpandidas
import com.metaunitree.gestos.tela.componentes.BotaoMenuFab
import com.metaunitree.gestos.tela.componentes.Esqueleto
import com.metaunitree.gestos.tela.componentes.ICONE_CAMERA
import com.metaunitree.gestos.tela.componentes.ICONE_OCULOS
import com.metaunitree.gestos.tela.componentes.ModalCamera
import com.metaunitree.gestos.tela.componentes.ModalOculos
import com.metaunitree.gestos.tela.componentes.ModalPonte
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
    val gravando: Boolean = false,    // salvando quadros para o apontar (GravadorQuadros)
    val quadrosSalvos: Int = 0,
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
    qualidadeInicial: String,
    aoTrocarFonte: (fonte: String, qualidade: String) -> Unit,
    aoRegistrar: () -> Unit,
    aoAtualizarOculos: () -> Unit,
    aoFoto: () -> Unit,
    aoGravar: () -> Unit,
    aoParar: () -> Unit,
) {
    var endereco by remember { mutableStateOf(enderecoInicial) }
    var robo by remember { mutableStateOf(roboInicial) }
    var fonte by remember { mutableStateOf(fonteInicial) }
    var qualidade by remember { mutableStateOf(qualidadeInicial) }
    var mostrarQuadros by remember { mutableStateOf(false) } // Foto e Gravar, só para o apontar
    var menuAberto by remember { mutableStateOf(false) }
    var mostrarModalPonte by remember { mutableStateOf(false) }
    var mostrarModalCamera by remember { mutableStateOf(false) }
    var mostrarModalOculos by remember { mutableStateOf(false) }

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
            val resolucao = if (e.larguraImagem > 0) "   ${e.larguraImagem}x${e.alturaImagem}" else ""
            Text("ponte: ${e.ponte}   ${e.fps} fps$resolucao   câmera: ${e.fonte}", color = Color.White, fontSize = 14.sp)
            if (e.oculos.isNotEmpty()) Text(e.oculos, color = AMARELO, fontSize = 14.sp)
        }

        // Toque fora fecha o menu do FAB sem bloquear o botão PARAR abaixo.
        if (menuAberto) {
            Box(
                Modifier
                    .fillMaxSize()
                    .background(Color(0x44000000))
                    .clickable(
                        interactionSource = remember { MutableInteractionSource() },
                        indication = null,
                    ) { menuAberto = false }
            )
        }

        Column(
            Modifier.align(Alignment.BottomCenter).fillMaxWidth()
                .systemBarsPadding().padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            // apontar (docs/apontar.md): quadros salvos para o PC; gravando, fica sempre à vista
            if (mostrarQuadros || e.gravando) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    val cores = ButtonDefaults.outlinedButtonColors(containerColor = Color(0xAA000000), contentColor = Color.White)
                    OutlinedButton(onClick = aoFoto, colors = cores) { Text("Foto") }
                    OutlinedButton(onClick = aoGravar, colors = cores) { Text(if (e.gravando) "Parar gravação" else "Gravar") }
                    Text("salvos: ${e.quadrosSalvos}", color = if (e.gravando) VERMELHO else Color.White, fontSize = 14.sp)
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for (r in MAPAS.keys) {
                    FilterChip(
                        selected = robo == r,
                        onClick = { robo = r; aoTrocarRobo(r) },
                        label = { Text(r) },
                        colors = FilterChipDefaults.filterChipColors(
                            containerColor = Color(0xAA000000),
                            labelColor = Color.White,
                        ),
                    )
                }
                Spacer(Modifier.weight(1f))
                if (fonte == "celular") {
                    OutlinedButton(
                        onClick = aoTrocarCamera,
                        colors = ButtonDefaults.outlinedButtonColors(
                            containerColor = Color(0xAA000000),
                            contentColor = Color.White,
                        ),
                    ) { Text("Trocar câmera") }
                }
            }
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Button(
                    onClick = aoParar,
                    colors = ButtonDefaults.buttonColors(containerColor = VERMELHO, contentColor = Color.White),
                    modifier = Modifier.weight(1f).height(68.dp),
                ) {
                    Text("PARAR", fontSize = 26.sp, fontWeight = FontWeight.Bold)
                }
                BotaoMenuFab(
                    expandido = menuAberto,
                    aoAlternar = { menuAberto = !menuAberto },
                )
            }
        }

        AcoesFabExpandidas(
            visivel = menuAberto,
            acoes = listOf(
                AcaoFab(
                    rotulo = "Configurar óculos",
                    icone = ICONE_OCULOS,
                    aoClicar = {
                        menuAberto = false
                        mostrarModalOculos = true
                    },
                ),
                AcaoFab(
                    rotulo = "Configurar câmera",
                    icone = ICONE_CAMERA,
                    aoClicar = {
                        menuAberto = false
                        mostrarModalCamera = true
                    },
                ),
                AcaoFab(
                    rotulo = if (mostrarQuadros) "Esconder Foto e Gravar" else "Foto e Gravar (apontar)",
                    icone = Icons.Default.Place,
                    aoClicar = {
                        menuAberto = false
                        mostrarQuadros = !mostrarQuadros
                    },
                ),
                AcaoFab(
                    rotulo = "Configurar ponte",
                    icone = Icons.Default.Settings,
                    aoClicar = {
                        menuAberto = false
                        mostrarModalPonte = true
                    },
                ),
            ),
            modifier = Modifier
                .align(Alignment.BottomEnd)
                .systemBarsPadding()
                .padding(end = 12.dp, bottom = 92.dp),
        )
    }

    if (mostrarModalOculos) {
        ModalOculos(
            estadoOculos = e.oculos,
            aoRegistrar = aoRegistrar,
            aoAtualizarOculos = aoAtualizarOculos,
            aoFechar = { mostrarModalOculos = false },
        )
    }

    if (mostrarModalCamera) {
        ModalCamera(
            fonteAtual = fonte,
            qualidadeAtual = qualidade,
            aoSelecionar = { novaFonte, novaQualidade ->
                fonte = novaFonte
                qualidade = novaQualidade
                mostrarModalCamera = false
                aoTrocarFonte(novaFonte, novaQualidade)
            },
            aoFechar = { mostrarModalCamera = false },
        )
    }

    if (mostrarModalPonte) {
        ModalPonte(
            enderecoAtual = endereco,
            estadoPonte = e.ponte,
            aoConectar = { url ->
                endereco = url
                mostrarModalPonte = false
                aoConectar(url)
            },
            aoFechar = { mostrarModalPonte = false },
        )
    }
}
