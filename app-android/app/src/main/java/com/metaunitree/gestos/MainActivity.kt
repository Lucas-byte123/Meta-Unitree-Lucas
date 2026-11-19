package com.metaunitree.gestos

import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.SystemClock
import android.util.Log
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Canvas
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
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
import com.meta.wearable.dat.camera.types.VideoQuality
import com.meta.wearable.dat.core.Wearables
import com.meta.wearable.dat.core.types.Permission
import com.meta.wearable.dat.core.types.PermissionStatus
import com.meta.wearable.dat.core.types.DeviceCompatibility
import com.meta.wearable.dat.core.types.RegistrationState
import kotlinx.coroutines.CancellableContinuation
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlin.coroutines.resume
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update

private val VERDE = Color(0xFF50C850)
private val VERMELHO = Color(0xFFE63C3C)
private val AMARELO = Color(0xFFFFC800)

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
    val quadro: android.graphics.Bitmap? = null, // último quadro dos óculos (no celular, a tela usa o PreviewView)
    val gravando: Boolean = false,    // salvando quadros para o apontar (GravadorQuadros)
    val quadrosSalvos: Int = 0,
)

// De onde vêm os quadros: câmera do celular, óculos, ou óculos falsos do SDK (câmera do celular passando pelo SDK).
val FONTES = listOf("celular", "óculos", "falsos")

// Resolução do vídeo dos óculos. Baixa (360x640) basta para a mão; média e alta são para o apontar.
val QUALIDADES = linkedMapOf("baixa" to VideoQuality.LOW, "média" to VideoQuality.MEDIUM, "alta" to VideoQuality.HIGH)

class MainActivity : ComponentActivity() {
    private val estado = MutableStateFlow(EstadoTela())
    private lateinit var preview: PreviewView
    private lateinit var camera: CameraCelular
    private var fonte: FonteDeFrames? = null
    private var sdkOculosPronto = false
    private lateinit var cliente: ClientePonte
    private var reconhecedor: ReconhecedorGesto? = null
    private val prefs by lazy { getSharedPreferences("gestos", MODE_PRIVATE) }
    private val registro by lazy { RegistroCsv(this) }
    private val gravador by lazy { GravadorQuadros(this) { n -> estado.update { it.copy(quadrosSalvos = n) } } }

    @Volatile private var filtro = FiltroGesto(MAPAS.getValue("go2"))
    private var ultimoHeartbeat = 0L
    private var quadrosNoSegundo = 0
    private var inicioDoSegundo = 0L

