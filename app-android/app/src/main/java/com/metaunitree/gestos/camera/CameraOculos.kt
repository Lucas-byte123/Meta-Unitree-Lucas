package com.metaunitree.gestos.camera

import android.content.Context
import com.metaunitree.gestos.visao.TAG
import android.graphics.Bitmap
import android.os.SystemClock
import android.util.Log
import com.meta.wearable.dat.camera.Camera
import com.meta.wearable.dat.camera.addCamera
import com.meta.wearable.dat.camera.types.StreamConfiguration
import com.meta.wearable.dat.camera.types.VideoQuality
import com.meta.wearable.dat.core.Wearables
import com.meta.wearable.dat.core.selectors.AutoDeviceSelector
import com.meta.wearable.dat.core.session.DeviceSession
import com.meta.wearable.dat.core.session.DeviceSessionState
import com.meta.wearable.dat.core.types.DatResult
import com.meta.wearable.dat.core.types.Permission
import com.meta.wearable.dat.core.types.PermissionError
import com.meta.wearable.dat.core.types.PermissionStatus
import com.meta.wearable.dat.core.types.RegistrationState
import com.meta.wearable.dat.mockdevice.MockDeviceKit
import com.meta.wearable.dat.mockdevice.api.GlassesModel
import com.meta.wearable.dat.mockdevice.api.MockDeviceKitConfig
import com.meta.wearable.dat.mockdevice.api.camera.CameraFacing
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

// Resolução do vídeo dos óculos, com o nome que a tela mostra (ver `qualidade` no CameraOculos).
val QUALIDADES = linkedMapOf("baixa" to VideoQuality.LOW, "média" to VideoQuality.MEDIUM, "alta" to VideoQuality.HIGH)

/**
 * Câmera dos óculos Ray-Ban Meta pelo SDK Meta DAT 1.0.1.
 *
 * Caminho: registro no app Meta AI -> permissão de câmera -> sessão com os óculos ->
 * câmera -> stream de quadros I420 -> Bitmap. Com [falsos] = true, usa o MockDeviceKit
 * do SDK: óculos de mentira, já registrados e com permissão, que transmitem a câmera
 * traseira do celular. Serve para testar este caminho todo sem os óculos.
 *
 * [pedirPermissao] abre o pedido de permissão no app Meta AI (precisa da Activity).
 * [aoMudarEstado] recebe uma frase curta para mostrar na tela.
 * [qualidade]: LOW = 360x640 (testado em 05/11/2026), que basta para a mão e alivia o
 * Bluetooth. MEDIUM e HIGH servem para o apontar (tag mais longe); resolução e fps
 * delas ainda não foram medidos (docs/apontar.md, E1).
 */
