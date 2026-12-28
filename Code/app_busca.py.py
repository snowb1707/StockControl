from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from estoque_repo import EstoqueRepository
from formatadores import fmt_brl, fmt_litros, parse_numero_br
from relatorio_pdf import exportar_relatorio_estoque_pdf


def _pasta_base_app() -> Path:
    """Retorna a pasta do executável quando empacotado (PyInstaller) ou a pasta do script."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _ativar_dpi_windows(root: tk.Tk) -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            root.tk.call("tk", "scaling", 1.2)
        except Exception:
            pass


class StockControlBuscaApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        _ativar_dpi_windows(self.root)

        self.root.title("StockControl — Gestão de Cadastro e Busca")
        self.root.geometry("1160x720")
        self.root.minsize(980, 620)
        self.root.configure(bg="#0a192f")
        self.root.protocol("WM_DELETE_WINDOW", self._ao_fechar_janela)

        self._logo_img: Any = None
        self._aplicar_icone_janela()

        base_dir = _pasta_base_app()
        self.repo = EstoqueRepository(
            caminho_arquivo=base_dir / "estoque.json",
            caminho_movimentacoes=base_dir / "movimentacoes.json",
        )

        self._sort_col: str = "nome"
        self._sort_reverse: bool = False
        self._codigo_selecionado: str | None = None
        self._itens_por_codigo: dict[str, dict[str, Any]] = {}
        self._busca_after_id: str | None = None
        self._titulos_colunas: dict[str, str] = {
            "codigo": "SKU",
            "nome": "Produto",
            "categoria": "Categoria",
            "quantidade": "Qtd / Litros",
            "preco": "Preço Unit.",
            "subtotal": "Subtotal",
        }

        self._configurar_estilos()
        self._montar_cabecalho()
        self._montar_kpis()
        self._montar_workspace()
        self._montar_statusbar()

        self._bind_atalhos()
        self._atualizar_categorias()
        self._atualizar_cabecalhos_ordenacao()
        self._atualizar_tabela()

    def _ao_fechar_janela(self) -> None:
        self._cancelar_busca_agendada()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _cancelar_busca_agendada(self) -> None:
        after_id = self._busca_after_id
        self._busca_after_id = None
        if after_id is not None:
            try:
                self.root.after_cancel(after_id)
            except (tk.TclError, ValueError):
                pass

    def _aplicar_icone_janela(self) -> None:
        if sys.platform != "win32":
            return
        base = _pasta_base_app()
        for nome in ("stock_icon.ico", "costantino_icon.ico", "constantino_icon.ico"):
            caminho = base / nome
            if caminho.exists():
                try:
                    self.root.iconbitmap(str(caminho))
                    return
                except Exception:
                    pass

    def _carregar_selo_costantino(self, altura_px: int = 44) -> Any:
        base = _pasta_base_app()
        nomes = (
            "constantino_badge.jpg",
            "constantino_badge.png",
            "costantino_badge.png",
            "costantino_selo.png",
            "costantino.png",
            "costantino.jpg",
        )
        for nome in nomes:
            caminho = base / nome
            if not caminho.exists():
                continue
            try:
                from PIL import Image, ImageTk  # type: ignore

                img = Image.open(caminho).convert("RGBA")
                proporcao = altura_px / max(img.height, 1)
                largura_px = max(1, int(img.width * proporcao))
                img = img.resize((largura_px, altura_px), Image.Resampling.LANCZOS)
                return ImageTk.PhotoImage(img)
            except Exception:
                try:
                    return tk.PhotoImage(file=str(caminho))
                except Exception:
                    return None
        return None

    def _configurar_estilos(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        style.configure("Surface.TFrame", background="#0f2942")
        style.configure("Card.TFrame", background="#0f2942", relief="solid", borderwidth=1)
        style.configure("CardTitle.TLabel", background="#0f2942", foreground="#93c5fd", font=("Segoe UI", 10, "bold"))
        style.configure("CardValue.TLabel", background="#0f2942", foreground="#f8fafc", font=("Segoe UI", 18, "bold"))
        style.configure("CardValueAlert.TLabel", background="#0f2942", foreground="#f87171", font=("Segoe UI", 18, "bold"))

        style.configure("Section.TLabelframe", background="#0f2942", borderwidth=1, relief="solid")
        style.configure("Section.TLabelframe.Label", background="#0f2942", foreground="#bfdbfe", font=("Segoe UI", 11, "bold"))

        style.configure("FieldLabel.TLabel", background="#0f2942", foreground="#e2e8f0", font=("Segoe UI", 10, "bold"))
        style.configure("Hint.TLabel", background="#0f2942", foreground="#94a3b8", font=("Segoe UI", 9))

        style.configure(
            "TEntry",
            fieldbackground="#071222",
            foreground="#f8fafc",
            insertcolor="#f8fafc",
            bordercolor="#1e4976",
            padding=(8, 6),
        )
        style.configure(
            "TCombobox",
            fieldbackground="#071222",
            foreground="#f8fafc",
            arrowcolor="#60a5fa",
            bordercolor="#1e4976",
            padding=(6, 5),
        )
        style.configure(
            "TCheckbutton",
            background="#0f2942",
            foreground="#e2e8f0",
            font=("Segoe UI", 10),
        )
        style.map("TCheckbutton", background=[("active", "#0f2942")])

        style.configure(
            "Primary.TButton",
            background="#1d4ed8",
            foreground="#ffffff",
            font=("Segoe UI", 10, "bold"),
            padding=(14, 7),
            borderwidth=0,
        )
        style.map("Primary.TButton", background=[("active", "#2563eb")])

        style.configure(
            "Secondary.TButton",
            background="#1e3a5f",
            foreground="#e2e8f0",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 7),
            borderwidth=0,
        )
        style.map("Secondary.TButton", background=[("active", "#264b78")])

        style.configure(
            "Danger.TButton",
            background="#dc2626",
            foreground="#ffffff",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 7),
            borderwidth=0,
        )
        style.map("Danger.TButton", background=[("active", "#b91c1c")])

        style.configure(
            "Pdf.TButton",
            background="#059669",
            foreground="#ffffff",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 7),
            borderwidth=0,
        )
        style.map("Pdf.TButton", background=[("active", "#047857")])

        style.configure(
            "Stock.Treeview",
            background="#0f2942",
            foreground="#f1f5f9",
            fieldbackground="#0f2942",
            rowheight=32,
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Stock.Treeview.Heading",
            background="#071222",
            foreground="#93c5fd",
            relief="flat",
            padding=(8, 9),
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Stock.Treeview",
            background=[("selected", "#1d4ed8")],
            foreground=[("selected", "#ffffff")],
        )

    def _montar_cabecalho(self) -> None:
        top = tk.Frame(self.root, bg="#071222", padx=22, pady=12)
        top.pack(fill="x")

        esq = tk.Frame(top, bg="#071222")
        esq.pack(side="left", fill="y", expand=True)

        tk.Label(
            esq,
            text="StockControl",
            bg="#071222",
            fg="#ffffff",
            font=("Segoe UI", 19, "bold"),
        ).pack(anchor="w")

        tk.Label(
            esq,
            text="Controle de estoque, combustíveis em litros e busca inteligente",
            bg="#071222",
            fg="#93c5fd",
            font=("Segoe UI", 11),
        ).pack(anchor="w")

        selo = tk.Frame(
            top,
            bg="#0b1120",
            highlightbackground="#3b82f6",
            highlightthickness=1,
            padx=10,
            pady=6,
        )
        selo.pack(side="right", padx=(14, 0))

        self._logo_img = self._carregar_selo_costantino(altura_px=44)
        if self._logo_img is not None:
            tk.Label(selo, image=self._logo_img, bg="#0b1120").pack(side="left", padx=(0, 10))
        else:
            emblema = tk.Canvas(selo, width=38, height=38, bg="#0b1120", highlightthickness=0)
            emblema.pack(side="left", padx=(0, 8))
            emblema.create_oval(3, 3, 35, 35, outline="#3b82f6", width=2)
            emblema.create_line(19, 8, 19, 30, fill="#93c5fd", width=2)
            emblema.create_line(19, 20, 10, 13, fill="#93c5fd", width=2)
            emblema.create_line(19, 20, 28, 13, fill="#93c5fd", width=2)

        txt = tk.Frame(selo, bg="#0b1120")
        txt.pack(side="left")
        tk.Label(
            txt,
            text="COSTANTINO",
            bg="#0b1120",
            fg="#f8fafc",
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            txt,
            text="STOCK CONTROL // CORP",
            bg="#0b1120",
            fg="#93c5fd",
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w")

        faixa = tk.Frame(self.root, bg="#1d4ed8", height=3)
        faixa.pack(fill="x")

    def _montar_kpis(self) -> None:
        grid = tk.Frame(self.root, bg="#0a192f", padx=18, pady=12)
        grid.pack(fill="x")
        for i in range(4):
            grid.columnconfigure(i, weight=1, uniform="kpi")

        self.kpi_skus = self._criar_kpi(grid, 0, "ITENS / SKUS", "#3b82f6")
        self.kpi_qtd = self._criar_kpi(grid, 1, "LITROS / UNIDADES", "#0ea5e9")
        self.kpi_valor = self._criar_kpi(grid, 2, "VALOR EM ESTOQUE", "#10b981")
        self.kpi_zerados = self._criar_kpi(grid, 3, "SEM ESTOQUE (0)", "#ef4444", alerta=True)

    def _criar_kpi(self, parent: tk.Frame, col: int, titulo: str, cor_borda: str, alerta: bool = False) -> ttk.Label:
        outer = tk.Frame(parent, bg="#1e4976", padx=1, pady=1)
        outer.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 10, 0))

        accent = tk.Frame(outer, bg=cor_borda, height=4)
        accent.pack(fill="x")

        card = tk.Frame(outer, bg="#0f2942", padx=14, pady=9)
        card.pack(fill="both", expand=True)

        ttk.Label(card, text=titulo, style="CardTitle.TLabel").pack(anchor="w")
        lbl = ttk.Label(card, text="0", style="CardValueAlert.TLabel" if alerta else "CardValue.TLabel")
        lbl.pack(anchor="w", pady=(3, 0))
        return lbl

    def _montar_workspace(self) -> None:
        body = tk.Frame(self.root, bg="#0a192f", padx=18)
        body.pack(fill="both", expand=True)

        self.form_frame = ttk.LabelFrame(
            body,
            text="  Cadastro e Edição de Item — Modo: Novo item  ",
            style="Section.TLabelframe",
            padding=14,
        )
        self.form_frame.pack(fill="x", pady=(0, 10))
        for col in (0, 1, 2):
            self.form_frame.columnconfigure(col, weight=1, uniform="form_col")

        ttk.Label(self.form_frame, text="Código / SKU *", style="FieldLabel.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.entry_codigo = ttk.Entry(self.form_frame, font=("Segoe UI", 11))
        self.entry_codigo.grid(row=1, column=0, sticky="ew", padx=(0, 12), pady=(3, 2))
        ttk.Label(self.form_frame, text="Ex.: 001, DSL-S10", style="Hint.TLabel").grid(row=2, column=0, sticky="w", padx=(0, 12), pady=(0, 8))

        ttk.Label(self.form_frame, text="Nome do Produto *", style="FieldLabel.TLabel").grid(row=0, column=1, sticky="w", padx=(0, 12))
        self.entry_nome = ttk.Entry(self.form_frame, font=("Segoe UI", 11))
        self.entry_nome.grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=(3, 2))
        ttk.Label(self.form_frame, text="Ex.: Óleo Diesel S10", style="Hint.TLabel").grid(row=2, column=1, sticky="w", padx=(0, 12), pady=(0, 8))

        ttk.Label(self.form_frame, text="Categoria", style="FieldLabel.TLabel").grid(row=0, column=2, sticky="w")
        self.entry_categoria = ttk.Entry(self.form_frame, font=("Segoe UI", 11))
        self.entry_categoria.grid(row=1, column=2, sticky="ew", pady=(3, 2))
        ttk.Label(self.form_frame, text="Ex.: Combustíveis, Geral", style="Hint.TLabel").grid(row=2, column=2, sticky="w", pady=(0, 8))

        ttk.Label(self.form_frame, text="Quantidade (Litros / Un.) *", style="FieldLabel.TLabel").grid(row=3, column=0, sticky="w", padx=(0, 12))
        self.entry_qtd = ttk.Entry(self.form_frame, font=("Segoe UI", 11))
        self.entry_qtd.grid(row=4, column=0, sticky="ew", padx=(0, 12), pady=(3, 2))
        ttk.Label(self.form_frame, text="Aceita decimais: 1250,5 ou 1250.5", style="Hint.TLabel").grid(row=5, column=0, sticky="w", padx=(0, 12))

        ttk.Label(self.form_frame, text="Preço Unitário (R$) *", style="FieldLabel.TLabel").grid(row=3, column=1, sticky="w", padx=(0, 12))
        self.entry_preco = ttk.Entry(self.form_frame, font=("Segoe UI", 11))
        self.entry_preco.grid(row=4, column=1, sticky="ew", padx=(0, 12), pady=(3, 2))
        ttk.Label(self.form_frame, text="Enter salva novo ou atualiza o selecionado", style="Hint.TLabel").grid(row=5, column=1, sticky="w", padx=(0, 12))

        acoes = tk.Frame(self.form_frame, bg="#0f2942")
        acoes.grid(row=4, column=2, sticky="e", pady=(3, 2))

        ttk.Button(acoes, text="Salvar Novo", style="Primary.TButton", command=self._ao_cadastrar).pack(side="left", padx=(0, 6))
        self.btn_atualizar = ttk.Button(acoes, text="Atualizar", style="Secondary.TButton", command=self._ao_atualizar, state="disabled")
        self.btn_atualizar.pack(side="left", padx=(0, 6))
        self.btn_remover = ttk.Button(acoes, text="Remover", style="Danger.TButton", command=self._ao_remover, state="disabled")
        self.btn_remover.pack(side="left", padx=(0, 6))
        ttk.Button(acoes, text="Limpar", style="Secondary.TButton", command=self._limpar_formulario).pack(side="left")

        busca = ttk.LabelFrame(
            body,
            text="  Busca e Filtros (Ctrl+F para pesquisar)  ",
            style="Section.TLabelframe",
            padding=12,
        )
        busca.pack(fill="x", pady=(0, 10))
        busca.columnconfigure(0, weight=1)

        ttk.Label(busca, text="Pesquisar por Nome ou SKU", style="FieldLabel.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.entry_busca = ttk.Entry(busca, font=("Segoe UI", 11))
        self.entry_busca.grid(row=1, column=0, sticky="ew", padx=(0, 12), pady=(3, 0))
        self.entry_busca.bind("<KeyRelease>", self._agendar_busca)

        ttk.Label(busca, text="Filtrar por Categoria", style="FieldLabel.TLabel").grid(row=0, column=1, sticky="w", padx=(0, 12))
        self.combo_categoria = ttk.Combobox(busca, state="readonly", width=20, font=("Segoe UI", 10))
        self.combo_categoria.grid(row=1, column=1, padx=(0, 12), pady=(3, 0))
        self.combo_categoria.bind("<<ComboboxSelected>>", lambda _e: self._atualizar_tabela())

        self.var_apenas_estoque = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            busca,
            text="Apenas com estoque (> 0)",
            variable=self.var_apenas_estoque,
            command=self._atualizar_tabela,
        ).grid(row=1, column=2, padx=(0, 12))

        ttk.Button(busca, text="Limpar Filtros", style="Secondary.TButton", command=self._limpar_busca).grid(row=1, column=3, padx=(0, 8))
        ttk.Button(busca, text="Exportar PDF", style="Pdf.TButton", command=self._ao_exportar_pdf).grid(row=1, column=4)

        tabela_outer = tk.Frame(body, bg="#1e4976", padx=1, pady=1)
        tabela_outer.pack(fill="both", expand=True)

        tabela_card = tk.Frame(tabela_outer, bg="#0f2942", padx=8, pady=8)
        tabela_card.pack(fill="both", expand=True)

        colunas = ("codigo", "nome", "categoria", "quantidade", "preco", "subtotal")
        self.tree = ttk.Treeview(tabela_card, columns=colunas, show="headings", style="Stock.Treeview")

        config_cols = {
            "codigo": ("SKU", 115, "center"),
            "nome": ("Produto", 335, "w"),
            "categoria": ("Categoria", 170, "center"),
            "quantidade": ("Qtd / Litros", 130, "e"),
            "preco": ("Preço Unit.", 145, "e"),
            "subtotal": ("Subtotal", 165, "e"),
        }
        for col, (texto, largura, anchor) in config_cols.items():
            self.tree.heading(col, text=texto, command=lambda c=col: self._ordenar_por(c))
            self.tree.column(col, width=largura, minwidth=80, anchor=anchor)

        self.tree.tag_configure("zebra", background="#133352")
        self.tree.tag_configure("zerado", background="#451a1a", foreground="#fca5a5")

        scroll = ttk.Scrollbar(tabela_card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.tree.bind("<<TreeviewSelect>>", self._ao_selecionar_linha)

    def _montar_statusbar(self) -> None:
        self.status_var = tk.StringVar(value="Pronto.")
        bar = tk.Frame(self.root, bg="#071222", padx=20, pady=8)
        bar.pack(fill="x", side="bottom")
        tk.Label(bar, textvariable=self.status_var, bg="#071222", fg="#93c5fd", font=("Segoe UI", 10)).pack(side="left")

    def _bind_atalhos(self) -> None:
        self.root.bind("<Escape>", lambda _e: self._limpar_formulario())
        self.root.bind("<Control-f>", self._focar_busca)
        self.entry_preco.bind("<Return>", self._ao_enter_preco)

    def _focar_busca(self, _event: Any = None) -> str:
        self.entry_busca.focus_set()
        self.entry_busca.select_range(0, tk.END)
        return "break"

    def _agendar_busca(self, _event: Any = None) -> None:
        self._cancelar_busca_agendada()
        try:
            self._busca_after_id = self.root.after(200, self._atualizar_tabela)
        except tk.TclError:
            self._busca_after_id = None

    def _ao_enter_preco(self, _event: Any = None) -> None:
        if self._codigo_selecionado:
            self._ao_atualizar()
        else:
            self._ao_cadastrar()

    def _ler_numeros(self) -> tuple[float, float] | None:
        try:
            qtd = parse_numero_br(self.entry_qtd.get())
            preco = parse_numero_br(self.entry_preco.get())
        except ValueError as exc:
            messagebox.showerror("Erro de validação", f"{exc}\nUse números válidos (ex.: 1250,5).")
            return None
        if qtd < 0 or preco < 0:
            messagebox.showerror("Erro de validação", "Quantidade e preço não podem ser negativos.")
            return None
        return qtd, preco

    def _ao_cadastrar(self) -> None:
        nums = self._ler_numeros()
        if nums is None:
            return
        qtd, preco = nums
        codigo_bruto = self.entry_codigo.get().strip()

        if hasattr(self.repo, "cadastrar_item_detalhado"):
            ok, msg, _sku_final = self.repo.cadastrar_item_detalhado(
                codigo=codigo_bruto,
                nome=self.entry_nome.get().strip(),
                categoria=self.entry_categoria.get().strip(),
                quantidade=qtd,
                preco=preco,
            )
        else:
            ok, msg = self.repo.cadastrar_item(
                codigo=codigo_bruto,
                nome=self.entry_nome.get().strip(),
                categoria=self.entry_categoria.get().strip(),
                quantidade=qtd,
                preco=preco,
            )

        if not ok:
            messagebox.showwarning("Atenção", msg)
            return

        self._limpar_formulario()
        self._atualizar_categorias()
        self._atualizar_tabela()
        self.status_var.set(msg)

    def _ao_atualizar(self) -> None:
        if not self._codigo_selecionado:
            return
        nums = self._ler_numeros()
        if nums is None:
            return
        qtd, preco = nums
        codigo_bruto = self.entry_codigo.get().strip()

        if hasattr(self.repo, "atualizar_item_detalhado"):
            ok, msg, _sku_final = self.repo.atualizar_item_detalhado(
                codigo_original=self._codigo_selecionado,
                codigo=codigo_bruto,
                nome=self.entry_nome.get().strip(),
                categoria=self.entry_categoria.get().strip(),
                quantidade=qtd,
                preco=preco,
            )
        else:
            ok, msg = self.repo.atualizar_item(
                codigo_original=self._codigo_selecionado,
                codigo=codigo_bruto,
                nome=self.entry_nome.get().strip(),
                categoria=self.entry_categoria.get().strip(),
                quantidade=qtd,
                preco=preco,
            )

        if not ok:
            messagebox.showwarning("Atenção", msg)
            return

        self._limpar_formulario()
        self._atualizar_categorias()
        self._atualizar_tabela()
        self.status_var.set(msg)

    def _ao_remover(self) -> None:
        if not self._codigo_selecionado:
            return
        if not messagebox.askyesno("Confirmar remoção", f"Remover o SKU '{self._codigo_selecionado}'?"):
            return

        ok, msg = self.repo.remover_item(self._codigo_selecionado)
        if not ok:
            messagebox.showwarning("Atenção", msg)
            return

        self._limpar_formulario()
        self._atualizar_categorias()
        self._atualizar_tabela()
        self.status_var.set(msg)

    def _ao_exportar_pdf(self) -> None:
        try:
            import fpdf  # noqa: F401
        except ImportError:
            messagebox.showerror(
                "Biblioteca ausente",
                "Para gerar o PDF, instale o pacote fpdf2:\n\npip install fpdf2",
            )
            return

        itens = list(self.repo.buscar(termo="", categoria="Todas", apenas_com_estoque=False))
        if not itens:
            messagebox.showinfo("Exportar PDF", "Não há itens cadastrados para exportar.")
            return

        caminho_padrao = f"estoque_completo_{datetime.now().strftime('%Y-%m-%d_%H%M')}.pdf"
        caminho_arquivo = filedialog.asksaveasfilename(
            title="Salvar PDF com todos os itens cadastrados",
            defaultextension=".pdf",
            initialfile=caminho_padrao,
            filetypes=[("Arquivo PDF", "*.pdf")],
        )
        if not caminho_arquivo:
            return

        try:
            exportar_relatorio_estoque_pdf(itens, caminho_arquivo)
        except Exception as exc:
            messagebox.showerror("Erro ao gerar PDF", f"Não foi possível salvar o PDF:\n{exc}")
            return

        self.status_var.set(f"PDF exportado com sucesso: {caminho_arquivo}")
        messagebox.showinfo("PDF gerado", f"Relatório salvo com sucesso em:\n{caminho_arquivo}")

    def _ao_selecionar_linha(self, _event: Any) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        valores = self.tree.item(sel[0], "values")
        codigo = str(valores[0])
        item = self._itens_por_codigo.get(codigo)
        if item is None:
            return

        self._codigo_selecionado = codigo
        self._preencher_entry(self.entry_codigo, str(item["codigo"]))
        self._preencher_entry(self.entry_nome, str(item["nome"]))
        self._preencher_entry(self.entry_categoria, str(item["categoria"]))
        self._preencher_entry(self.entry_qtd, str(item["quantidade"]).replace(".", ","))
        self._preencher_entry(self.entry_preco, f"{float(item['preco']):.2f}".replace(".", ","))

        self.form_frame.configure(text=f"  Cadastro e Edição de Item — Modo: Editando SKU {codigo}  ")
        self.btn_atualizar.configure(state="normal")
        self.btn_remover.configure(state="normal")

    @staticmethod
    def _preencher_entry(entry: ttk.Entry, texto: str) -> None:
        entry.delete(0, tk.END)
        entry.insert(0, texto)

    def _limpar_formulario(self) -> None:
        self._codigo_selecionado = None
        for entry in (self.entry_codigo, self.entry_nome, self.entry_categoria, self.entry_qtd, self.entry_preco):
            entry.delete(0, tk.END)
        self.form_frame.configure(text="  Cadastro e Edição de Item — Modo: Novo item  ")
        self.btn_atualizar.configure(state="disabled")
        self.btn_remover.configure(state="disabled")
        self.tree.selection_remove(self.tree.selection())

    def _limpar_busca(self) -> None:
        self._cancelar_busca_agendada()
        self.entry_busca.delete(0, tk.END)
        self.combo_categoria.set("Todas")
        self.var_apenas_estoque.set(False)
        self._atualizar_tabela()

    def _atualizar_categorias(self) -> None:
        atual = self.combo_categoria.get() or "Todas"
        opcoes = self.repo.categorias()
        self.combo_categoria["values"] = opcoes
        self.combo_categoria.set(atual if atual in opcoes else "Todas")

    def _ordenar_por(self, coluna: str) -> None:
        if self._sort_col == coluna:
            self._sort_reverse = not self._sort_reverse
        else:
            self._sort_col = coluna
            self._sort_reverse = coluna in {"quantidade", "preco", "subtotal"}
        self._atualizar_cabecalhos_ordenacao()
        self._atualizar_tabela()

    def _atualizar_cabecalhos_ordenacao(self) -> None:
        for col, base in self._titulos_colunas.items():
            if col == self._sort_col:
                seta = " ▼" if self._sort_reverse else " ▲"
                texto = f"{base}{seta}"
            else:
                texto = base
            self.tree.heading(col, text=texto)

    def _atualizar_tabela(self) -> None:
        self._busca_after_id = None
        codigo_preservar = self._codigo_selecionado

        for row in self.tree.get_children():
            self.tree.delete(row)

        itens = list(
            self.repo.buscar(
                termo=self.entry_busca.get(),
                categoria=self.combo_categoria.get() or "Todas",
                apenas_com_estoque=self.var_apenas_estoque.get(),
            )
        )

        self._itens_por_codigo = {str(item["codigo"]): item for item in itens}

        def chave(item: dict[str, Any]) -> Any:
            cod = str(item.get("codigo", "")).lower()
            if self._sort_col == "quantidade":
                return (float(item["quantidade"]), cod)
            if self._sort_col == "preco":
                return (float(item["preco"]), cod)
            if self._sort_col == "subtotal":
                return (float(item["quantidade"]) * float(item["preco"]), cod)
            return (str(item.get(self._sort_col, "")).lower(), cod)

        itens.sort(key=chave, reverse=self._sort_reverse)

        total_qtd = 0.0
        total_valor = 0.0
        zerados = 0
        iid_preservar: str | None = None

        for idx, item in enumerate(itens):
            qtd = float(item["quantidade"])
            preco = float(item["preco"])
            subtotal = qtd * preco

            total_qtd += qtd
            total_valor += subtotal
            if qtd <= 0:
                zerados += 1
                tag = "zerado"
            else:
                tag = "zebra" if idx % 2 else ""

            iid = self.tree.insert(
                "",
                "end",
                values=(
                    item["codigo"],
                    item["nome"],
                    item["categoria"],
                    fmt_litros(qtd),
                    fmt_brl(preco),
                    fmt_brl(subtotal),
                ),
                tags=(tag,) if tag else (),
            )
            if codigo_preservar and str(item["codigo"]) == codigo_preservar:
                iid_preservar = iid

        if iid_preservar is not None:
            self.tree.selection_set(iid_preservar)

        self.kpi_skus.configure(text=str(len(itens)))
        self.kpi_qtd.configure(text=fmt_litros(total_qtd))
        self.kpi_valor.configure(text=fmt_brl(total_valor))
        self.kpi_zerados.configure(text=str(zerados))
        self.status_var.set(
            f"Exibindo {len(itens)} item(ns) | Ordenado por '{self._sort_col}' ({'desc' if self._sort_reverse else 'asc'})"
        )


if __name__ == "__main__":
    root = tk.Tk()
    StockControlBuscaApp(root)
    root.mainloop()
