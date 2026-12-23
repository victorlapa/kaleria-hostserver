"""Pinceis do Remere's: chao com borda automatica, paredes que se encaixam, tapetes e enfeites.

As definicoes sao do Remere's Map Editor (opentibiabr, GPL-3.0). Nao ficam no repositorio: sao baixadas na primeira vez.
"""
import io
import os
import re
import subprocess
import tarfile
import urllib.request
import xml.etree.ElementTree as ET

VERSAO_RME = "88dc16140832c522911d9df8449f07035008d767"
RME = f"https://codeload.github.com/opentibiabr/remeres-map-editor/tar.gz/{VERSAO_RME}"

VIZINHOS = ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1))
LADOS = {"n": 1, "w": 3, "e": 4, "s": 6}
CANTOS = {"nw": (0, "n", "w"), "ne": (2, "n", "e"), "sw": (5, "s", "w"), "se": (7, "s", "e")}
# Forma da parede pelos vizinhos iguais (norte 1, oeste 2, leste 4, sul 8): a exata e, se o pincel nao tiver, a parecida
FORMA = ["pole", "south end", "east end", "corner", "west end", "northeast diagonal", "horizontal", "south T",
         "north end", "vertical", "southwest diagonal", "east T", "southeast diagonal", "west T", "north T", "intersection"]
PARECIDA = ["pole", "vertical", "horizontal", "corner"] * 4
PORTAS = ("normal", "locked", "quest", "magic", "archway", "window", "hatch_window")


def baixar(pasta):
    """Guarda em pasta so os XML dos pinceis."""
    if os.path.exists(os.path.join(pasta, "pronto")):
        return
    os.makedirs(pasta, exist_ok=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(RME, headers={"User-Agent": "KaleriaHostServer"}), timeout=60) as f:
            pacote = f.read()
    except OSError:  # o Python nao busca certificado que falta no Windows; o curl do sistema busca
        pacote = subprocess.run(["curl", "-sfL", "--max-time", "60", RME], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(pacote)) as t:
        for m in t:
            p = m.name.split("/", 1)[-1]
            if m.isfile() and p.endswith(".xml") and p.startswith(("data/materials/brushs/", "data/materials/borders/")):
                with open(os.path.join(pasta, os.path.basename(p)), "wb") as s:
                    s.write(t.extractfile(m).read())
    open(os.path.join(pasta, "pronto"), "w").close()