    // câmera para o CameraX e para os óculos falsos; Bluetooth para o SDK dos óculos
    private val pedirPermissoes = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        // o resultado só traz o que foi pedido agora; a câmera pode já estar liberada de antes
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            iniciar()
        } else {
            mostrar("sem permissão de câmera", VERMELHO)
        }
    }

    // Permissão de câmera dos óculos: quem concede é o app Meta AI.
    private var esperaPermissao: CancellableContinuation<PermissionStatus>? = null
    private val travaPermissao = Mutex()
    private val pedirPermissaoOculos = registerForActivityResult(Wearables.RequestPermissionContract()) { r ->
        esperaPermissao?.resume(r.getOrDefault(PermissionStatus.Denied))
        esperaPermissao = null
    }

    private suspend fun pedirPermissaoOculos(p: Permission): PermissionStatus = travaPermissao.withLock {
        suspendCancellableCoroutine { c ->
            esperaPermissao = c
            c.invokeOnCancellation { esperaPermissao = null }
            pedirPermissaoOculos.launch(p)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        filtro = FiltroGesto(MAPAS.getValue(robo()))
        preview = PreviewView(this)
        camera = CameraCelular(this, this, preview)
        cliente = ClientePonte(
            aoMudarEstado = { e -> estado.update { it.copy(ponte = e) } },
            aoResponder = { r ->
                Log.i(TAG, "ponte: $r")
                if (r.ok) mostrar("${r.acao}: ok", VERDE) else mostrar("recusado: ${r.erro}", VERMELHO)
            },
        )
        setContent {
            MaterialTheme(colorScheme = darkColorScheme()) {
                val e by estado.collectAsStateWithLifecycle()
                Tela(
                    e = e,
                    preview = preview,
                    enderecoInicial = endereco(),
                    roboInicial = robo(),
                    aoConectar = { url ->
                        prefs.edit().putString("endereco", url).apply()
                        cliente.conectar(url)
                    },
                    aoTrocarRobo = { r ->
                        prefs.edit().putString("robo", r).apply()
                        filtro = FiltroGesto(MAPAS.getValue(r))
                    },
                    aoTrocarCamera = {
                        camera.traseira = !camera.traseira
                        if (reconhecedor != null && fonteEscolhida() == "celular") camera.iniciar(::aoChegarFrame)
                    },
                    fonteInicial = fonteEscolhida(),
                    aoTrocarFonte = { f ->
                        prefs.edit().putString("fonte", f).apply()
                        if (reconhecedor != null) trocarFonte()
                    },
                    aoRegistrar = {
                        // Só registra se ainda não estiver registrado. Na issue
                        // meta-wearables-dat-android#192, a Meta recomenda isso: registrar de novo
                        // com o app já registrado foi ligado a sessões recusadas pelos óculos.
                        if (prepararSdkOculos()) {
                            if (Wearables.registrationState.value == RegistrationState.REGISTERED) {
                                estado.update { it.copy(oculos = "óculos: já registrado (não precisa registrar de novo)") }
                            } else {
                                Wearables.startRegistration(this)
                            }
                        }
                    },
                    aoAtualizarOculos = { atualizarOculos() },
                    qualidadeInicial = qualidadeEscolhida(),
                    aoTrocarQualidade = { q ->
                        prefs.edit().putString("qualidade", q).apply()
                        if (reconhecedor != null && fonteEscolhida() != "celular") trocarFonte()
                    },
                    aoFoto = { gravador.foto() },
                    aoGravar = {
                        val ligou = gravador.alternarGravacao()
                        estado.update { it.copy(gravando = ligou) }
                    },
                    aoParar = {
                        // não depende de gesto: manda parar direto
                        if (cliente.acao("parar")) mostrar("parar enviado", AMARELO)
                        else mostrar("parar: sem conexão com a ponte", VERMELHO)
                    },
                )
            }
        }
    }

    override fun onStart() {
        super.onStart()
        val faltando = listOf(Manifest.permission.CAMERA, Manifest.permission.BLUETOOTH_CONNECT)
            .filter { ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED }
        if (faltando.isEmpty()) iniciar() else pedirPermissoes.launch(faltando.toTypedArray())
    }

    // App fora da tela não comanda nada: fecha a conexão e a ponte para o robô.
    override fun onStop() {
        super.onStop()
        fonte?.parar()
        fonte = null
        cliente.desconectar()
        reconhecedor?.fechar()
        reconhecedor = null
        registro.fechar()
        gravador.desligar()
        estado.update { it.copy(gravando = false) }
    }

    private fun iniciar() {
        if (reconhecedor != null) return
        registro.abrir()
        reconhecedor = ReconhecedorGesto(this, ::aoLer)
        trocarFonte()
        cliente.conectar(endereco())
    }

    /** Para a fonte atual e liga a escolhida. */
    private fun trocarFonte() {
        fonte?.parar()
        val f = fonteEscolhida()
        estado.update { it.copy(fonte = f, quadro = null, oculos = "", maos = emptyList(), fps = 0) }
        // os falsos usam a câmera traseira por dentro do SDK: fora do modo "falsos", ficam desligados
        if (f != "falsos" && sdkOculosPronto) CameraOculos.desligarFalsos(this)
        fonte = when (f) {
            "celular" -> camera
            else -> {
                if (!prepararSdkOculos()) return
                val qualidade = QUALIDADES.getValue(qualidadeEscolhida())
                CameraOculos(this, lifecycleScope, falsos = f == "falsos", ::pedirPermissaoOculos, qualidade) { e ->
                    Log.i(TAG, e)
                    estado.update { it.copy(oculos = e) }
                }
            }
        }
        fonte?.iniciar(::aoChegarFrame)
    }

    /** O SDK dos óculos é iniciado uma vez por processo, depois da permissão de Bluetooth. */
    private fun prepararSdkOculos(): Boolean {
        if (sdkOculosPronto) return true
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED) {
            estado.update { it.copy(oculos = "óculos: sem permissão de Bluetooth") }
            return false
        }
        Wearables.initialize(this) // uma segunda chamada só devolve ALREADY_INITIALIZED
        sdkOculosPronto = true
        diagnosticarOculos()
        return true
    }

    /**
     * Anota no log (tag "gestos") o que o SDK sabe dos óculos: registro, Developer Mode e,
     * para cada óculos, firmware, compatibilidade e conexão. Como o app de exemplo da Meta,
     * avisa na tela quando a compatibilidade pede atualização.
     */
    private fun diagnosticarOculos() {
        Log.i(TAG, "diagnóstico: isDevMode=${Wearables.isDevMode}")
        lifecycleScope.launch {
            Wearables.registrationState.collect { Log.i(TAG, "diagnóstico: registro=$it") }
        }
        val acompanhados = mutableSetOf<Any>()
        lifecycleScope.launch {
            Wearables.devices.collect { ids ->
                Log.i(TAG, "diagnóstico: ${ids.size} óculos conhecidos pelo SDK")
                for (id in ids) {
                    if (!acompanhados.add(id)) continue
                    val metadados = Wearables.devicesMetadata[id] ?: continue
                    lifecycleScope.launch {
                        metadados.collect { d ->
                            Log.i(TAG, "diagnóstico: óculos '${d.name}' tipo=${d.deviceType} firmware=${d.firmwareInfo} " +
                                "compatibilidade=${d.compatibility} conexão=${d.linkState} bateria=${d.batteryLevel}")
                            when (d.compatibility) {
                                DeviceCompatibility.DEVICE_UPDATE_REQUIRED ->
                                    estado.update { it.copy(oculos = "óculos: firmware precisa de atualização (toque em Atualizar)") }
                                DeviceCompatibility.SDK_UPDATE_REQUIRED ->
                                    estado.update { it.copy(oculos = "óculos: o SDK do app é velho para estes óculos") }
                                else -> {}
                            }
                        }
                    }
                }
            }
        }
    }

    /**
     * Para o erro DAT_APP_ON_THE_GLASSES_UPDATE_REQUIRED: abre no Meta AI a atualização do
     * app do SDK que roda nos óculos (não é o firmware). Se não der, abre a do firmware.
     */
    private fun atualizarOculos() {
        if (!prepararSdkOculos()) return
        Wearables.openDATGlassesAppUpdate(this)
            .onSuccess { Log.i(TAG, "diagnóstico: abriu a atualização do app dos óculos") }
            .onFailure { e, _ ->
                Log.w(TAG, "diagnóstico: openDATGlassesAppUpdate falhou: ${e.description}; tentando o firmware")
                Wearables.openFirmwareUpdate(this)
                    .onSuccess { Log.i(TAG, "diagnóstico: abriu a atualização de firmware") }
                    .onFailure { e2, _ ->
                        Log.w(TAG, "diagnóstico: openFirmwareUpdate falhou: ${e2.description}")
                        estado.update { it.copy(oculos = "óculos: não abriu a atualização (${e.description})") }
                    }
            }
    }

    private fun aoChegarFrame(bitmap: android.graphics.Bitmap, tMs: Long) {
        // no celular, o PreviewView já mostra a câmera; dos óculos, a tela mostra o próprio quadro
        if (fonte !== camera) estado.update { it.copy(quadro = bitmap) }
        gravador.talvezSalvar(bitmap, tMs)
        reconhecedor?.reconhecer(bitmap, tMs)
    }

    /** Roda na thread do MediaPipe, uma vez por frame processado. */
    private fun aoLer(l: Leitura) {
        val f = filtro
        val acao = f.atualizar(l.gesto, l.confianca, l.tMs)
        registro.escrever(l, acao)
        if (acao != null) {
            Log.i(TAG, "${l.gesto} -> $acao")
            if (!cliente.acao(acao)) mostrar("$acao (sem ponte)", AMARELO)
        }
        // heartbeat sai daqui, do processamento dos frames: se a câmera ou o MediaPipe
        // travar, ele para junto e a ponte para o robô
        val agora = SystemClock.uptimeMillis()
        if (agora - ultimoHeartbeat >= HEARTBEAT_MS) {
            cliente.heartbeat()
            ultimoHeartbeat = agora
        }

        quadrosNoSegundo++
        val fps = if (agora - inicioDoSegundo >= 1000) {
            val v = (quadrosNoSegundo * 1000 / (agora - inicioDoSegundo).coerceAtLeast(1)).toInt()
            quadrosNoSegundo = 0
            inicioDoSegundo = agora
            v
        } else null

        val valido = f.vale(l.gesto, l.confianca)
        val texto = when {
            l.gesto != null -> "%s %.2f".format(l.gesto, l.confianca)
            l.temMao -> "mão sem gesto"
            else -> "sem mão"
        }
        estado.update {
            it.copy(
                gesto = texto,
                acaoDoGesto = l.gesto?.let { g -> f.mapa[g] },
                gestoValido = valido,
                progresso = f.progresso(l.tMs),
                fps = fps ?: it.fps,
                maos = l.maos,
                larguraImagem = l.largura,
                alturaImagem = l.altura,
                espelhar = fonte === camera && !camera.traseira,
            )
        }
    }

    private fun mostrar(texto: String, cor: Color) = estado.update { it.copy(ultima = texto, corUltima = cor) }

    // padrão: localhost, que chega no laptop pelo cabo com `adb reverse tcp:8765 tcp:8765`
    private fun endereco() = prefs.getString("endereco", "ws://localhost:8765")!!
    private fun robo() = prefs.getString("robo", "go2")!!
    private fun fonteEscolhida() = prefs.getString("fonte", "celular")!!.takeIf { it in FONTES } ?: "celular"
    private fun qualidadeEscolhida() = prefs.getString("qualidade", "baixa")!!.takeIf { it in QUALIDADES } ?: "baixa"

    companion object {
        const val HEARTBEAT_MS = 100L
    }
}

