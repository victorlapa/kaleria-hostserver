"""O jogo instalado (mapa, criaturas, scripts), so para leitura, e os mapas que o agente faz em cima dele."""
import copy
import difflib
import json
import os
import re
import sqlite3
import zlib
from collections import defaultdict
from functools import cached_property

import otbm
from graficos import CHAO, Graficos
from otbm import ErroMapa
from pinceis import VIZINHOS, Pincel, Pinceis, sortear

AQUI = os.path.dirname(os.path.abspath(__file__))
PROJETOS = os.environ.get("KALERIA_MAPAS") or os.path.join(AQUI, "projetos")
MUNDO = ("data-otservbr-global", "world")
LIVRE = 50000  # o mapa do jogo acaba antes de x 34304; o modo torre usa perto de 40000
CORDA = {386, 421, 7762, 12202, 12936, 14238, 17238, 23363, 21965, 21966, 21967, 21968}
MAXIMO = 60000  # quadrados por operacao


def achar_jogo():
    for p in (os.environ.get("KALERIA_PASTA"), os.path.dirname(AQUI),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Kaleria HostServer")):
        if p and os.path.exists(os.path.join(p, "servidor", *MUNDO, "otservbr.otbm")):
            return p
    raise ErroMapa("Não achei o Kaleria HostServer com o mapa baixado. Abra o jogo uma vez, ou diga a pasta em KALERIA_PASTA.")


def _ler(arquivo, cod="utf-8"):
    with open(arquivo, encoding=cod, errors="replace") as f:
        return f.read()


class Jogo:
    def __init__(self, pasta=None):
        self.pasta = pasta or achar_jogo()
        self.servidor = os.path.join(self.pasta, "servidor")
        self.dados = os.path.join(self.servidor, MUNDO[0])

    @cached_property
    def base(self):
        return otbm.Base(os.path.join(self.dados, "world", "otservbr.otbm"))

    @cached_property
    def graficos(self):
        return Graficos(os.path.join(self.pasta, "cliente", "data", "things", "1340"),
                        os.path.join(self.servidor, "data", "items", "items.xml"))

    @cached_property
    def pinceis(self):
        return Pinceis(os.path.join(AQUI, "dados"))

    def _luas(self, *partes):
        for d, _, fs in os.walk(os.path.join(self.dados, *partes)):
            for f in fs:
                if f.endswith(".lua"):
                    yield os.path.join(d, f)

    @cached_property
    def monstros(self):
        """nome em minusculas -> {nome, xp, vida, roupa, classe, chefe}."""
        r = {}
        for arq in self._luas("monster"):
            t = _ler(arq)
            nome = re.search(r'createMonsterType\("([^"]+)"', t)
            if not nome:
                continue

            def campo(c, padrao=0):
                m = re.search(rf"\b{c} = (\d+)", t)
                return int(m[1]) if m else padrao
            classe = re.search(r'\bclass = "([^"]+)"', t)
            r[nome[1].lower()] = {"nome": nome[1], "xp": campo(r"monster\.experience"), "vida": campo(r"monster\.maxHealth"),
                                  "roupa": campo("lookType"), "classe": classe[1] if classe else "",
                                  "chefe": bool(re.search(r"rewardBoss = true|monster\.bosstiary", t))}
        return r

    @cached_property
    def npcs(self):
        r = {}
        for arq in self._luas("npc"):
            t = _ler(arq)
            if nome := re.search(r'internalNpcName\s*=\s*"([^"]+)"', t):
                roupa = re.search(r"\blookType = (\d+)", t)
                r[nome[1].lower()] = {"nome": nome[1], "roupa": int(roupa[1]) if roupa else 0}
        return r

    def roupa(self, nome):
        c = self.monstros.get(nome.lower()) or self.npcs.get(nome.lower())
        return c["roupa"] if c else 0

    @cached_property
    def criaturas(self):
        """(x, y, z) -> {"m": [...], "n": [...]} com o que nasce no mapa do jogo."""
        r = defaultdict(dict)
        for tipo, fim in (("m", "monster"), ("n", "npc")):
            for pos, c in ler_criaturas(os.path.join(self.dados, "world", f"otservbr-{fim}.xml"), fim):
                r[pos].setdefault(tipo, []).append(c)
        return dict(r)

    def quadrado(self, x, y, z):
        """Quadrado do mapa do jogo, com as criaturas. Nao mude: e o proprio cache."""
        q = self.base.quadrado(x, y, z)
        c = self.criaturas.get((x, y, z))
        return {**q, **c} if q and c else q

    @cached_property
    def lugares_nos_scripts(self):
        """[(x, y, z, arquivo, linha, o que esta escrito por perto)]: onde os scripts de quest mexem no mapa."""
        r = []
        for pasta in ("scripts", "startup", "lib"):
            for arq in self._luas(pasta):
                linhas, nome = _ler(arq).split("\n"), os.path.relpath(arq, self.dados).replace("\\", "/")
                for n, linha in enumerate(linhas):
                    for m in re.finditer(r"Position\((\d{4,5}), *(\d{4,5}), *(\d+)\)|x = (\d{4,5}), *y = (\d{4,5}), *z = (\d+)", linha):
                        a = [int(g) for g in m.groups() if g]
                        r.append((*a, nome, n + 1, " ".join(linhas[max(0, n - 8):n + 1]).lower()))
        return r

    # ---- conferir nomes que o agente escreve ----

    def monstro(self, nome):
        if m := self.monstros.get(nome.lower()):
            return m["nome"]
        raise ErroMapa(f"Não existe o monstro '{nome}'. {_parecidos(nome, [m['nome'] for m in self.monstros.values()])}")

    def npc(self, nome):
        if n := self.npcs.get(nome.lower()):
            return n["nome"]
        raise ErroMapa(f"Não existe o NPC '{nome}'. {_parecidos(nome, [n['nome'] for n in self.npcs.values()])}")

    def pincel(self, nome, *tipos):
        p = self.pinceis.por_nome.get(str(nome).lower())
        if not p or (tipos and p.tipo not in tipos):
            todos = [q.nome for q in self.pinceis.por_nome.values() if not tipos or q.tipo in tipos]
            raise ErroMapa(f"Não existe o pincel '{nome}'{' do tipo ' + '/'.join(tipos) if tipos else ''}. {_parecidos(str(nome), todos)}")
        return p

    def item(self, it):
        """Aceita o numero ou o dicionario do item e devolve o dicionario conferido."""
        it = {"id": it} if isinstance(it, int) else dict(it)
        if it.get("id") not in self.graficos.tipos:
            raise ErroMapa(f"Não existe o item {it.get('id')}. Use procurar com tipo item para achar o número.")
        for k, v in it.items():
            if k == "dentro":
                it[k] = [self.item(i) for i in v]
            elif k == "destino":
                it[k] = posicao(v)
            elif k in ("aid", "uid", "cargas", "deposito") and not (isinstance(v, int) and 0 <= v <= 65535):
                raise ErroMapa(f"{k} do item precisa ser um número de 0 a 65535.")
            elif k in ("qtd", "porta") and not (isinstance(v, int) and 0 <= v <= 255):
                raise ErroMapa(f"{k} do item precisa ser um número de 0 a 255.")
            elif k not in ("id", "aid", "uid", "cargas", "deposito", "qtd", "porta", "texto", "descricao", "resto"):
                raise ErroMapa(f"O item não tem o campo '{k}'. Campos: id, aid, uid, texto, descricao, destino, qtd, cargas, deposito, porta, dentro.")
        return it

    # ---- o que da para fazer num quadrado ----

    @cached_property
    def portas_fechadas(self):
        """Portas destrancadas: o servidor separa a trancada da fechada, os pinceis nao."""
        return {int(i) for i in re.findall(r"closedDoor = (\d+)", _ler(os.path.join(self.servidor, "data", "libs", "tables", "doors.lua")))}

    @cached_property
    def numeros_usados(self):
        """Storages perto dos nossos que algum script ja usa."""
        r = set()
        for pasta in (self.dados, os.path.join(self.servidor, "data")):
            for d, _, fs in os.walk(pasta):
                if "kaleria_mapas" not in d:
                    for f in fs:
                        if f.endswith(".lua"):
                            r.update(map(int, re.findall(r"\b6[0-4]\d{3}\b", _ler(os.path.join(d, f)))))
        return r

    def anda(self, q, porta=True):
        """Se um jogador consegue pisar no quadrado. Porta fechada conta como passagem."""
        if not q or not q["i"]:
            return False
        tem_chao = False
        for i in q["i"]:
            t = self.graficos.tipo(i["id"])
            tem_chao = tem_chao or t.camada == CHAO
            if t.bloqueia and not (porta and (i["id"] in self.pinceis.portas or "door" in t.nome.lower())):
                return False
        return tem_chao


def _parecidos(nome, todos):
    n = nome.lower()
    tem = [t for t in todos if n in t.lower()][:12] or difflib.get_close_matches(n, [t.lower() for t in todos], 8, .5)
    return "Parecidos: " + ", ".join(tem) + "." if tem else "Nada parecido; use a ferramenta de procurar."


def posicao(p):
    try:
        x, y, z = (p["x"], p["y"], p["z"]) if isinstance(p, dict) else p
        x, y, z = int(x), int(y), int(z)
    except (TypeError, ValueError, KeyError):
        raise ErroMapa(f"Posição inválida: {p}. Use [x, y, z].") from None
    if not (0 < x < 65000 and 0 < y < 65000 and 0 <= z <= 15):
        raise ErroMapa(f"Posição fora do mapa: {[x, y, z]}. x e y vão até 65000, z de 0 a 15 (7 é a superfície).")
    return [x, y, z]


def ler_criaturas(arquivo, tipo):
    """[(posicao, criatura)] de um arquivo de monstros ou NPCs."""
    if not os.path.exists(arquivo):
        return
    centro, atr = None, re.compile(r'([\w-]+)="([^"]*)"')
    for m in re.finditer(rf"<{tipo} ([^>]*)>", _ler(arquivo)):
        a = dict(atr.findall(m[1]))
        if "centerx" in a:
            centro = int(a["centerx"]), int(a["centery"]), int(a["centerz"]), int(a.get("radius", 1))
        elif centro and "name" in a:
            c = {"nome": _sem_xml(a["name"]), "tempo": int(a.get("spawntime") or 60), "raio": centro[3]}
            if a.get("direction", "0") != "0":
                c["dir"] = int(a["direction"])
            if a.get("weight"):
                c["peso"] = int(a["weight"])
            yield (centro[0] + int(a.get("x", 0)), centro[1] + int(a.get("y", 0)), centro[2]), c


def _sem_xml(s):
    return s.replace("&apos;", "'").replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def _com_xml(s):
    return s.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def gravar_criaturas(arquivo, tipo, por_pos):
    linhas = ['<?xml version="1.0"?>', f"<{tipo}s>"]
    for (x, y, z), lista in sorted(por_pos.items(), key=lambda p: (p[0][2], p[0][1], p[0][0])):
        linhas.append(f'\t<{tipo} centerx="{x}" centery="{y}" centerz="{z}" radius="{max(c.get("raio", 3) for c in lista)}">')
        for c in lista:
            extra = "".join(f' {n}="{c[k]}"' for k, n in (("dir", "direction"), ("peso", "weight")) if k in c)
            linhas.append(f'\t\t<{tipo} name="{_com_xml(c["nome"])}" x="0" y="0" z="{z}" spawntime="{c.get("tempo", 60)}"{extra} />')
        linhas.append(f"\t</{tipo}>")
    with open(arquivo, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join([*linhas, f"</{tipo}s>", ""]))


def nome_ok(nome):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", nome or ""):
        raise ErroMapa("Nome de mapa inválido. Use letras minúsculas sem acento, números e hífen.")
    return nome


def listar():
    return sorted(a[:-3] for a in os.listdir(PROJETOS) if a.endswith(".db")) if os.path.isdir(PROJETOS) else []


class Projeto:
    """So guarda os quadrados mexidos; o resto vem do mapa do jogo. Cada operacao pode ser desfeita."""

    def __init__(self, jogo, nome, criar=False):
        self.jogo, self.nome = jogo, nome_ok(nome)
        arq = os.path.join(PROJETOS, nome + ".db")
        if criar == os.path.exists(arq):
            raise ErroMapa(f"O mapa '{nome}' já existe." if criar else
                           f"O mapa '{nome}' não existe. Crie com criar_mapa. Existem: {', '.join(listar()) or 'nenhum'}.")
        os.makedirs(PROJETOS, exist_ok=True)
        self.db = sqlite3.connect(arq)
        self.db.executescript("""CREATE TABLE IF NOT EXISTS quadrados (x, y, z, q, PRIMARY KEY (x, y, z)) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS historico (passo INTEGER PRIMARY KEY, feito, antes);
            CREATE TABLE IF NOT EXISTS ficha (chave PRIMARY KEY, valor);""")
        self.quadrados = {(x, y, z): json.loads(q) for x, y, z, q in self.db.execute("SELECT * FROM quadrados")}
        self.ficha = {k: json.loads(v) for k, v in self.db.execute("SELECT * FROM ficha")}
        self._antes, self._ficha_antes = {}, copy.deepcopy(self.ficha)

    def fechar(self):
        self.db.close()

    def quadrado(self, x, y, z):
        """Para ler. Para mudar, use mexer."""
        q = self.quadrados.get((x, y, z))
        return q if q is not None else self.jogo.quadrado(x, y, z)

    def mexer(self, x, y, z):
        """Devolve o quadrado para ser mudado; criado do mapa do jogo, ou vazio."""
        pos = (x, y, z)
        if pos not in self._antes:
            self._antes[pos] = copy.deepcopy(self.quadrados.get(pos))
            if len(self._antes) > MAXIMO:
                raise ErroMapa(f"Operação grande demais (mais de {MAXIMO} quadrados). Divida em partes.")
        if pos not in self.quadrados:
            q = copy.deepcopy(self.jogo.quadrado(x, y, z)) or {"i": []}
            q.pop("h", None)  # casa so existe no mapa do jogo
            self.quadrados[pos] = q
        return self.quadrados[pos]

    def trocar(self, pos, q):
        self.mexer(*pos)
        self.quadrados[pos] = q

    def tirados(self):
        """O que sai do mapa do jogo: quadrados apagados e lugares em que criaturas originais foram tiradas ou mudadas."""
        vazios, bichos = [], {"m": [], "n": []}
        for pos, q in self.quadrados.items():
            o = self.jogo.quadrado(*pos)
            if not o:
                continue
            if o["i"] and not q["i"] and "h" not in o:
                vazios.append(pos)
            for t in "mn":
                if any(c not in q.get(t, ()) for c in o.get(t, ())):
                    bichos[t].append(pos)
        return vazios, bichos

    def salvar(self, feito):
        """Grava a operacao e devolve quantos quadrados mudaram."""
        mudou = {p: a for p, a in self._antes.items() if a != self.quadrados[p]}
        if not mudou and self.ficha == self._ficha_antes:
            return 0
        with self.db:
            antes = json.dumps({"q": [[*p, a] for p, a in mudou.items()], "ficha": self._ficha_antes}, separators=(",", ":"))
            self.db.execute("INSERT INTO historico (feito, antes) VALUES (?, ?)", (feito, zlib.compress(antes.encode())))
            self.db.execute("DELETE FROM historico WHERE passo <= (SELECT max(passo) FROM historico) - 200")
            self._gravar(mudou)
        self._antes, self._ficha_antes = {}, copy.deepcopy(self.ficha)
        return len(mudou)

    def _gravar(self, posicoes):
        for p in posicoes:
            if p in self.quadrados:
                self.db.execute("REPLACE INTO quadrados VALUES (?, ?, ?, ?)", (*p, json.dumps(self.quadrados[p], separators=(",", ":"))))
            else:
                self.db.execute("DELETE FROM quadrados WHERE x = ? AND y = ? AND z = ?", p)
        self.db.execute("DELETE FROM ficha")
        self.db.executemany("INSERT INTO ficha VALUES (?, ?)", [(k, json.dumps(v)) for k, v in self.ficha.items()])

    def desfazer(self):
        r = self.db.execute("SELECT passo, feito, antes FROM historico ORDER BY passo DESC LIMIT 1").fetchone()
        if not r:
            raise ErroMapa("Não há nada para desfazer.")
        antes = json.loads(zlib.decompress(r[2]))
        for x, y, z, q in antes["q"]:
            if q is None:
                self.quadrados.pop((x, y, z), None)
            else:
                self.quadrados[x, y, z] = q
        self.ficha = self._ficha_antes = antes["ficha"]
        with self.db:
            self._gravar([(x, y, z) for x, y, z, _ in antes["q"]])
            self.db.execute("DELETE FROM historico WHERE passo = ?", (r[0],))
        return r[1]

    def historico(self, n=10):
        return [f for f, in self.db.execute("SELECT feito FROM historico ORDER BY passo DESC LIMIT ?", (n,))]

    # ---- pintar ----

    def pintar(self, rnd, posicoes, p):
        """Passa um pincel nos quadrados e refaz as bordas em volta."""
        pin, gr = self.jogo.pinceis, self.jogo.graficos
        posicoes = list(posicoes)
        for x, y, z in posicoes:
            q = self.mexer(x, y, z)
            if p.tipo == "ground":
                q["i"] = [{"id": sortear(rnd, p.itens)}] + [i for i in q["i"] if gr.tipo(i["id"]).camada != CHAO and i["id"] not in pin.eh_borda]
            elif p.tipo == "wall":
                q["i"] = [i for i in q["i"] if i["id"] not in pin.paredes]
                formas = p.formas or getattr(pin.por_nome.get(p.desvio), "formas", {})
                if not formas:
                    raise ErroMapa(f"O pincel '{p.nome}' não tem peças de parede; escolha outro.")
                q["i"].append({"id": next(iter(formas.values()))[0][0]})
            elif p.tipo == "carpet":
                q["i"] = [i for i in q["i"] if i["id"] not in pin.tapetes]
                n = next((n for n, i in enumerate(q["i"]) if gr.tipo(i["id"]).camada != CHAO and i["id"] not in pin.eh_borda), len(q["i"]))
                q["i"].insert(n, {"id": next(iter(p.formas.values()))[0][0]})
            else:
                self.enfeitar(rnd, x, y, z, p)
        if p.tipo != "doodad":
            self.encaixar(rnd, posicoes)

    def enfeitar(self, rnd, x, y, z, p, pode=None):
        """Poe um enfeite. pode(x, y, z, bloqueia) diz se cada parte cabe; se alguma nao cabe, nao poe nada."""
        partes = [(x + dx, y + dy, z + dz, ids) for dx, dy, dz, ids in self.jogo.pinceis.enfeite(rnd, p)]
        tipo = self.jogo.graficos.tipo
        if pode and not all(pode(a, b, c, any(tipo(i).bloqueia for i in ids)) for a, b, c, ids in partes):
            return False
        for a, b, c, ids in partes:
            q = self.mexer(a, b, c)
            for i in ids:
                if tipo(i).camada == CHAO:
                    q["i"] = [j for j in q["i"] if tipo(j["id"]).camada != CHAO]
                    q["i"].insert(0, {"id": i})
                else:
                    q["i"].append({"id": i})
        return True

    def encaixar(self, rnd, posicoes):
        """Refaz bordas, paredes e tapetes destes quadrados e dos vizinhos."""
        pin, gr = self.jogo.pinceis, self.jogo.graficos
        perto = {(x + dx, y + dy, z) for x, y, z in posicoes for dx, dy in (*VIZINHOS, (0, 0))}
        for pos in sorted(perto):
            q = self.quadrado(*pos)
            if not q or not q["i"] or "h" in q:  # casa do jogo so muda se alguem pintar em cima dela
                continue
            itens = q["i"]
            bordas = pin.bordas_de(self.quadrado, *pos)
            if bordas is not None:
                bordas, duvida = bordas
                resto = [i for i in itens if i["id"] not in pin.eh_borda or len(i) > 1 or (i["id"] not in bordas and pin.olha_para(i["id"], duvida))]
                chao = [i for i in resto if gr.tipo(i["id"]).camada == CHAO]
                itens = chao + [{"id": i} for i in bordas] + [i for i in resto if i not in chao]
            novos = []
            for i in itens:
                if i["id"] in pin.paredes and i is pin.parede(q):
                    i = {**i, "id": pin.peca_parede(rnd, self.quadrado, *pos)}
                elif t := pin.tapetes.get(i["id"]):
                    if len(t.formas) > 1:
                        i = {**i, "id": pin.peca_tapete(rnd, self.quadrado, *pos, t)}
                novos.append(i)
            if novos != q["i"]:
                self.mexer(*pos)["i"] = novos