def _numero(v, padrao=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return padrao


class Pincel:
    def __init__(self, nome, tipo):
        self.nome, self.tipo = nome, tipo
        self.itens = []  # chao e enfeite de um quadrado: (id, chance)
        self.ordem, self.bordas, self.amigos, self.odeia = 0, [], set(), False
        self.formas, self.portas, self.desvio = {}, {}, None  # parede: forma -> itens; (forma, tipo, aberta) -> ids
        self.compostos, self.alternativas = [], []  # enfeite de varios quadrados: ([(dx, dy, dz, [ids])], chance)

    def amigo(self, outro):
        return (outro.nome in self.amigos or "all" in self.amigos) != self.odeia if self.amigos else False


def sortear(rnd, itens):
    if not itens:
        return None
    if not sum(c for _, c in itens):
        return itens[0][0]
    return rnd.choices([i for i, _ in itens], [c for _, c in itens])[0]


def _xml(arquivo):
    with open(arquivo, encoding="utf-8", errors="replace") as f:
        return ET.fromstring(re.sub(r"&(?!\w+;)", "&amp;", f.read()))  # alguns nomes trazem & solto


class Pinceis:
    def __init__(self, pasta):
        baixar(pasta)
        self.por_nome, self.chaos, self.paredes, self.enfeites, self.tapetes = {}, {}, {}, {}, {}
        self.bordas, self.eh_borda, self._grupo = {}, {}, {}  # eh_borda: item -> lado
        for no in _xml(os.path.join(pasta, "borders.xml")).iter("border"):
            self.bordas[no.get("id")] = self._borda(no)
        nos = []
        for a in sorted(os.listdir(pasta)):
            if a.endswith(".xml") and a != "borders.xml":
                nos += _xml(os.path.join(pasta, a)).iter("brush")
        for no in nos:
            tipo = no.get("type")
            if tipo not in ("ground", "wall", "doodad", "carpet"):
                continue
            p = self.por_nome.setdefault(no.get("name").lower(), Pincel(no.get("name").lower(), tipo))
            if len(no) and p.tipo == tipo:
                getattr(self, "_" + tipo)(p, no)
        # A terra vermelha cerca quase toda caverna do jogo, mas o Remere's so tem as bordas dela
        terra = self.por_nome["red earth"] = Pincel("red earth", "ground")
        terra.itens, terra.ordem = [(4427, 1)], 10500
        terra.bordas = [{"fora": True, "para": "all", "borda": {**self.bordas["130"], **self.bordas["59"]}, "casos": []}]
        self.chaos[4427] = terra
        # Uns tapetes sao feitos de pecas de borda (sand gravel): essas quem cuida e a borda
        self.tapetes = {i: p for i, p in self.tapetes.items() if i not in self.eh_borda}
        so_borda = [n for n, p in self.por_nome.items() if p.tipo == "carpet" and all(i in self.eh_borda for v in p.formas.values() for i, _ in v)]
        for n in so_borda:
            del self.por_nome[n]
        self.portas = {i for p in self.por_nome.values() for v in p.portas.values() for i in v}

    def _borda(self, no):
        b = {}
        for i in no.iter("borderitem"):
            id_ = _numero(i.get("item"))
            if id_:
                b[i.get("edge")] = id_
                self.eh_borda.setdefault(id_, i.get("edge"))
                self._grupo.setdefault(id_, no.get("group"))
        return b

    def _ground(self, p, no):
        p.ordem = _numero(no.get("z-order"))
        for f in no:
            if f.tag == "item":
                p.itens.append((_numero(f.get("id")), _numero(f.get("chance"))))
                self.chaos.setdefault(p.itens[-1][0], p)
            elif f.tag == "border":
                b = self.bordas.get(f.get("id")) if f.get("id") else self._borda(f)
                casos = []
                for c in f.iter("specific"):
                    quer = [(m.tag, m.get("id") or m.get("group"), m.get("edge")) for m in c.find("conditions") or ()]
                    casos += [(quer, a) for a in c.find("actions") or ()]
                    for a in c.find("actions") or ():
                        if _numero(a.get("with")):
                            self.eh_borda.setdefault(_numero(a.get("with")), a.get("edge") or "")
                p.bordas.append({"fora": f.get("align") != "inner", "para": (f.get("to") or "all").lower(), "borda": b, "casos": casos})
            elif f.tag in ("friend", "enemy"):
                p.amigos.add((f.get("name") or "").lower())
                p.odeia = f.tag == "enemy"

    def _wall(self, p, no):
        for f in no:
            if f.tag == "friend" and f.get("name"):
                p.amigos.add(f.get("name").lower())
                if f.get("redirect") == "true":
                    p.desvio = f.get("name").lower()
            if f.tag != "wall":
                continue
            forma = {"northwest diagonal": "corner"}.get(f.get("type"), f.get("type"))
            for i in f:
                id_ = _numero(i.get("id"))
                if not id_:
                    continue
                self.paredes.setdefault(id_, (p, forma))
                if i.tag == "item":
                    p.formas.setdefault(forma, []).append((id_, _numero(i.get("chance"))))
                elif i.tag == "door":
                    t = (i.get("type") or "").replace(" ", "_")
                    tipos = {"any": PORTAS, "any_door": PORTAS[:5], "any_window": PORTAS[5:]}.get(t, (t,))
                    for t in tipos:
                        p.portas.setdefault((forma, t, i.get("open") == "true"), []).append(id_)

    def _doodad(self, p, no):
        def bloco(no):
            um = [(_numero(i.get("id")), _numero(i.get("chance"))) for i in no if i.tag == "item" and _numero(i.get("id"))]
            varios = []
            for c in no.iter("composite") if no.tag != "brush" else no.findall("composite"):
                partes = [(_numero(t.get("x")), _numero(t.get("y")), _numero(t.get("z")), [_numero(i.get("id")) for i in t.iter("item")])
                          for t in c.iter("tile")]
                varios.append((partes, _numero(c.get("chance"))))
            for i, _ in um:
                self.enfeites.setdefault(i, p)
            for partes, _ in varios:
                for *_, ids in partes:
                    for i in ids:
                        self.enfeites.setdefault(i, p)
            if um or varios:
                p.alternativas.append((um, varios))
        for a in no.findall("alternate"):
            bloco(a)
        bloco(no)

    def _carpet(self, p, no):
        for f in no.iter("carpet"):
            itens = [(_numero(f.get("id")), 1)] if f.get("id") else [(_numero(i.get("id")), _numero(i.get("chance"), 1)) for i in f.iter("item")]
            p.formas.setdefault(f.get("align"), []).extend(i for i in itens if i[0])
            for i, _ in itens:
                self.tapetes.setdefault(i, p)

    # ---- encaixes ----

    def chao(self, q):
        """Pincel do chao de um quadrado, ou None."""
        return next((self.chaos[i["id"]] for i in q["i"] if i["id"] in self.chaos), None) if q else None

    def parede(self, q):
        return next((i for i in q["i"] if i["id"] in self.paredes), None) if q else None

    def _entre(self, meu, outro):
        """Borda que o quadrado do pincel meu leva quando encosta no outro. Cada um pode ser None (nada)."""
        def achar(p, fora, *para):
            return next((b for b in p.bordas if b["fora"] == fora and b["para"] in para), None)
        if not outro:
            return achar(meu, False, "none")
        dentro = achar(meu, False, outro.nome, "all")
        if meu.ordem < outro.ordem and any(b["fora"] and b["para"] != "none" for b in outro.bordas):
            return dentro or achar(outro, True, meu.nome, "all")
        return dentro

    def borda_no_chao(self, meu, outro):
        """Itens que o chao do pincel meu pode ganhar por encostar no outro."""
        b = self._entre(meu, outro)
        return list(b["borda"].values()) if b else []

    def bordas_de(self, quadrado, x, y, z):
        """Itens de borda do quadrado, de baixo para cima, e os vizinhos de que nao se sabe (parede, chao sem pincel).
        None se ele nao recebe borda."""
        q = quadrado(x, y, z)
        meu = self.chao(q)
        if not meu or self.parede(q):
            return None
        grupos, casos, duvida = [], [], set()  # grupos: [borda, lados, ordem]
        for n, (dx, dy) in enumerate(VIZINHOS):
            v = quadrado(x + dx, y + dy, z)
            outro = self.chao(v)
            if self.parede(v) or (v and v["i"] and not outro):
                duvida.add(n)
                continue
            if outro is meu or (outro and (outro.amigo(meu) or meu.amigo(outro))):
                continue
            b = self._entre(meu, outro)
            if not b:
                continue
            if b["casos"] and b not in casos:
                casos.append(b)
            if not b["borda"]:
                continue
            ordem = outro.ordem if outro else 5000
            g = next((g for g in grupos if g[0] is b["borda"]), None)
            if g:
                g[1].add(n)
                g[2] = max(g[2], ordem)
            else:
                grupos.append([b["borda"], {n}, ordem])
        ids = []
        for borda, lados, _ in sorted(grupos, key=lambda g: g[2]):
            for lado in _pecas(lados):
                if lado in borda:
                    ids.append(borda[lado])
                elif lado[0] == "d":  # sem a peca diagonal: usa as duas retas
                    ids += [borda[r] for r in lado[1:] if r in borda]
        for b in casos:
            for quer, acao in b["casos"]:
                self._caso(ids, quer, acao)
        return ids, duvida

    def olha_para(self, item, vizinhos):
        """Se a peca de borda vem de um destes vizinhos."""
        lado = self.eh_borda.get(item, "")
        if lado[:1] == "c":
            return CANTOS[lado[1:]][0] in vizinhos
        return any(LADOS[r] in vizinhos for r in lado.lstrip("d"))

    def _caso(self, ids, quer, acao):
        achados = []
        for tag, qual, lado in quer:
            if tag == "match_group":
                i = next((i for i in ids if self._grupo.get(i) == qual and self.eh_borda.get(i) == lado), None)
            else:
                i = self.bordas.get(qual, {}).get(lado) if tag == "match_border" else _numero(qual)
            if i not in ids:
                return
            achados.append(i)
        if acao.tag == "delete_borders":
            ids[:] = [i for i in ids if i not in achados]
            return
        velho = self.bordas.get(acao.get("id"), {}).get(acao.get("edge")) if acao.tag == "replace_border" else _numero(acao.get("id"))
        ids[:] = [_numero(acao.get("with")) if i == velho else i for i in ids]

    def peca_parede(self, rnd, quadrado, x, y, z):
        """Item certo para a parede deste quadrado, conforme as vizinhas."""
        atual = self.parede(quadrado(x, y, z))["id"]
        p, forma = self.paredes[atual]
        if forma == "untouchable":
            return atual

        def igual(dx, dy):
            v = self.parede(quadrado(x + dx, y + dy, z))
            v = v and self.paredes[v["id"]][0]
            return bool(v) and (v is p or v.amigo(p) or p.amigo(v))
        n = igual(0, -1) + 2 * igual(-1, 0) + 4 * igual(1, 0) + 8 * igual(0, 1)
        porta = next(((k, v.index(atual)) for k, v in p.portas.items() if atual in v), None)
        for forma_nova in (FORMA[n], PARECIDA[n]):
            if forma_nova == forma:
                return atual
            if porta:
                (_, *resto), n_porta = porta
                if v := p.portas.get((forma_nova, *resto)):
                    return v[min(n_porta, len(v) - 1)]
                continue
            q, vistos = p, set()
            while q and q.nome not in vistos:
                vistos.add(q.nome)
                if q.formas.get(forma_nova):
                    return sortear(rnd, q.formas[forma_nova])
                q = self.por_nome.get(q.desvio)
        return atual

    def peca_tapete(self, rnd, quadrado, x, y, z, p):
        falta = {n for n, (dx, dy) in enumerate(VIZINHOS)
                 if not any(self.tapetes.get(i["id"]) is p for i in (quadrado(x + dx, y + dy, z) or {"i": ()})["i"])}
        retas = [r for r, n in LADOS.items() if n in falta]
        lado = "center"
        if len(retas) == 1:
            lado = retas[0]
        elif len(retas) == 2 and (c := next((c for c, (_, a, b) in CANTOS.items() if {a, b} == set(retas)), None)):
            lado = "c" + c
        elif not retas and (c := next((c for c, (n, *_) in CANTOS.items() if n in falta), None)):
            lado = "d" + c
        if lado != "center":  # o Remere's da a peca o nome do lado que continua, nao o da beirada
            lado = lado[:len(lado) - len(lado.lstrip("cd"))] + lado.lstrip("cd").translate(str.maketrans("nsew", "snwe"))
        return sortear(rnd, p.formas.get(lado) or p.formas.get("center") or next(iter(p.formas.values()), []))

    def enfeite(self, rnd, p):
        """Sorteia um enfeite: [(dx, dy, dz, [ids])]."""
        um, varios = rnd.choice(p.alternativas)
        n, m = sum(c for _, c in um), sum(c for _, c in varios)
        if varios and (not um or rnd.random() * (n + m) >= n):
            return sortear(rnd, varios)
        return [(0, 0, 0, [sortear(rnd, um)])]


def _pecas(lados):
    """Pecas de borda para um conjunto de vizinhos (indices de VIZINHOS)."""
    retas = [r for r, n in LADOS.items() if n in lados]
    pecas = [c for c, (_, a, b) in CANTOS.items() if {a, b} == set(retas)] if len(retas) == 2 else []
    pecas = ["d" + pecas[0]] if pecas else retas
    return pecas + ["c" + c for c, (n, a, b) in CANTOS.items() if n in lados and a not in retas and b not in retas]

