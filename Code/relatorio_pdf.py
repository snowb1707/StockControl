from __future__ import annotations

import math
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from formatadores import fmt_brl, fmt_litros


def texto_pdf_seguro(texto: Any) -> str:
    """Converte caracteres fora do padrão latin-1 para evitar erro em fontes padrão do FPDF."""
    return str(texto).encode("latin-1", "replace").decode("latin-1")


def encontrar_fontes_ttf_windows() -> tuple[Path | None, Path | None]:
    if sys.platform != "win32":
        return None, None
    fonts_dir = Path("C:/Windows/Fonts")
    pares = [
        (fonts_dir / "arial.ttf", fonts_dir / "arialbd.ttf"),
        (fonts_dir / "segoeui.ttf", fonts_dir / "segoeuib.ttf"),
        (fonts_dir / "calibri.ttf", fonts_dir / "calibrib.ttf"),
    ]
    for regular, bold in pares:
        if regular.exists():
            return regular, bold if bold.exists() else regular
    return None, None


def _to_float_seguro(valor: Any) -> float:
    try:
        num = float(valor)
    except (TypeError, ValueError):
        return 0.0
    return num if math.isfinite(num) else 0.0


def exportar_relatorio_estoque_pdf(
    itens: list[dict[str, Any]],
    caminho_arquivo: str | Path,
) -> dict[str, Any]:
    """Gera o relatório completo em PDF (A4 paisagem) com altura dinâmica para evitar cortes."""
    from fpdf import FPDF

    ordenados = sorted(
        itens,
        key=lambda i: (str(i.get("nome", "")).lower(), str(i.get("codigo", "")).lower()),
    )
    ttf_reg, ttf_bold = encontrar_fontes_ttf_windows()

    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    usar_ttf = False
    if ttf_reg is not None and ttf_bold is not None:
        try:
            pdf.add_font("AppFont", "", str(ttf_reg))
            pdf.add_font("AppFont", "B", str(ttf_bold))
            usar_ttf = True
        except Exception:
            usar_ttf = False

    fam = "AppFont" if usar_ttf else "Helvetica"

    def fmt_txt(val: Any) -> str:
        return str(val) if usar_ttf else texto_pdf_seguro(val)

    def estimar_linhas(texto: str, largura_mm: float, tamanho_pt: float = 9.0) -> int:
        limpo = fmt_txt(texto)
        if not limpo:
            return 1
        largura_util = max(largura_mm - 2.4, 1.0)
        pdf.set_font(fam, "", tamanho_pt)
        total_linhas = 0
        for parte in limpo.splitlines() or [limpo]:
            if not parte:
                total_linhas += 1
                continue
            try:
                largura_texto = float(pdf.get_string_width(parte))
            except Exception:
                largura_texto = len(parte) * (tamanho_pt * 0.24)
            total_linhas += max(1, math.ceil(largura_texto / largura_util))
        return total_linhas

    margem_esq = 12.0
    margem_inf = 16.0
    altura_pagina = 210.0

    colunas = [
        ("SKU", 28.0, "C"),
        ("Produto", 96.0, "L"),
        ("Categoria", 44.0, "C"),
        ("Qtd / Litros", 33.0, "R"),
        ("Preço Unit.", 34.0, "R"),
        ("Subtotal", 38.0, "R"),
    ]
    largura_total = sum(c[1] for c in colunas)

    def desenhar_rodape_pagina() -> None:
        pdf.set_xy(margem_esq, altura_pagina - 10.0)
        pdf.set_font(fam, "", 8)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(largura_total, 5, fmt_txt(f"Página {pdf.page_no()}"), align="R")

    def desenhar_cabecalho_tabela() -> None:
        pdf.set_xy(margem_esq, pdf.get_y())
        pdf.set_fill_color(15, 41, 66)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font(fam, "B", 9)
        for titulo, largura, alinhamento in colunas:
            pdf.cell(largura, 8, fmt_txt(titulo), border=1, align=alinhamento, fill=True)
        pdf.ln(8)

    pdf.set_fill_color(10, 25, 47)
    pdf.rect(0, 0, 297, 24, "F")
    pdf.set_xy(margem_esq, 6)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(fam, "B", 16)
    pdf.cell(0, 7, fmt_txt("StockControl - Relatório Completo de Itens"), ln=True)

    pdf.set_x(margem_esq)
    pdf.set_font(fam, "", 9)
    pdf.set_text_color(147, 197, 253)
    gerado_em = datetime.now().strftime("%d/%m/%Y %H:%M")
    pdf.cell(0, 5, fmt_txt(f"Gerado em: {gerado_em} | Total de SKUs: {len(ordenados)}"), ln=True)

    pdf.set_y(30)
    desenhar_cabecalho_tabela()

    total_qtd = 0.0
    total_valor = 0.0
    zerados = 0
    altura_linha_texto = 4.8

    for idx, item in enumerate(ordenados):
        qtd = _to_float_seguro(item.get("quantidade", 0.0))
        preco = _to_float_seguro(item.get("preco", 0.0))
        subtotal = qtd * preco
        total_qtd += qtd
        total_valor += subtotal

        nome = str(item.get("nome", ""))
        categoria = str(item.get("categoria", ""))
        valores = [
            str(item.get("codigo", "")),
            nome,
            categoria,
            fmt_litros(qtd),
            fmt_brl(preco),
            fmt_brl(subtotal),
        ]

        linhas_nome = estimar_linhas(nome, colunas[1][1], 9.0)
        linhas_cat = estimar_linhas(categoria, colunas[2][1], 9.0)
        altura_linha = max(7.2, max(linhas_nome, linhas_cat) * altura_linha_texto + 2.2)

        if pdf.get_y() + altura_linha > altura_pagina - margem_inf:
            desenhar_rodape_pagina()
            pdf.add_page()
            pdf.set_y(14)
            desenhar_cabecalho_tabela()

        if qtd <= 0:
            zerados += 1
            fill_rgb = (254, 242, 242)
            text_rgb = (185, 28, 28)
            fill = True
        elif idx % 2 == 1:
            fill_rgb = (241, 245, 249)
            text_rgb = (15, 23, 42)
            fill = True
        else:
            fill_rgb = (255, 255, 255)
            text_rgb = (15, 23, 42)
            fill = False

        y_topo = pdf.get_y()
        x_cursor = margem_esq
        pdf.set_font(fam, "", 9)
        pdf.set_text_color(*text_rgb)
        pdf.set_fill_color(*fill_rgb)

        for col_idx, (val, (_, largura, alinhamento)) in enumerate(zip(valores, colunas)):
            pdf.rect(x_cursor, y_topo, largura, altura_linha, "DF" if fill else "D")
            if col_idx in (1, 2):
                pdf.set_xy(x_cursor + 1.2, y_topo + 1.1)
                pdf.multi_cell(largura - 2.4, altura_linha_texto, fmt_txt(val), border=0, align=alinhamento)
            else:
                pdf.set_xy(x_cursor, y_topo)
                pdf.cell(largura, altura_linha, fmt_txt(val), border=0, align=alinhamento)
            x_cursor += largura

        pdf.set_y(y_topo + altura_linha)

    if pdf.get_y() + 14 > altura_pagina - margem_inf:
        desenhar_rodape_pagina()
        pdf.add_page()
        pdf.set_y(16)
    else:
        pdf.ln(4)

    pdf.set_x(margem_esq)
    pdf.set_font(fam, "B", 10)
    pdf.set_text_color(15, 23, 42)
    pdf.set_fill_color(219, 234, 254)
    resumo = (
        f"Resumo Geral  |  SKUs: {len(ordenados)}  |  Sem estoque (0): {zerados}  |  "
        f"Qtd / Litros totais: {fmt_litros(total_qtd)}  |  Valor total: {fmt_brl(total_valor)}"
    )
    pdf.cell(largura_total, 9, fmt_txt(resumo), border=1, align="C", fill=True)
    desenhar_rodape_pagina()

    destino = Path(caminho_arquivo)
    destino.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(destino))

    return {
        "skus": len(ordenados),
        "zerados": zerados,
        "total_qtd": total_qtd,
        "total_valor": total_valor,
        "arquivo": str(destino),
    }
