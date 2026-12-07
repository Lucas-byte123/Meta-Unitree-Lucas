package com.metaunitree.gestos

import android.Manifest
import com.metaunitree.gestos.camera.CameraCelular
import com.metaunitree.gestos.camera.CameraOculos
import com.metaunitree.gestos.camera.FonteDeFrames
import com.metaunitree.gestos.camera.QUALIDADES
import com.metaunitree.gestos.dados.GravadorQuadros
import com.metaunitree.gestos.dados.RegistroCsv
import com.metaunitree.gestos.rede.ClientePonte
import com.metaunitree.gestos.tela.AMARELO
import com.metaunitree.gestos.tela.EstadoTela
import com.metaunitree.gestos.tela.FONTES
import com.metaunitree.gestos.tela.Tela
import com.metaunitree.gestos.tela.VERDE
import com.metaunitree.gestos.tela.VERMELHO
import com.metaunitree.gestos.visao.FiltroGesto
import com.metaunitree.gestos.visao.Leitura
import com.metaunitree.gestos.visao.MAPAS
import com.metaunitree.gestos.visao.ReconhecedorGesto
import com.metaunitree.gestos.visao.TAG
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
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.getValue
import androidx.compose.ui.graphics.Color
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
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
        r.onFailure { e, _ -> Log.w(TAG, "permissão dos óculos falhou: $e (${e.description})") }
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
                    qualidadeInicial = qualidadeEscolhida(),
                    aoTrocarFonte = { f, q ->
                        prefs.edit().putString("fonte", f).putString("qualidade", q).apply()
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
