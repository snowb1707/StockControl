from __future__ import annotations

import json
import math
import os
import re
import sys
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _pasta_base_repositorio() -> Path:
    """Retorna a pasta do executável quando empacotado (PyInstaller) ou a pasta do módulo."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


_PASTA_PADRAO = _pasta_base_repositorio()
CAMINHO_PADRAO = _PASTA_PADRAO / "estoque.json"
CAMINHO_MOVIMENTACOES_PADRAO = _PASTA_PADRAO / "movimentacoes.json"


def _normalizar(texto: str) -> str:
    """Remove acentos, espaços extras e padroniza para comparação insensível a maiúsculas."""
    decomposto = unicodedata.normalize("NFD", texto.strip().lower())
    sem_acentos = "".join(ch for ch in decomposto if unicodedata.category(ch) != "Mn")
    return " ".join(sem_acentos.split())


def _normalizar_sku(codigo: str) -> str:
    """Padroniza SKU em caixa alta sem espaços duplicados ou internos soltos."""
    if not isinstance(codigo, str):
        return ""
    limpo = re.sub(r"\s*-\s*", "-", codigo.strip())
    limpo = re.sub(r"\s+", "-", limpo)
    return limpo.upper()


def _validar_numero_finito(valor: Any, nome_campo: str, *, casas: int) -> tuple[bool, float, str]:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return False, 0.0, f"{nome_campo} deve ser um número."
    num = float(valor)
    if not math.isfinite(num):
        return False, 0.0, f"{nome_campo} deve ser um número finito."
    return True, round(num, casas), ""


def _validar_quantidade(quantidade: Any, nome_campo: str = "Quantidade") -> tuple[bool, float, str]:
    ok, qtd, msg = _validar_numero_finito(quantidade, nome_campo, casas=3)
    if not ok:
        return False, 0.0, msg
    if qtd < 0:
        return False, 0.0, f"{nome_campo} não pode ser negativa."
    return True, qtd, ""


def _validar_preco(preco: Any) -> tuple[bool, float, str]:
    ok, valor, msg = _validar_numero_finito(preco, "Preço", casas=2)
    if not ok:
        return False, 0.0, msg
    if valor < 0:
        return False, 0.0, "Preço não pode ser negativo."
    return True, valor, ""


def _carregar_lista_json(caminho: Path) -> list[dict[str, Any]]:
    if not caminho.exists():
        return []
    try:
        with caminho.open("r", encoding="utf-8") as arq:
            dados = json.load(arq)
    except (json.JSONDecodeError, OSError):
        return []
    if not isinstance(dados, list):
        return []
    return [item for item in dados if isinstance(item, dict)]


def _escrever_json_atomico(caminho: Path, payload: Any) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        dir=caminho.parent,
        prefix=f".{caminho.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as arq:
            json.dump(payload, arq, ensure_ascii=False, indent=2)
            arq.flush()
            os.fsync(arq.fileno())
        os.replace(tmp_path, caminho)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise


class EstoqueRepository:
    def __init__(
        self,
        caminho_arquivo: Path = CAMINHO_PADRAO,
        caminho_movimentacoes: Path | None = None,
    ) -> None:
        self.caminho_arquivo = Path(caminho_arquivo)
        self.caminho_movimentacoes = (
            Path(caminho_movimentacoes)
            if caminho_movimentacoes is not None
            else self.caminho_arquivo.parent / CAMINHO_MOVIMENTACOES_PADRAO.name
        )
        self.itens: list[dict[str, Any]] = []
        self.movimentacoes: list[dict[str, Any]] = []
        self.carregar()
        self.carregar_movimentacoes()

    def carregar(self) -> None:
        self.itens = _carregar_lista_json(self.caminho_arquivo)

    def carregar_movimentacoes(self) -> None:
        self.movimentacoes = _carregar_lista_json(self.caminho_movimentacoes)

    def salvar(self) -> None:
        _escrever_json_atomico(self.caminho_arquivo, self.itens)

    def salvar_movimentacoes(self) -> None:
        _escrever_json_atomico(self.caminho_movimentacoes, self.movimentacoes)

    def _registrar_movimentacao(
        self,
        tipo: str,
        item: dict[str, Any],
        *,
        delta_quantidade: float = 0.0,
        quantidade_anterior: float | None = None,
        quantidade_nova: float | None = None,
        preco_anterior: float | None = None,
        preco_novo: float | None = None,
        observacao: str = "",
    ) -> None:
        registro: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tipo": tipo,
            "codigo": str(item.get("codigo", "")),
            "nome": str(item.get("nome", "")),
            "delta_quantidade": round(delta_quantidade, 3),
            "quantidade_anterior": quantidade_anterior,
            "quantidade_nova": quantidade_nova,
            "preco_anterior": preco_anterior,
            "preco_novo": preco_novo,
            "observacao": observacao,
        }
        self.movimentacoes.append(registro)
        self.salvar_movimentacoes()

    def _buscar_indice_por_codigo(self, codigo: str) -> int | None:
        alvo = _normalizar_sku(codigo)
        if not alvo:
            return None
        for indice, item in enumerate(self.itens):
            if _normalizar_sku(str(item.get("codigo", ""))) == alvo:
                return indice
        return None

    def _encontrar_conflito_sku(
        self,
        codigo_candidato: str,
        *,
        ignorar_indice: int | None = None,
    ) -> tuple[int, str] | None:
        alvo_norm = _normalizar_sku(codigo_candidato)
        if not alvo_norm:
            return None
        for idx, item in enumerate(self.itens):
            if ignorar_indice is not None and idx == ignorar_indice:
                continue
            existente_raw = str(item.get("codigo", "")).strip()
            if _normalizar_sku(existente_raw) == alvo_norm:
                return idx, existente_raw
        return None

    def _preparar_sku_para_cadastro(self, codigo: str) -> tuple[bool, str, str]:
        bruto = codigo.strip() if isinstance(codigo, str) else ""
        sku_norm = _normalizar_sku(bruto)
        if not sku_norm:
            return False, "", "Informe um código (SKU) válido."

        conflito = self._encontrar_conflito_sku(sku_norm)
        if conflito is not None:
            _, existente_raw = conflito
            if existente_raw != sku_norm:
                return (
                    False,
                    sku_norm,
                    (
                        f"Conflito de SKU: já existe '{existente_raw}', equivalente a "
                        f"'{sku_norm}' (diferença de caixa ou espaços)."
                    ),
                )
            return False, sku_norm, f"Já existe um item com o código '{sku_norm}'."

        aviso = f" (SKU normalizado de '{bruto}' para '{sku_norm}')" if bruto != sku_norm else ""
        return True, sku_norm, aviso

    def cadastrar_item(
        self,
        codigo: str,
        nome: str,
        categoria: str,
        quantidade: float,
        preco: float,
    ) -> tuple[bool, str]:
        ok, msg, _ = self.cadastrar_item_detalhado(codigo, nome, categoria, quantidade, preco)
        return ok, msg

    def cadastrar_item_detalhado(
        self,
        codigo: str,
        nome: str,
        categoria: str,
        quantidade: float,
        preco: float,
    ) -> tuple[bool, str, str | None]:
        nome_limpo = " ".join(nome.strip().split()).title()
        categoria_limpa = " ".join(categoria.strip().split()).title() or "Geral"

        ok_sku, codigo_limpo, info_sku = self._preparar_sku_para_cadastro(codigo)
        if not ok_sku:
            return False, info_sku, None

        if not nome_limpo:
            return False, "Informe código (SKU) e nome do produto.", None

        ok_qtd, qtd_val, msg_qtd = _validar_quantidade(quantidade)
        if not ok_qtd:
            return False, msg_qtd, None

        ok_preco, preco_val, msg_preco = _validar_preco(preco)
        if not ok_preco:
            return False, msg_preco, None

        novo_item = {
            "codigo": codigo_limpo,
            "nome": nome_limpo,
            "categoria": categoria_limpa,
            "quantidade": qtd_val,
            "preco": preco_val,
        }
        self.itens.append(novo_item)
        self.salvar()

        if qtd_val > 0:
            self._registrar_movimentacao(
                "entrada",
                novo_item,
                delta_quantidade=qtd_val,
                quantidade_anterior=0.0,
                quantidade_nova=qtd_val,
                preco_anterior=None,
                preco_novo=preco_val,
                observacao="Cadastro inicial",
            )

        return True, f"Item '{nome_limpo}' ({codigo_limpo}) cadastrado{info_sku}.", codigo_limpo

    def atualizar_item(
        self,
        codigo_original: str,
        codigo: str,
        nome: str,
        categoria: str,
        quantidade: float,
        preco: float,
        observacao: str = "",
    ) -> tuple[bool, str]:
        """Atualiza dados do item (SKU, nome, categoria, quantidade e preço) e registra log."""
        ok, msg, _ = self.atualizar_item_detalhado(
            codigo_original=codigo_original,
            codigo=codigo,
            nome=nome,
            categoria=categoria,
            quantidade=quantidade,
            preco=preco,
            observacao=observacao,
        )
        return ok, msg

    def atualizar_item_detalhado(
        self,
        codigo_original: str,
        codigo: str,
        nome: str,
        categoria: str,
        quantidade: float,
        preco: float,
        observacao: str = "",
    ) -> tuple[bool, str, str | None]:
        indice = self._buscar_indice_por_codigo(codigo_original)
        if indice is None:
            codigo_orig_norm = _normalizar_sku(codigo_original) or codigo_original.strip().upper()
            return False, f"Nenhum item encontrado com o código '{codigo_orig_norm}'.", None

        bruto_novo = codigo.strip() if isinstance(codigo, str) else ""
        codigo_novo = _normalizar_sku(bruto_novo)
        nome_novo = " ".join(nome.strip().split()).title()
        categoria_nova = " ".join(categoria.strip().split()).title() or "Geral"

        if not codigo_novo or not nome_novo:
            return False, "Informe código (SKU) e nome do produto.", None

        ok_qtd, qtd_nova, msg_qtd = _validar_quantidade(quantidade)
        if not ok_qtd:
            return False, msg_qtd, None

        ok_preco, preco_novo, msg_preco = _validar_preco(preco)
        if not ok_preco:
            return False, msg_preco, None

        conflito = self._encontrar_conflito_sku(codigo_novo, ignorar_indice=indice)
        if conflito is not None:
            _, existente_raw = conflito
            return (
                False,
                f"Conflito de SKU: '{codigo_novo}' colide com o item existente '{existente_raw}'.",
                None,
            )

        item = self.itens[indice]
        qtd_anterior = round(float(item.get("quantidade", 0.0)), 3)
        preco_anterior = round(float(item.get("preco", 0.0)), 2)

        item.update(
            {
                "codigo": codigo_novo,
                "nome": nome_novo,
                "categoria": categoria_nova,
                "quantidade": qtd_nova,
                "preco": preco_novo,
            }
        )
        self.salvar()

        obs = observacao.strip() or "Edição via formulário"
        delta_qtd = round(qtd_nova - qtd_anterior, 3)
        if delta_qtd != 0:
            tipo_qtd = "entrada" if delta_qtd > 0 else "saida"
            self._registrar_movimentacao(
                tipo_qtd,
                item,
                delta_quantidade=delta_qtd,
                quantidade_anterior=qtd_anterior,
                quantidade_nova=qtd_nova,
                preco_anterior=preco_anterior,
                preco_novo=preco_novo,
                observacao=obs,
            )

        if preco_novo != preco_anterior:
            self._registrar_movimentacao(
                "alteracao_preco",
                item,
                delta_quantidade=0.0,
                quantidade_anterior=qtd_nova,
                quantidade_nova=qtd_nova,
                preco_anterior=preco_anterior,
                preco_novo=preco_novo,
                observacao=obs,
            )

        aviso = f" (SKU normalizado de '{bruto_novo}' para '{codigo_novo}')" if bruto_novo != codigo_novo else ""
        return True, f"Item '{nome_novo}' ({codigo_novo}) atualizado{aviso}.", codigo_novo

    def ajustar_quantidade(
        self,
        codigo: str,
        delta: float,
        observacao: str = "",
    ) -> tuple[bool, str]:
        ok_delta, delta_val, msg_delta = _validar_numero_finito(delta, "Ajuste de quantidade", casas=3)
        if not ok_delta:
            return False, msg_delta

        codigo_limpo = _normalizar_sku(codigo)
        indice = self._buscar_indice_por_codigo(codigo_limpo)
        if indice is None:
            return False, f"Nenhum item encontrado com o código '{codigo_limpo}'."

        item = self.itens[indice]
        saldo_atual = round(float(item.get("quantidade", 0.0)), 3)
        novo_saldo = round(saldo_atual + delta_val, 3)
        if novo_saldo < 0:
            return (
                False,
                f"Saldo insuficiente para '{item['nome']}' ({item['codigo']}): "
                f"atual {saldo_atual}, ajuste {delta_val}.",
            )

        item["quantidade"] = novo_saldo
        self.salvar()

        if delta_val != 0:
            tipo = "entrada" if delta_val > 0 else "saida"
            preco_atual = round(float(item.get("preco", 0.0)), 2)
            self._registrar_movimentacao(
                tipo,
                item,
                delta_quantidade=delta_val,
                quantidade_anterior=saldo_atual,
                quantidade_nova=novo_saldo,
                preco_anterior=preco_atual,
                preco_novo=preco_atual,
                observacao=observacao.strip(),
            )

        return True, f"Quantidade de '{item['nome']}' ({item['codigo']}) atualizada para {novo_saldo}."

    def atualizar_preco(
        self,
        codigo: str,
        novo_preco: float,
        observacao: str = "",
    ) -> tuple[bool, str]:
        ok_preco, preco_val, msg_preco = _validar_preco(novo_preco)
        if not ok_preco:
            return False, msg_preco

        codigo_limpo = _normalizar_sku(codigo)
        indice = self._buscar_indice_por_codigo(codigo_limpo)
        if indice is None:
            return False, f"Nenhum item encontrado com o código '{codigo_limpo}'."

        item = self.itens[indice]
        preco_anterior = round(float(item.get("preco", 0.0)), 2)
        saldo_atual = round(float(item.get("quantidade", 0.0)), 3)

        item["preco"] = preco_val
        self.salvar()

        if preco_val != preco_anterior:
            self._registrar_movimentacao(
                "alteracao_preco",
                item,
                delta_quantidade=0.0,
                quantidade_anterior=saldo_atual,
                quantidade_nova=saldo_atual,
                preco_anterior=preco_anterior,
                preco_novo=preco_val,
                observacao=observacao.strip(),
            )

        return True, f"Preço de '{item['nome']}' ({item['codigo']}) atualizado para {preco_val:.2f}."

    def remover_item(self, codigo: str, observacao: str = "") -> tuple[bool, str]:
        codigo_limpo = _normalizar_sku(codigo)
        indice = self._buscar_indice_por_codigo(codigo_limpo)
        if indice is None:
            return False, f"Nenhum item encontrado com o código '{codigo_limpo}'."

        removido = self.itens.pop(indice)
        self.salvar()

        saldo_removido = round(float(removido.get("quantidade", 0.0)), 3)
        if saldo_removido > 0:
            preco_atual = round(float(removido.get("preco", 0.0)), 2)
            self._registrar_movimentacao(
                "saida",
                removido,
                delta_quantidade=-saldo_removido,
                quantidade_anterior=saldo_removido,
                quantidade_nova=0.0,
                preco_anterior=preco_atual,
                preco_novo=preco_atual,
                observacao=observacao.strip() or "Remoção de item com saldo",
            )

        return True, f"Item '{removido['nome']}' ({removido['codigo']}) removido."

    def listar_movimentacoes(
        self,
        codigo: str | None = None,
        tipo: str | None = None,
        limite: int | None = None,
    ) -> list[dict[str, Any]]:
        codigo_norm = _normalizar_sku(codigo) if codigo else ""
        tipo_norm = tipo.strip().lower() if tipo else ""

        filtradas: list[dict[str, Any]] = []
        for reg in self.movimentacoes:
            if codigo_norm and _normalizar_sku(str(reg.get("codigo", ""))) != codigo_norm:
                continue
            if tipo_norm and str(reg.get("tipo", "")).lower() != tipo_norm:
                continue
            filtradas.append(dict(reg))

        if limite is not None and limite >= 0:
            return filtradas[-limite:] if limite > 0 else []
        return filtradas

    def buscar(
        self,
        termo: str = "",
        categoria: str = "Todas",
        apenas_com_estoque: bool = False,
    ) -> list[dict[str, Any]]:
        termo_norm = _normalizar(termo)
        cat_norm = _normalizar(categoria)
        filtrar_categoria = bool(cat_norm) and cat_norm != "todas"
        resultados: list[dict[str, Any]] = []

        for item in self.itens:
            if filtrar_categoria and _normalizar(str(item.get("categoria", ""))) != cat_norm:
                continue
            if apenas_com_estoque and float(item.get("quantidade", 0.0)) <= 0:
                continue
            if termo_norm:
                alvo = f"{_normalizar(str(item.get('codigo', '')))} {_normalizar(str(item.get('nome', '')))}"
                if termo_norm not in alvo:
                    continue
            resultados.append(dict(item))

        return resultados

    def categorias(self) -> list[str]:
        por_chave: dict[str, str] = {}
        for item in self.itens:
            bruta = " ".join(str(item.get("categoria", "")).strip().split())
            if not bruta:
                continue
            chave = _normalizar(bruta)
            if chave == "todas":
                continue
            por_chave.setdefault(chave, bruta.title())
        return ["Todas", *sorted(por_chave.values())]