class CameraOculos(
    private val context: Context,
    private val escopo: CoroutineScope,
    private val falsos: Boolean,
    private val pedirPermissao: suspend (Permission) -> PermissionStatus,
    private val qualidade: VideoQuality = VideoQuality.LOW,
    private val aoMudarEstado: (String) -> Unit,
) : FonteDeFrames {
    private var sessao: DeviceSession? = null
    @Volatile private var formatoAnotado = false
    private var camera: Camera? = null
    private val tarefas = mutableListOf<Job>()

    override fun iniciar(aoChegarFrame: (bitmap: Bitmap, tMs: Long) -> Unit) {
        parar()
        if (falsos) prepararOculosFalsos()
        tarefas += escopo.launch {
            // o estado do registro pode demorar um pouco para chegar (principalmente nos falsos)
            val registrado = withTimeoutOrNull(3000) {
                Wearables.registrationState.first { it == RegistrationState.REGISTERED }
            } != null
            if (!registrado) {
                aoMudarEstado("óculos: app não registrado no Meta AI (toque em Registrar)")
                return@launch
            }
            if (!verificarPermissaoCamera()) return@launch
            abrirSessao(aoChegarFrame)
        }
    }

    /**
     * A permissão ("Sempre permitir") fica nos óculos/Meta AI e é consultada via Bluetooth.
     * Logo após abrir o app, `Wearables.devices` ainda pode estar vazio ou desconectado; sem
     * esperar o dispositivo, `checkPermissionStatus` falha com NO_DEVICE/NO_DEVICE_WITH_CONNECTION
     * e um `.getOrNull()` abriria o Meta AI pedindo permissão à toa em todo reinício.
     */
    private suspend fun verificarPermissaoCamera(): Boolean {
        aoMudarEstado("óculos: procurando dispositivo...")
        val encontrouDispositivo = withTimeoutOrNull(ESPERA_DISPOSITIVO_MS) {
            Wearables.devices.first { it.isNotEmpty() }
        } != null
        if (!encontrouDispositivo) {
            Log.w(TAG, "nenhum óculos encontrado em ${ESPERA_DISPOSITIVO_MS} ms")
            aoMudarEstado("óculos: nenhum dispositivo encontrado (ligue os óculos / Bluetooth)")
            return false
        }

        val resultado = consultarPermissaoComEspera()
        var status: PermissionStatus? = null
        var erro: PermissionError? = null
        resultado.onSuccess { status = it }.onFailure { e, _ -> erro = e }

        Log.i(TAG, "checkPermissionStatus(CAMERA) -> status=$status erro=$erro")

        return when (status) {
            PermissionStatus.Granted -> true
            PermissionStatus.Denied -> {
                val resposta = pedirPermissao(Permission.CAMERA)
                if (resposta != PermissionStatus.Granted) {
                    aoMudarEstado("óculos: sem permissão de câmera no Meta AI")
                    false
                } else {
                    true
                }
            }
            null -> {
                aoMudarEstado("óculos: ${erro?.description ?: "erro ao checar permissão"}")
                false
            }
        }
    }

    private suspend fun consultarPermissaoComEspera(): DatResult<PermissionStatus, PermissionError> {
        val prazo = SystemClock.uptimeMillis() + ESPERA_CONEXAO_MS
        while (true) {
            val res = Wearables.checkPermissionStatus(Permission.CAMERA)
            val erro = res.errorOrNull()
            if (erro != PermissionError.NO_DEVICE && erro != PermissionError.NO_DEVICE_WITH_CONNECTION) {
                return res
            }
            if (SystemClock.uptimeMillis() >= prazo) return res
            aoMudarEstado("óculos: conectando...")
            delay(INTERVALO_TENTATIVA_MS)
        }
    }

    private fun abrirSessao(aoChegarFrame: (Bitmap, Long) -> Unit) {
        Wearables.createSession(AutoDeviceSelector())
            .onSuccess { s ->
                sessao = s
                // acompanhar antes de start(), para não perder nenhuma transição
                tarefas += escopo.launch { s.errors.collect { e -> aoMudarEstado("óculos: ${e.description}") } }
                tarefas += escopo.launch {
                    s.state.collect { estado ->
                        aoMudarEstado("óculos: sessão $estado")
                        when (estado) {
                            DeviceSessionState.STARTED -> if (camera == null) abrirCamera(s, aoChegarFrame)
                            DeviceSessionState.STOPPED -> camera = null
                            else -> {}
                        }
                    }
                }
                s.start()
            }
            .onFailure { e, _ -> aoMudarEstado("óculos: ${e.description}") }
    }

    private fun abrirCamera(s: DeviceSession, aoChegarFrame: (Bitmap, Long) -> Unit) {
        // 15 fps é o que o Android entrega pelo Bluetooth (docs/pesquisa.md).
        // compressVideo = false: quadros em I420.
        val config = StreamConfiguration(videoQuality = qualidade, frameRate = 15, compressVideo = false)
        s.addCamera(config)
            .onSuccess { c ->
                camera = c
                val stream = c.stream
                tarefas += escopo.launch { stream.state.collect { aoMudarEstado("óculos: stream $it") } }
                tarefas += escopo.launch { stream.errorStream.collect { aoMudarEstado("óculos: ${it.description}") } }
                tarefas += escopo.launch(Dispatchers.Default) {
                    stream.videoStream.collect { q ->
                        if (q.isCompressed) return@collect
                        val t = SystemClock.uptimeMillis()
                        if (!formatoAnotado) {
                            // I420 sem sobras ocupa largura x altura x 1,5 bytes; mais que isso indica linhas com folga
                            Log.i(TAG, "1º quadro dos óculos: ${q.width}x${q.height}, ${q.buffer.remaining()} bytes " +
                                "(I420 exato: ${q.width * q.height * 3 / 2})")
                            formatoAnotado = true
                        }
                        val bitmap = i420ParaBitmap(q.buffer, q.width, q.height)
                        if (bitmap == null) {
                            Log.w(TAG, "quadro dos óculos fora do I420 esperado: ${q.width}x${q.height}, ${q.buffer.remaining()} bytes")
                        } else {
                            aoChegarFrame(bitmap, t)
                        }
                    }
                }
                stream.start().onFailure { e, _ -> aoMudarEstado("óculos: ${e.description}") }
            }
            .onFailure { e, _ -> aoMudarEstado("óculos: ${e.description}") }
    }

    /** Óculos de mentira do SDK: registrados, com permissão, ligados, no rosto, com a câmera traseira. */
    private fun prepararOculosFalsos() {
        val kit = MockDeviceKit.getInstance(context)
        if (!kit.isEnabled) kit.enable(MockDeviceKitConfig(true, true))
        if (kit.pairedDevices.isNotEmpty()) return
        kit.pairGlasses(GlassesModel.RAYBAN_META)
            .onSuccess { oculos ->
                oculos.powerOn()
                oculos.unfold()
                oculos.don()
                oculos.services.camera.setCameraFeed(CameraFacing.BACK)
            }
            .onFailure { e, _ -> aoMudarEstado("óculos falsos: ${e.description}") }
    }

    companion object {
        private const val ESPERA_DISPOSITIVO_MS = 5000L
        private const val ESPERA_CONEXAO_MS = 5000L
        private const val INTERVALO_TENTATIVA_MS = 300L

        /** Desliga os óculos falsos (eles usam a câmera traseira e disputam com o CameraX). */
        fun desligarFalsos(context: Context) {
            val kit = MockDeviceKit.getInstance(context)
            if (kit.isEnabled) kit.disable()
        }
    }

    override fun parar() {
        tarefas.forEach { it.cancel() }
        tarefas.clear()
        // parar a câmera solta o recurso; sem isso, o próximo addCamera falha
        camera?.stop()
        camera = null
        sessao?.stop()
        sessao = null
    }
}
