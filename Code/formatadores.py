from __future__ import annotations

import math
from datetime import datetime


def parse_numero_br(texto: str) -> float:
    """Converte '1.250,5', '1250,5' ou '1250.5' para float finito."""
    if not isinstance(texto, str):
        raise ValueError("Valor numérico inválido.")

    limpo = texto.strip().replace("R$", "").replace(" ", "")
    if not limpo:
        raise ValueError("Campo numérico vazio.")

    if limpo.lower() in {"nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"}:
        raise ValueError("Valor numérico deve ser finito.")

    if "," in limpo and "." in limpo:
        if limpo.rfind(",") > limpo.rfind("."):
            limpo = limpo.replace(".", "").replace(",", ".")
        else:
            limpo = limpo.replace(",", "")
    elif "," in limpo:
        limpo = limpo.replace(",", ".")

    if limpo.count(".") > 1:
        raise ValueError("Formato numérico inválido.")

    valor = float(limpo)
    if not math.isfinite(valor):
        raise ValueError("Valor numérico deve ser finito.")
    return valor


def fmt_brl(valor: float) -> str:
    """Formata float para moeda brasileira (ex.: 'R$ 1.250,50' ou '-R$ 1.250,50')."""
    num = float(valor)
    if not math.isfinite(num):
        return "R$ 0,00"
    sinal = "-" if num < 0 else ""
    absoluto = abs(num)
    formatado = f"{absoluto:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{sinal}R$ {formatado}"


def fmt_litros(qtd: float) -> str:
    """Formata quantidade/litros no padrão brasileiro com até 3 casas decimais."""
    valor = float(qtd)
    if not math.isfinite(valor):
        return "0"
    if abs(valor) < 1e-12:
        valor = 0.0
    if valor.is_integer():
        return f"{int(valor):,}".replace(",", ".")
    texto = f"{valor:,.3f}".rstrip("0").rstrip(".")
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_data_hora(iso_str: str) -> str:
    """Converte timestamp ISO-8601 para 'dd/mm/YYYY HH:MM:SS' no fuso local."""
    if not iso_str:
        return "-"
    try:
        dt = datetime.fromisoformat(iso_str).astimezone()
        return dt.strftime("%d/%m/%Y %H:%M:%S")
    except ValueError:
        return iso_str


def fmt_tipo_mov(tipo: str) -> str:
    """Traduz o código interno do evento de movimentação para exibição na UI."""
    mapa = {
        "entrada": "Entrada",
        "saida": "Saída",
        "alteracao_preco": "Alteração de Preço",
    }
    chave = " ".join(str(tipo).strip().lower().split())
    return mapa.get(chave, tipo or "-")
