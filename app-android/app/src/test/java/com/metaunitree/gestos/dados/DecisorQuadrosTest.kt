package com.metaunitree.gestos.dados

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DecisorQuadrosTest {
    @Test
    fun parado_nao_salva_nada() {
        val d = DecisorQuadros()
        assertTrue((0L..1000L step 66).all { d.decidir(it) == null })
    }

    @Test
    fun foto_salva_so_o_proximo_quadro() {
        val d = DecisorQuadros()
        d.pedirFoto()
        assertEquals(Salvar.FOTO, d.decidir(100))
        assertNull(d.decidir(166))
    }

    @Test
    fun gravando_salva_uns_5_quadros_por_segundo() {
        val d = DecisorQuadros()
        assertTrue(d.alternarGravacao())
        val salvos = (0L until 1000L step 66).filter { d.decidir(it) == Salvar.GRAVACAO }
        assertEquals(listOf(0L, 198L, 396L, 594L, 792L, 990L), salvos)
    }

    @Test
    fun foto_tem_prioridade_durante_a_gravacao() {
        val d = DecisorQuadros(intervaloMs = 200)
        d.alternarGravacao()
        assertEquals(Salvar.GRAVACAO, d.decidir(0))
        d.pedirFoto()
        assertEquals(Salvar.FOTO, d.decidir(66))
        assertEquals(Salvar.GRAVACAO, d.decidir(200))
    }

    @Test
    fun desligar_para_a_gravacao_e_esquece_a_foto() {
        val d = DecisorQuadros()
        d.alternarGravacao()
        d.pedirFoto()
        d.desligar()
        assertFalse(d.gravando)
        assertNull(d.decidir(1000))
    }
}
