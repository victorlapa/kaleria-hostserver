"""O que cada item e (chao, bloqueia passagem...) e o desenho do mapa em PNG, com os graficos do cliente."""
import bisect
import io
import os
import re
import struct
import sys
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from navegador.itens import Itens, _campos, _varints  # noqa: E402

TAMANHOS = ((32, 32), (32, 64), (64, 32), (64, 64))
CHAO, BORDA, FUNDO, COMUM, TOPO = 0, 1, 2, 3, 5


class Tipo:
    """Um item (ou a roupa de um monstro) no arquivo de aparencias."""
    __slots__ = ("nome", "largura", "altura", "fundo", "camadas", "sprites", "camada", "bloqueia", "fixo", "empilha", "recuo",
                 "elevacao", "gancho", "pendura", "recipiente", "cor", "andar", "evita", "pega")

    def __init__(self, b):
        self.nome, self.sprites, self.recuo, self.elevacao, self.cor, self.andar = "", (), (0, 0), 0, 0, ""
        self.largura = self.altura = self.fundo = self.camadas = 1
        self.camada, self.gancho = COMUM, 0
        self.bloqueia = self.fixo = self.empilha = self.pendura = self.recipiente = self.evita = self.pega = False
        for c, v in _campos(b):
            if c == 2 and not self.sprites:
                for c2, w in _campos(v):
                    if c2 == 3:
                        self._desenho(w)
            elif c == 3:
                self._marcas(v)
            elif c == 4:
                self.nome = v.decode("utf-8", "replace")

    def _desenho(self, b):
        s = []
        for c, v in _campos(b):
            if c == 5:
                s += [v] if isinstance(v, int) else _varints(v)
            elif c < 5:
                setattr(self, ("largura", "altura", "fundo", "camadas")[c - 1], v)
        self.sprites = s

    def _marcas(self, b):
        for c, v in _campos(b):
            if c in (1, 32):
                self.camada = CHAO
            elif c in (2, 3, 4) and self.camada == COMUM:
                self.camada = (BORDA, FUNDO, TOPO)[c - 2]
            elif c == 26:
                d = dict(_campos(v))
                self.recuo = d.get(1, 0), d.get(2, 0)
            elif c == 27:
                self.elevacao = dict(_campos(v)).get(1, 0)
            elif c == 21:
                self.gancho = dict(_campos(v)).get(1, 0)
            elif c == 30:
                self.cor = dict(_campos(v)).get(1, 0)
            elif c in (5, 6, 13, 14, 16, 18, 20):
                setattr(self, {5: "recipiente", 6: "empilha", 13: "bloqueia", 14: "fixo", 16: "evita", 18: "pega", 20: "pendura"}[c], True)


