package com.metaunitree.gestos.dados

import android.content.Context
import android.graphics.Bitmap
import android.util.Log
import com.metaunitree.gestos.visao.TAG
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

/** O que fazer com um quadro: nada, salvar como foto ou como parte da gravação. */
enum class Salvar { FOTO, GRAVACAO }

/**
 * Decide quais quadros salvar. Sem Android, para os testes: um pedido de foto salva o
 * próximo quadro; gravando, salva um quadro a cada [intervaloMs].
 */
class DecisorQuadros(private val intervaloMs: Long = 190) { // ~5 fps com quadros a 15 fps (66 ms)
    @Volatile var gravando = false
        private set
    private var fotoPedida = false
    private var ultimo: Long? = null

    @Synchronized fun pedirFoto() {
        fotoPedida = true
    }

    /** Liga ou desliga a gravação. Devolve se ficou gravando. */
    @Synchronized fun alternarGravacao(): Boolean {
        gravando = !gravando
        ultimo = null
        return gravando
    }

    @Synchronized fun desligar() {
        gravando = false
        fotoPedida = false
    }

    /** Para o quadro com horário [tMs]: salvar ou não. Consome o pedido de foto. */
    @Synchronized fun decidir(tMs: Long): Salvar? {
        if (fotoPedida) {
            fotoPedida = false
            return Salvar.FOTO
        }
        val anterior = ultimo
        if (gravando && (anterior == null || tMs - anterior >= intervaloMs)) {
            ultimo = tMs
            return Salvar.GRAVACAO
        }
        return null
    }
}

/**
 * Salva quadros em PNG para o apontar (docs/apontar.md) em
 * /sdcard/Android/data/com.metaunitree.gestos/files/quadros/, para puxar com adb pull.
 *
 * Fotos (calibração) vão para fotos_<início do app>_<largura>x<altura>/; cada gravação,
 * para gravacao_<início>_<largura>x<altura>/. A resolução no nome garante uma pasta por
 * calibração. O arquivo se chama q_<t_ms>.png, a hora que o apontar_quadros.py lê, e cada
 * pasta tem um quadros.csv com arquivo, t_ms, largura e altura.
 */
class GravadorQuadros(context: Context, private val aoSalvar: (Int) -> Unit) {
    private val raiz = File(context.getExternalFilesDir(null), "quadros")
    private val decisor = DecisorQuadros()
    private val fila = Executors.newSingleThreadExecutor()
    private val ocupado = AtomicBoolean(false)
    private val salvos = AtomicInteger(0)
    private val inicioDoApp = agora()
    @Volatile private var inicioDaGravacao = agora()

    val gravando get() = decisor.gravando

    fun foto() = decisor.pedirFoto()

    fun alternarGravacao(): Boolean {
        val ligou = decisor.alternarGravacao()
        if (ligou) inicioDaGravacao = agora()
        return ligou
    }

    fun desligar() = decisor.desligar()

    /** Chamado a cada quadro. Se o anterior ainda está sendo gravado, pula este (e não perde a foto). */
    fun talvezSalvar(bitmap: Bitmap, tMs: Long) {
        if (ocupado.get()) return
        val tipo = decisor.decidir(tMs) ?: return
        if (!ocupado.compareAndSet(false, true)) return
        val copia = bitmap.copy(Bitmap.Config.ARGB_8888, false)
        val prefixo = if (tipo == Salvar.FOTO) "fotos_$inicioDoApp" else "gravacao_$inicioDaGravacao"
        fila.execute {
            try {
                val pasta = File(raiz, "${prefixo}_${copia.width}x${copia.height}").apply { mkdirs() }
                val nome = "q_$tMs.png"
                FileOutputStream(File(pasta, nome)).use { copia.compress(Bitmap.CompressFormat.PNG, 100, it) }
                val csv = File(pasta, "quadros.csv")
                if (!csv.exists()) csv.writeText("arquivo,t_ms,largura,altura\n")
                csv.appendText("$nome,$tMs,${copia.width},${copia.height}\n")
                aoSalvar(salvos.incrementAndGet())
            } catch (e: IOException) {
                Log.w(TAG, "não salvou o quadro: ${e.message}")
            } finally {
                copia.recycle()
                ocupado.set(false)
            }
        }
    }

    private fun agora() = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date())
}