@Composable
private fun Tela(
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
    qualidadeInicial: String,
    aoTrocarQualidade: (String) -> Unit,
    aoFoto: () -> Unit,
    aoGravar: () -> Unit,
    aoParar: () -> Unit,
) {
    var endereco by remember { mutableStateOf(enderecoInicial) }
    var robo by remember { mutableStateOf(roboInicial) }
    var fonte by remember { mutableStateOf(fonteInicial) }
    var qualidade by remember { mutableStateOf(qualidadeInicial) }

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
            Text("ponte: ${e.ponte}   ${e.fps} fps$resolucao", color = Color.White, fontSize = 14.sp)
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
            // apontar (docs/apontar.md): resolução dos óculos e quadros salvos para o PC
            if (fonte != "celular") {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for (q in QUALIDADES.keys) {
                        FilterChip(selected = qualidade == q, onClick = { qualidade = q; aoTrocarQualidade(q) }, label = { Text(q) })
                    }
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = aoFoto) { Text("Foto") }
                OutlinedButton(onClick = aoGravar) { Text(if (e.gravando) "Parar gravação" else "Gravar") }
                Text("salvos: ${e.quadrosSalvos}", color = if (e.gravando) VERMELHO else Color.White, fontSize = 14.sp)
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

// Ligações entre os 21 pontos da mão do MediaPipe (punho = 0, pontas dos dedos = 4, 8, 12, 16, 20).
private val LIGACOES_MAO = listOf(
    0 to 1, 1 to 2, 2 to 3, 3 to 4,
    0 to 5, 5 to 6, 6 to 7, 7 to 8,
    5 to 9, 9 to 10, 10 to 11, 11 to 12,
    9 to 13, 13 to 14, 14 to 15, 15 to 16,
    13 to 17, 17 to 18, 18 to 19, 19 to 20, 0 to 17,
)

/** Desenha a mão que o MediaPipe vê, por cima da câmera. Verde quando o gesto vale. */
@Composable
private fun Esqueleto(e: EstadoTela, cor: Color) {
    if (e.maos.isEmpty() || e.larguraImagem == 0) return
    Canvas(Modifier.fillMaxSize()) {
        // a pré-visualização preenche a tela cortando as bordas (FILL_CENTER); a mesma conta aqui
        val escala = maxOf(size.width / e.larguraImagem, size.height / e.alturaImagem)
        val dx = (size.width - e.larguraImagem * escala) / 2
        val dy = (size.height - e.alturaImagem * escala) / 2
        fun ponto(p: PontoMao): Offset {
            val x = p.x * e.larguraImagem * escala + dx
            return Offset(if (e.espelhar) size.width - x else x, p.y * e.alturaImagem * escala + dy)
        }
        for (mao in e.maos) {
            if (mao.size < 21) continue
            for ((a, b) in LIGACOES_MAO) drawLine(cor, ponto(mao[a]), ponto(mao[b]), strokeWidth = 6f)
            for (p in mao) drawCircle(Color.White, radius = 9f, center = ponto(p))
        }
    }
}