class Graficos(Itens):
    """Itens e roupas do cliente. itens_xml da os nomes e o que troca de andar: "down", o lado da rampa ou "escada" (sobe ao usar)."""

    def __init__(self, pasta, itens_xml):
        super().__init__(pasta)
        self.tipos, self.roupas = {}, {}
        with open(os.path.join(pasta, "catalog-content.json"), encoding="utf-8") as f:
            nome = re.search(r'"type":\s*"appearances",\s*"file":\s*"([^"]+)"', f.read())[1]
        with open(os.path.join(pasta, nome), "rb") as f:
            for c, b in _campos(f.read()):
                if c in (1, 2):
                    id_ = next(v for c2, v in _campos(b) if c2 == 1)
                    (self.tipos if c == 1 else self.roupas)[id_] = Tipo(b)
        with open(itens_xml, encoding="iso-8859-1") as f:
            xml = f.read()
        for m in re.finditer(r'<item (id|fromid)="(\d+)"(?: toid="(\d+)")?([^>]*?)(/>|>(.*?)</item>)', xml, re.S):
            nome = re.search(r'\bname="([^"]*)"', m[4])
            andar = re.search(r'key="floorchange" value="(\w+)"', m[6] or "", re.I)
            for i in range(int(m[2]), int(m[3] or m[2]) + 1):
                if t := self.tipos.get(i):
                    t.nome = nome[1] if nome else t.nome
                    t.andar = andar[1].lower() if andar else "escada" if 'value="ladder"' in (m[6] or "") else ""
        self._comecos = [f[0] for f in self.folhas]

    def tipo(self, id_):
        return self.tipos.get(id_) or _NADA

    @lru_cache(maxsize=160)
    def _folha_np(self, arquivo):
        b = np.frombuffer(self._folha(arquivo)[:384 * 384 * 4], "uint8").reshape(384, 384, 4)
        return b[::-1, :, [2, 1, 0, 3]]

    @lru_cache(maxsize=6000)
    def sprite(self, s):
        f = self.folhas[bisect.bisect_right(self._comecos, s) - 1]
        if not f[0] <= s <= f[1]:
            return None
        l, a = TAMANHOS[f[2]]
        k = s - f[0]
        x, y = k % (384 // l) * l, k // (384 // l) * a
        im = Image.fromarray(self._folha_np(f[3])[y:y + a, x:x + l].copy(), "RGBA")
        return im if im.getbbox() else None

    def _quadro(self, t, it, x, y, gancho):
        if t.empilha and t.largura == 4 and t.altura == 2:
            q = it.get("qtd", 1)
            n = max(0, q - 1) if q < 5 else 4 if q < 10 else 5 if q < 25 else 6 if q < 50 else 7
        elif t.pendura:
            n = 1 if gancho == 1 and t.largura > 1 else 2 if gancho == 2 and t.largura > 2 else 0
        else:
            n = y % t.altura * t.largura + x % t.largura
        return t.sprites[n * t.camadas % len(t.sprites)] if t.sprites else None

    def pintar_quadrado(self, tela, q, x, y, px, py):
        """px, py: canto de baixo a direita do quadrado na tela."""
        tipos = sorted(((self.tipo(i["id"]), i) for i in q["i"]), key=lambda p: p[0].camada)
        gancho, sobe = next((t.gancho for t, _ in tipos if t.gancho), 0), 0
        for t, it in tipos:
            s = self._quadro(t, it, x, y, gancho)
            im = s and self.sprite(s)
            if im:
                tela.alpha_composite(im, *_dentro(tela, im, px - im.width - t.recuo[0] - sobe, py - im.height - t.recuo[1] - sobe))
            if t.camada != TOPO:
                sobe = min(24, sobe + t.elevacao)

    def pintar_roupa(self, tela, roupa, px, py):
        t = self.roupas.get(roupa)
        if not t or not t.sprites:
            return False
        im = self.sprite(t.sprites[min(2, t.largura - 1) * t.camadas % len(t.sprites)])  # 2 = olhando para o sul
        if im:
            tela.alpha_composite(im, *_dentro(tela, im, px - im.width - t.recuo[0], py - im.height - t.recuo[1]))
        return True


_NADA = Tipo(b"")


def _dentro(tela, im, x, y):
    """alpha_composite nao aceita posicao negativa: corta a origem."""
    return (max(0, x), max(0, y)), (min(im.width, max(0, -x)), min(im.height, max(0, -y)))


def _letra(tamanho):
    try:
        return ImageFont.truetype("arialbd.ttf", tamanho)
    except OSError:
        return ImageFont.load_default()


def desenhar(gr, quadrado, caixa, z, roupas, abaixo=0, grade=True, criaturas=True, lado_maximo=1400):
    """PNG da caixa (x1, y1, x2, y2) no andar z. quadrado(x, y, z) da o conteudo; roupas da o numero da roupa pelo nome."""
    x1, y1, x2, y2 = caixa
    l, a = x2 - x1 + 1, y2 - y1 + 1
    tela, nomes = Image.new("RGBA", (l * 32, a * 32), (20, 20, 24, 255)), []
    for d in range(abaixo, -1, -1):
        for y in range(y1 - d, y2 + 2):
            for x in range(x1 - d, x2 + 2):
                q = quadrado(x, y, z + d)
                if not q:
                    continue
                px, py = (x - x1 + 1 + d) * 32, (y - y1 + 1 + d) * 32
                gr.pintar_quadrado(tela, q, x, y, px, py)
                for c in (q.get("m", []) + q.get("n", []) if criaturas and not d else ()):
                    gr.pintar_roupa(tela, roupas(c["nome"]), px, py)
                    nomes.append((px, py, c["nome"], c in q.get("n", ())))
    escala = min(1, lado_maximo / max(tela.size))
    if escala < 1:
        tela = tela.resize((round(tela.width * escala), round(tela.height * escala)), Image.LANCZOS)
    lado = 32 * escala
    margem = 34 if grade else 0
    fim = Image.new("RGB", (tela.width + margem, tela.height + (18 if grade else 0)), (20, 20, 24))
    fim.paste(tela.convert("RGB"), (margem, 18 if grade else 0))
    d = ImageDraw.Draw(fim, "RGBA")
    if lado >= 14:
        f = _letra(max(8, round(lado * .3)))
        for px, py, nome, npc in nomes:
            if px <= l * 32 and py <= a * 32:
                d.text((margem + (px - 16) * escala, 18 * grade + (py - 34) * escala), nome, font=f, anchor="mm",
                       fill=(120, 220, 255) if npc else (120, 255, 120), stroke_width=1, stroke_fill=(0, 0, 0))
    else:
        for px, py, _, npc in nomes:
            cx, cy = margem + (px - 16) * escala, 18 * grade + (py - 16) * escala
            d.ellipse((cx - 2, cy - 2, cx + 2, cy + 2), fill=(80, 200, 255) if npc else (255, 60, 60))
    if grade:
        f, passo = _letra(10), next(p for p in (1, 2, 5, 10, 20, 50, 100, 200) if p * lado >= 34)
        for x in range(x1 + -x1 % passo, x2 + 1, passo):
            c = margem + (x - x1) * lado
            d.line((c, 18, c, fim.height), fill=(255, 255, 255, 60))
            d.text((c + lado / 2, 9), str(x), font=f, anchor="mm", fill=(255, 230, 120))
        for y in range(y1 + -y1 % passo, y2 + 1, passo):
            c = 18 + (y - y1) * lado
            d.line((margem, c, fim.width, c), fill=(255, 255, 255, 60))
            d.text((17, c + lado / 2), str(y), font=f, anchor="mm", fill=(255, 230, 120))
    s = io.BytesIO()
    fim.save(s, "PNG", optimize=True)
    return s.getvalue()
