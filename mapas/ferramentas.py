"""As ferramentas que o agente usa. Cada funcao registrada vira uma ferramenta do MCP e um comando do terminal."""
import json
import math
import os
import random
from collections import Counter, defaultdict, deque

import gerar as plantas
import instalar as pasta_do_jogo
import otbm
import projeto as pj
from graficos import CHAO
from graficos import desenhar as desenhar_png
from otbm import MARCAS, ErroMapa
from projeto import LIVRE, Projeto, posicao

FERRAMENTAS = {}
JOGO = None

# Pedacos de schema que se repetem
MAPA = {"type": "string", "description": "Nome do mapa em edição (veja criar_mapa)."}
AREA = {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4, "description": "[x1, y1, x2, y2], cantos incluídos."}
Z = {"type": "integer", "minimum": 0, "maximum": 15, "description": "Andar: 7 é a superfície, 8 a 15 é subsolo, 0 a 6 é acima."}
POS = {"type": "array", "items": {"type": "integer"}, "minItems": 3, "maxItems": 3, "description": "[x, y, z]"}
SEMENTE = {"type": "integer", "description": "Repita a semente para repetir o sorteio. Sem ela, sorteia uma e informa."}
TEXTO, INTEIRO, NUMERO, SIM = {"type": "string"}, {"type": "integer"}, {"type": "number"}, {"type": "boolean"}


def com(desc, base):
    return {**base, "description": desc}


def jogo():
    global JOGO
    JOGO = JOGO or pj.Jogo()
    return JOGO


def ferramenta(descricao, obrigatorios="", le=False, **campos):
    def r(f):
        FERRAMENTAS[f.__name__] = {"f": f, "le": le, "descricao": descricao, "schema": {
            "type": "object", "properties": campos, "required": obrigatorios.split(), "additionalProperties": False}}
        return f
    return r


class Aberto:
    """Abre o mapa, grava no fim e fecha sempre. Se der erro no meio, nada e gravado."""

    def __init__(self, nome, feito=None):
        self.p, self.feito = Projeto(jogo(), nome), feito

    def __enter__(self):
        return self.p

    def __exit__(self, erro, *_):
        try:
            if not erro and self.feito:
                self.p.salvar(self.feito)
        finally:
            self.p.fechar()


def _area(area, z, maximo=pj.MAXIMO):
    try:
        x1, y1, x2, y2 = map(int, area)
    except (TypeError, ValueError):
        raise ErroMapa("area precisa ser [x1, y1, x2, y2].") from None
    x1, x2, y1, y2 = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    posicao([x1, y1, z])
    posicao([x2, y2, z])
    if (x2 - x1 + 1) * (y2 - y1 + 1) > maximo:
        raise ErroMapa(f"Área grande demais: {x2 - x1 + 1} x {y2 - y1 + 1}. O limite aqui é {maximo} quadrados.")
    return x1, y1, x2, y2


def _pontos(caixa, z):
    x1, y1, x2, y2 = caixa
    return [(x, y, z) for y in range(y1, y2 + 1) for x in range(x1, x2 + 1)]


def _sorteio(semente):
    semente = random.randrange(10 ** 6) if semente is None else semente
    return random.Random(semente), semente


def _leitor(mapa):
    """Quem responde o que ha num quadrado: o mapa em edicao ou, sem nome, o mapa do jogo."""
    if not mapa or mapa == "jogo":
        return jogo()
    p = Projeto(jogo(), mapa)
    p.fechar()  # ja esta tudo na memoria
    return p


def _lista(itens, n=40, junta=", "):
    itens = [str(i) for i in itens]
    return junta.join(itens[:n]) + (f"{junta}... e mais {len(itens) - n}" if len(itens) > n else "")


def _caixa(posicoes):
    xs, ys, zs = zip(*posicoes)
    return f"[{min(xs)}, {min(ys)}, {max(xs)}, {max(ys)}] z {min(zs)}" + (f" a {max(zs)}" if min(zs) != max(zs) else "")


def _perto(p, pos):
    """Sugere onde pisar quando o lugar pedido nao serve."""
    x, y, z = pos
    volta = sorted(((dx, dy) for dx in range(-8, 9) for dy in range(-8, 9)), key=lambda d: math.hypot(*d))
    q = next(([x + dx, y + dy, z] for dx, dy in volta if jogo().anda(p.quadrado(x + dx, y + dy, z), porta=False)), None)
    return f"; o mais perto que serve é {q}" if q else "; não há chão livre por perto"


# ---------------------------------------------------------------- mapas

@ferramenta("Mostra o guia: como as peças se combinam para reproduzir uma hunt, montar uma quest ou criar um mapa novo. Leia antes de começar.", le=True)
def guia():
    with open(os.path.join(pj.AQUI, "README.md"), encoding="utf-8") as f:
        return f.read()


@ferramenta("Cria um mapa para editar. Ele é uma camada por cima do mapa do jogo: só os quadrados mexidos são guardados e o arquivo original nunca muda. "
            "Devolve uma origem livre para construir.", "mapa", mapa=com("Letras minúsculas, números e hífen.", TEXTO))
def criar_mapa(mapa):
    Projeto(jogo(), mapa, criar=True).fechar()
    ocupado = [x for outro in pj.listar() for x, *_ in _leitor(outro).quadrados if x >= LIVRE]
    x = (max(ocupado) + 199) // 100 * 100 if ocupado else LIVRE
    return f"Mapa '{mapa}' criado. Origem livre, longe de tudo: [{x}, {LIVRE}, 7]."


@ferramenta("Lista os mapas em edição: tamanho, últimas operações e se está instalado no jogo.", le=True)
def mapas():
    linhas = []
    for nome in pj.listar():
        p = Projeto(jogo(), nome)
        q = {k: v for k, v in p.quadrados.items() if v["i"]}
        linhas.append(f"{nome}: {len(q)} quadrados" + (f", caixa {_caixa(q)}" if q else "") +
                      f", {sum(len(v.get('m', ())) for v in q.values())} monstros" +
                      (", instalado no jogo" if pasta_do_jogo.instalado(jogo(), nome) else "") + "".join(f"\n  - {h}" for h in p.historico(5)))
        p.fechar()
    return "\n".join(linhas) or "Nenhum mapa ainda. Use criar_mapa."


@ferramenta("Desfaz as últimas operações do mapa.", "mapa", mapa=MAPA, vezes=com("Quantas (padrão 1).", INTEIRO))
def desfazer(mapa, vezes=1):
    with Aberto(mapa) as p:
        return "Desfeito: " + "; ".join(p.desfazer() for _ in range(max(1, vezes)))


# ---------------------------------------------------------------- procurar e olhar

@ferramenta("Procura no jogo. lugar: onde um monstro nasce, NPC, cidade, ou os scripts de uma quest (com posições do mapa original). "
            "item: número pelo nome, e o que ele faz. pincel: chão, parede, tapete ou enfeite para pintar. monstro: por nome, classe ou faixa de experiência.",
            "tipo", le=True, tipo={"enum": ["lugar", "item", "pincel", "monstro"]},
            texto=com("Em inglês, como no jogo: 'dragon lord', 'chest', 'stone wall', 'annihilator'.", TEXTO),
            xp_min=com("Só para monstro.", INTEIRO), xp_max=com("Só para monstro.", INTEIRO))
def procurar(tipo, texto="", xp_min=0, xp_max=10 ** 9):
    t = texto.lower().strip()
    if tipo == "monstro":
        achados = sorted((m for m in jogo().monstros.values() if (t in m["nome"].lower() or t in m["classe"].lower()) and xp_min <= m["xp"] <= xp_max),
                         key=lambda m: m["xp"])
        return _lista([f"{m['nome']}: xp {m['xp']}, vida {m['vida']}, {m['classe'] or 'sem classe'}{', chefe' if m['chefe'] else ''}" for m in achados],
                      80, "\n") or "Nenhum."
    if not t:
        raise ErroMapa("Diga o texto a procurar.")
    return {"item": _procurar_item, "pincel": _procurar_pincel, "lugar": _procurar_lugar}[tipo](t)


def _procurar_item(t):
    j, r = jogo(), []
    for n, k in j.graficos.tipos.items():
        if n != int(t) if t.isdigit() else not all(p in k.nome.lower() for p in t.split()):
            continue
        faz = [nome for nome, v in (("chão", k.camada == CHAO), ("bloqueia", k.bloqueia), ("recipiente", k.recipiente), ("empilha", k.empilha),
                                    ("de pegar", k.pega), ("fixo", k.fixo), (f"andar: {k.andar}", k.andar)) if v]
        pin = next((d[n] for d in (j.pinceis.chaos, j.pinceis.enfeites, j.pinceis.tapetes) if n in d), None) or j.pinceis.paredes.get(n, (None,))[0]
        r.append(f"{n} {k.nome} ({', '.join(faz)}){f' [pincel: {pin.nome}]' if pin else ''}")
    return _lista(r, 80, "\n") or "Nenhum item com esse nome."


NOMES_PINCEL = {"ground": "chão", "wall": "parede", "carpet": "tapete", "doodad": "enfeite"}


def _procurar_pincel(t):
    j, r = jogo(), []
    for p in sorted(j.pinceis.por_nome.values(), key=lambda p: (p.tipo, p.nome)):
        if not all(w in p.nome or w == NOMES_PINCEL[p.tipo] for w in t.split()):
            continue
        ids = [i for i, _ in p.itens] + [i for v in p.formas.values() for i, _ in v]
        for um, varios in p.alternativas:
            ids += [i for i, _ in um] + [i for partes, _ in varios for *_, peca in partes for i in peca]
        if ids:  # alguns pinceis do Remere's vem sem item nenhum
            k = j.graficos.tipo(ids[0])
            r.append(f"{p.nome} ({NOMES_PINCEL[p.tipo]}{', bloqueia' if k.bloqueia else ''}, ex.: {ids[0]} {k.nome})")
    return _lista(r, 100, "\n") or "Nenhum pincel. Tente uma palavra só, em inglês."


def _procurar_lugar(t):
    j = jogo()
    r = [f"cidade {n}: templo em [{x}, {y}, {z}]" for n, x, y, z in j.base.cidades.values() if t in n.lower()]
    r += [f"ponto marcado '{n}': {list(p)}" for n, p in j.base.pontos.items() if t in n.lower()]
    onde = defaultdict(list)
    for pos, c in j.criaturas.items():
        for m in c.get("m", ()):
            if t in m["nome"].lower():
                onde[m["nome"]].append(pos)
        r += [f"NPC {n['nome']}: {list(pos)}" for n in c.get("n", ()) if t in n["nome"].lower()]
    # O nome exato primeiro: "dragon" tambem acha "Dragon Lord"
    for nome in sorted(onde, key=lambda n: (n.lower() != t, -len(onde[n])))[:8]:
        ninhos = _ninhos(onde[nome])
        r.append(f"monstro {nome}: {len(onde[nome])} no mapa, em {len(ninhos)} lugares. Maiores:")
        for ninho in ninhos[:12]:
            (x1, y1, z), (x2, y2, _) = map(min, zip(*ninho)), map(max, zip(*ninho))
            junto = Counter(m["nome"] for (x, y, k), c in j.criaturas.items() if k == z and x1 <= x <= x2 and y1 <= y <= y2 for m in c.get("m", ()))
            r.append(f"  area [{x1}, {y1}, {x2}, {y2}] z {z}: " + ", ".join(f"{q} {n}" for n, q in junto.most_common(6)))
    scripts = defaultdict(set)
    for x, y, z, arq, linha, perto in j.lugares_nos_scripts:
        if t in arq.lower().replace("_", " ") or t in arq.lower() or t in perto:
            scripts[arq].add(f"[{x}, {y}, {z}] (linha {linha})")
    for arq in sorted(scripts, key=lambda a: (t.replace(" ", "_") not in a.lower(), a))[:15]:
        r.append(f"script {arq}: {_lista(sorted(scripts[arq]), 8)}")
    return "\n".join(r) or "Nada encontrado. Use o nome em inglês, como no jogo."


def _ninhos(pontos, perto=14):
    """Junta pontos proximos do mesmo andar; os maiores primeiro."""
    casas, grupos = defaultdict(list), []
    for p in pontos:
        casas[p[0] // perto, p[1] // perto, p[2]].append(p)
    while casas:
        grupo, fila = [], [next(iter(casas))]
        while fila:
            a, b, z = fila.pop()
            if (a, b, z) in casas:
                grupo += casas.pop((a, b, z))
                fila += [(a + dx, b + dy, z) for dx, dy in plantas.VOLTA]
        grupos.append(grupo)
    return sorted(grupos, key=len, reverse=True)


@ferramenta("Desenha uma área em imagem, com os gráficos do jogo, régua de coordenadas e o nome das criaturas. Confira cada etapa com ela. "
            "Até umas 40 x 40 dá para ver cada item; maior que isso serve para o conjunto.", "area z", le=True,
            mapa=com("Mapa em edição. Sem ele, mostra o mapa do jogo.", TEXTO), area=AREA, z=Z,
            abaixo=com("Quantos andares de baixo aparecem onde não há chão (padrão 0).", INTEIRO), grade=com("Régua e linhas (padrão sim).", SIM),
            criaturas=com("Mostrar monstros e NPCs (padrão sim).", SIM))
def ver(area, z, mapa="", abaixo=0, grade=True, criaturas=True):
    caixa = _area(area, z, 30000)
    return desenhar_png(jogo().graficos, _leitor(mapa).quadrado, caixa, z, jogo().roupa, max(0, min(abaixo, 15 - z, 7)), grade, criaturas)


def _resumo(q):
    """O quadrado em termos de pincel, do jeito que desenhar aceita."""
    pin, gr = jogo().pinceis, jogo().graficos
    chao, parede = pin.chao(q), pin.parede(q)
    chao = chao.nome if chao else next((i["id"] for i in q["i"] if gr.tipo(i["id"]).camada == CHAO), None)
    return tuple(n for n in (chao, parede and pin.paredes[parede["id"]][0].nome) if n is not None)


@ferramenta("Lê uma área como texto: um desenho em que cada letra é uma combinação de pincéis, com legenda que pode ser reusada em desenhar. "
            "Com detalhes, lista cada item de cada quadrado (áreas pequenas).", "area z", le=True,
            mapa=com("Mapa em edição. Sem ele, lê o mapa do jogo.", TEXTO), area=AREA, z=Z, detalhes=com("Listar item por item, até 400 quadrados.", SIM))
def ler(area, z, mapa="", detalhes=False):
    x1, y1, x2, y2 = caixa = _area(area, z, 400 if detalhes else 14400)
    j, le = jogo(), _leitor(mapa).quadrado
    cheios = {p: q for p in _pontos(caixa, z) if (q := le(*p)) and q["i"]}

    def dizer(i):
        return f"{json.dumps(i, ensure_ascii=False) if len(i) > 1 else i['id']} {j.graficos.tipo(i['id']).nome}"
    if not cheios:
        return "Área vazia."
    if detalhes:
        r = []
        for p, q in cheios.items():
            extra = {a: v for a, v in q.items() if a != "i"}
            r.append(f"{list(p)}: " + ", ".join(map(dizer, q["i"])) + (f" | {json.dumps(extra, ensure_ascii=False)}" if extra else ""))
        return "\n".join(r)
    chaves, especiais, bichos = {}, [], Counter()
    for p, q in cheios.items():
        chaves[p] = _resumo(q), not j.anda(q)
        bichos.update(c["nome"] for c in q.get("m", []) + q.get("n", []))
        for i in q["i"]:
            andar = j.graficos.tipo(i["id"]).andar
            if i.keys() - {"id", "qtd"} or andar:
                especiais.append(f"{list(p)} {dizer(i)}{f' (andar: {andar})' if andar else ''}")
    letras, livres = {}, (iter("#%&@=+$"), iter("XYZWVUTSRQPONMLKJIHGFEDCBA"), iter(".,:;'~-_^*abcdefghijklmnopqrstuvwxyz"))
    legenda = []
    for chave, _ in Counter(chaves.values()).most_common():
        nomes, preso = chave
        letras[chave] = next(livres[0 if len(nomes) > 1 else 1 if preso else 2], "?")
        legenda.append(f"  {json.dumps(letras[chave])}: {json.dumps(nomes, ensure_ascii=False)}{' (não anda)' if preso and len(nomes) < 2 else ''}")
    linhas = ["".join(letras[chaves[x, y, z]] if (x, y, z) in chaves else " " for x in range(x1, x2 + 1)) for y in range(y1, y2 + 1)]
    return (f"origem [{x1}, {y1}, {z}]\n" + "\n".join(linhas) + "\nlegenda:\n" + "\n".join(legenda) +
            (f"\ncriaturas: {_lista(f'{n} {c}' for c, n in bichos.most_common())}" if bichos else "") +
            (f"\nespeciais:\n  {_lista(especiais, 40, chr(10) + '  ')}" if especiais else ""))


@ferramenta("Estuda o estilo de uma área para imitar: pincéis de chão e parede, enfeites com a cobertura, monstros com a densidade, "
            "o que troca de andar e os scripts do jogo que mexem ali. Use numa hunt real antes de criar uma parecida.", "area z", le=True,
            mapa=com("Mapa em edição. Sem ele, estuda o mapa do jogo.", TEXTO), area=AREA, z=Z)
def analisar(area, z, mapa=""):
    caixa = _area(area, z)
    j, le = jogo(), _leitor(mapa).quadrado
    pin, gr = j.pinceis, j.graficos
    chaos, paredes, enfeites, soltos, bichos, tempos, andam, andares = Counter(), Counter(), Counter(), Counter(), Counter(), [], 0, []
    for p in _pontos(caixa, z):
        q = le(*p)
        if not q:
            continue
        andam += j.anda(q)
        for m in q.get("m", ()):
            bichos[m["nome"]] += 1
            tempos.append(m["tempo"])
        for i in q["i"]:
            n, t = i["id"], gr.tipo(i["id"])
            if t.andar:
                andares.append(f"{t.nome} ({t.andar}) {list(p)}")
            if t.camada == CHAO:
                chaos[(pin.chaos[n].nome if n in pin.chaos else f"item {n} {t.nome}") + (" [não anda]" if t.bloqueia else "")] += 1
            elif n in pin.paredes:
                paredes[pin.paredes[n][0].nome] += 1
            elif n in pin.eh_borda:
                continue
            elif n in pin.enfeites or n in pin.tapetes:
                enfeites[(pin.enfeites.get(n) or pin.tapetes[n]).nome] += 1
            else:
                soltos[f"{n} {t.nome}"] += 1
    piso, total = max(1, andam), sum(bichos.values())

    def contar(c, n):
        return _lista((f"{nome} ({v})" for nome, v in c.most_common()), n) or "nenhum"
    r = [f"quadrados onde se anda: {andam}", f"chão: {contar(chaos, 15)}", f"paredes: {contar(paredes, 10)}",
         "enfeites (pincel, % do chão): " + (_lista((f"{n} ({v * 100 / piso:.1f}%)" for n, v in enfeites.most_common()), 25) or "nenhum"),
         f"itens soltos: {contar(soltos, 25)}",
         f"monstros: {contar(bichos, 40)}" + (f"; um a cada {piso / total:.0f} quadrados, voltam em {sorted(tempos)[total // 2]} s" if total else ""),
         "troca de andar: " + (_lista(andares, 12) or "nada")]
    return "\n".join(r if mapa else [*r, _scripts_em(caixa, z, z)])


def _scripts_em(caixa, z1, z2):
    x1, y1, x2, y2 = caixa
    por = defaultdict(set)
    for x, y, z, arq, linha, _ in jogo().lugares_nos_scripts:
        if x1 <= x <= x2 and y1 <= y <= y2 and z1 <= z <= z2:
            por[arq].add(f"[{x}, {y}, {z}] linha {linha}")
    if not por:
        return "scripts do jogo que mexem aqui: nenhum"
    return (f"scripts do jogo que mexem aqui (em {jogo().dados.replace(os.sep, '/')}):\n  " +
            _lista((f"{a}: {_lista(sorted(p), 6)}" for a, p in sorted(por.items())), 20, "\n  "))


# ---------------------------------------------------------------- editar

PECA = ("Cada peça pode ser: nome de pincel ('cave', 'stone wall'); número de item; {\"id\": 2472, \"aid\": 1000, \"texto\": \"...\", \"destino\": [x, y, z], \"dentro\": [...]}; "
        "{\"pincel\": \"stone wall\", \"porta\": \"normal\"} (ou quest, level, archway, window, hatch_window); "
        "{\"monstro\": \"Dragon\", \"tempo\": 90}; {\"npc\": \"Sam\"}; {\"marca\": \"protecao\"} (ou sem_pvp, sem_sair, pvp).")
ORDEM = {"ground": 0, "wall": 1, "carpet": 2}


def _aplicar(p, rnd, pedidos, limpar):
    """pedidos: [(posicao, pecas)]. Chao primeiro, depois parede, tapete, porta e o resto."""
    j, por_pincel, portas, resto = jogo(), defaultdict(list), [], []
    pedidos = [(tuple(posicao(pos)), pecas if isinstance(pecas, list) else [pecas]) for pos, pecas in pedidos]
    for pos, pecas in pedidos:
        if limpar:
            p.trocar(pos, {"i": []})
        for peca in pecas:
            if isinstance(peca, str):
                peca = {"pincel": peca}
            if not isinstance(peca, dict) or "pincel" not in peca:
                resto.append((pos, peca))
                continue
            pin = j.pincel(peca["pincel"])
            if pin.tipo in ORDEM:
                por_pincel[pin.nome].append(pos)
            else:
                resto.append((pos, pin))
            if peca.get("porta"):
                portas.append((pos, pin, peca))
    for pin in sorted((j.pincel(n) for n in por_pincel), key=lambda q: (ORDEM[q.tipo], q.ordem)):
        p.pintar(rnd, por_pincel[pin.nome], pin)
    if limpar:
        p.encaixar(rnd, [pos for pos, _ in pedidos])
    for pos, pin, peca in portas:
        _porta(p, pos, pin, peca["porta"], peca.get("aid"))
    for pos, peca in resto:
        _por_peca(p, rnd, pos, peca)


def _por_peca(p, rnd, pos, peca):
    j, q = jogo(), p.mexer(*pos)
    if isinstance(peca, pj.Pincel):
        p.enfeitar(rnd, *pos, peca)
    elif isinstance(peca, dict) and ("monstro" in peca or "npc" in peca):
        monstro = "monstro" in peca
        c = {"nome": j.monstro(peca["monstro"]) if monstro else j.npc(peca["npc"]),
             "tempo": int(peca.get("tempo", 90 if monstro else 60)), "raio": int(peca.get("raio", 3 if monstro else 1))}
        if peca.get("dir"):
            c["dir"] = int(peca["dir"])
        q.setdefault("m" if monstro else "n", []).append(c)
    elif isinstance(peca, dict) and "marca" in peca:
        if peca["marca"] not in MARCAS:
            raise ErroMapa(f"Marca desconhecida: {peca['marca']}. Use {', '.join(MARCAS)}.")
        q["f"] = q.get("f", 0) | MARCAS[peca["marca"]]
    elif isinstance(peca, (dict, int)):
        it = j.item(peca)
        if j.graficos.tipo(it["id"]).camada == CHAO:
            q["i"] = [it] + [i for i in q["i"] if j.graficos.tipo(i["id"]).camada != CHAO]
        else:
            q["i"].append(it)
    else:
        raise ErroMapa(f"Não entendi a peça {peca!r}. {PECA}")


def _porta(p, pos, pin, tipo, aid=None):
    """Troca a parede deste quadrado por uma porta fechada (ou janela, ou arco) do mesmo pincel."""
    tipo = {"level": "magic"}.get(tipo, tipo)
    j, q = jogo(), p.mexer(*pos)
    parede = j.pinceis.parede(q)
    forma = parede and j.pinceis.paredes[parede["id"]][1]
    ids = pin.portas.get((forma, tipo, False)) or (pin.portas.get((forma, tipo, True)) if "window" in tipo or tipo == "archway" else None)
    if not ids:
        tem = sorted({t for f, t, _ in pin.portas if f == forma})
        raise ErroMapa(f"O pincel '{pin.nome}' não tem porta '{tipo}' para a parede em {list(pos)} (peça {forma}). "
                       f"{'Tem: ' + ', '.join(tem) + '.' if tem else 'A porta precisa de parede dos dois lados, em linha reta.'}")
    novo = {"id": next((i for i in ids if i in j.portas_fechadas), ids[0])}
    if aid:
        novo["aid"] = aid
    q["i"] = [j.item(novo) if i is parede else i for i in q["i"]]


@ferramenta("Desenha uma planta em texto: cada letra vira as peças da legenda. É o melhor jeito de reproduzir um mapa a partir de imagem ou de memória. "
            "Espaço não mexe no quadrado. Bordas e encaixes de parede são automáticos. " + PECA, "mapa origem linhas legenda", mapa=MAPA,
            origem=com("[x, y, z] da primeira letra da primeira linha.", POS), linhas={"type": "array", "items": TEXTO, "description": "Uma linha de texto por y."},
            legenda={"type": "object", "description": "Letra -> peça ou lista de peças. Ex.: {\"#\": [\"cave\", \"stone wall\"], \".\": \"cave\", \"D\": [\"cave\", {\"monstro\": \"Dragon\"}]}"},
            limpar=com("Esvaziar cada quadrado antes (padrão sim). Com não, soma ao que existe.", SIM), semente=SEMENTE)
def desenhar(mapa, origem, linhas, legenda, limpar=True, semente=None):
    x, y, z = posicao(origem)
    letras = [(dx, dy, letra) for dy, linha in enumerate(linhas) for dx, letra in enumerate(linha) if letra != " " or " " in legenda]
    if falta := {letra for *_, letra in letras} - legenda.keys():
        raise ErroMapa(f"Letras sem legenda: {' '.join(sorted(falta))}")
    if not letras:
        raise ErroMapa("O desenho está vazio.")
    rnd, semente = _sorteio(semente)
    fim = [x + max(map(len, linhas)) - 1, y + len(linhas) - 1, z]
    with Aberto(mapa, f"desenhar de {[x, y, z]} a {fim}") as p:
        _aplicar(p, rnd, [((x + dx, y + dy, z), legenda[letra]) for dx, dy, letra in letras], limpar)
    return f"Desenhados {len(letras)} quadrados, de {[x, y, z]} a {fim} (semente {semente})."


@ferramenta("Passa um pincel numa forma. Chão ganha borda com o vizinho e parede se encaixa sozinha. Para uma sala: chão no retângulo todo e parede no contorno.",
            "mapa pincel forma z", mapa=MAPA, pincel=com("Nome do pincel (procurar tipo pincel).", TEXTO),
            forma={"enum": ["retangulo", "contorno", "elipse", "linha", "pontos"]}, z=Z,
            area=com("Para retangulo, contorno e elipse: [x1, y1, x2, y2].", AREA),
            pontos={"type": "array", "items": {"type": "array", "items": INTEIRO, "minItems": 2, "maxItems": 2}, "description": "Para linha (passa por todos) e pontos: [[x, y], ...]"},
            largura=com("Largura da linha (padrão 1).", INTEIRO), semente=SEMENTE)
def pintar(mapa, pincel, forma, z, area=None, pontos=None, largura=1, semente=None):
    pin = jogo().pincel(pincel)
    if forma in ("linha", "pontos"):
        if not pontos:
            raise ErroMapa("Diga os pontos.")
        feitos = {tuple(p) for p in pontos}
        if forma == "linha":
            lado = range(-(largura // 2), largura - largura // 2)
            for (x1, y1), (x2, y2) in zip(pontos, pontos[1:]):
                n = max(abs(x2 - x1), abs(y2 - y1), 1)
                feitos |= {(round(x1 + (x2 - x1) * k / n) + a, round(y1 + (y2 - y1) * k / n) + b) for k in range(n + 1) for a in lado for b in lado}
        posicoes = [tuple(posicao((x, y, z))) for x, y in feitos]
    else:
        if not area:
            raise ErroMapa("Diga a area.")
        x1, y1, x2, y2 = caixa = _area(area, z)
        posicoes = _pontos(caixa, z)
        if forma == "contorno":
            posicoes = [p for p in posicoes if p[0] in (x1, x2) or p[1] in (y1, y2)]
        elif forma == "elipse":
            posicoes = [p for p in posicoes if math.hypot((p[0] * 2 - x1 - x2) / (x2 - x1 + 1), (p[1] * 2 - y1 - y2) / (y2 - y1 + 1)) <= 1]
    rnd, semente = _sorteio(semente)
    with Aberto(mapa, f"pintar {pin.nome}: {forma} de {len(posicoes)} quadrados") as p:
        p.pintar(rnd, posicoes, pin)
    return f"Pintados {len(posicoes)} quadrados com '{pin.nome}' (semente {semente})."


@ferramenta("Põe peças em quadrados específicos, somando ao que existe: placa, porta, NPC, monstro, zona de proteção, móvel. " + PECA, "mapa quadrados", mapa=MAPA,
            quadrados={"type": "array", "items": {"type": "object", "properties": {"em": POS, "pecas": {"type": "array"}, "limpar": com("Esvaziar o quadrado antes.", SIM)},
                                                  "required": ["em", "pecas"], "additionalProperties": False}}, semente=SEMENTE)
def colocar(mapa, quadrados, semente=None):
    if not all(isinstance(q, dict) and "em" in q and "pecas" in q for q in quadrados):
        raise ErroMapa("Cada quadrado é {\"em\": [x, y, z], \"pecas\": [...]}.")
    rnd, _ = _sorteio(semente)
    with Aberto(mapa, f"colocar em {len(quadrados)} quadrados") as p:
        for limpar in (True, False):
            _aplicar(p, rnd, [(q["em"], q["pecas"]) for q in quadrados if bool(q.get("limpar")) == limpar], limpar)
    return f"Feito em {len(quadrados)} quadrados."


@ferramenta("Remove de uma área, do que você fez ou do mapa original do jogo: tudo (vira vazio, sem chão), criaturas, enfeites (o que não é chão, borda nem parede), "
            "paredes ou itens de um número. Pega vários andares com z_ate. Depois de instalado, o que saiu do mapa original some do jogo, e volta com desinstalar. "
            "Casas do jogo nunca são removidas. Olhe a área com ver antes.", "mapa area z o_que", mapa=MAPA, area=AREA, z=Z,
            z_ate=com("Último andar, para remover vários de uma vez.", Z),
            o_que={"enum": ["tudo", "criaturas", "enfeites", "paredes", "item"]}, id=com("Número, quando o_que é item.", INTEIRO))
def apagar(mapa, area, z, o_que, z_ate=None, id=None):
    pin, gr, n, casas, do_jogo = jogo().pinceis, jogo().graficos, 0, 0, 0
    z_ate = z if z_ate is None else z_ate
    if z_ate < z:
        raise ErroMapa("z_ate precisa ser maior ou igual a z.")
    caixa = _area(area, z)
    pontos = [pos for k in range(z, z_ate + 1) for pos in _pontos(caixa, k)]
    if o_que == "item" and id is None:
        raise ErroMapa("Diga o id do item.")

    def fica(i):
        i = i["id"]
        if o_que == "enfeites":
            return gr.tipo(i).camada == CHAO or i in pin.eh_borda or i in pin.paredes
        return i not in pin.paredes if o_que == "paredes" else i != id
    with Aberto(mapa, f"apagar {o_que} em {area} z {z}" + (f" a {z_ate}" if z_ate > z else "")) as p:
        for pos in pontos:
            q = p.quadrado(*pos)
            if not q:
                continue
            if o_que == "tudo":
                novo = {"i": []}
            elif o_que == "criaturas":
                novo = {k: v for k, v in q.items() if k not in ("m", "n")}
            else:
                novo = {**q, "i": [i for i in q["i"] if fica(i)]}
            if novo == q:
                continue
            if "h" in q and o_que != "criaturas":
                casas += 1
                continue
            n += 1
            do_jogo += pos not in p.quadrados
            novo.pop("h", None)
            p.trocar(pos, novo)
        if o_que in ("tudo", "paredes"):
            p.encaixar(random.Random(0), pontos)
    r = [f"Mudaram {n} quadrados" + (f", {do_jogo} deles do mapa original do jogo." if do_jogo else ".")]
    if casas:
        r.append(f"{casas} quadrados são de casas do jogo e ficaram como estavam: podem ter itens de jogadores.")
    if do_jogo and o_que == "tudo":
        r.append(_scripts_em(caixa, z, z_ate))
    return "\n".join(r)


@ferramenta("Copia uma área, com itens, criaturas e vários andares, do mapa do jogo, de outro mapa em edição ou de um .otbm. É o jeito fiel de reproduzir uma hunt ou quest que existe. "
            "Teleporte que aponta para dentro da área passa a apontar para a cópia. Informa os scripts do jogo ligados ao original, que não vêm junto.",
            "mapa area z para", mapa=com("Mapa que recebe a cópia.", TEXTO), area=com("Área de origem: [x1, y1, x2, y2].", AREA), z=com("Andar de origem (o mais alto, se forem vários).", Z),
            z_ate=com("Último andar de origem, para copiar vários de uma vez.", Z), para=com("[x, y, z] que recebe o canto x1, y1 do andar z.", POS),
            fonte=com("'jogo' (padrão), nome de um mapa em edição ou caminho de um .otbm.", TEXTO), criaturas=com("Copiar monstros e NPCs (padrão sim).", SIM))
def copiar(mapa, area, z, para, z_ate=None, fonte="jogo", criaturas=True):
    x1, y1, x2, y2 = caixa = _area(area, z)
    z_ate = z if z_ate is None else z_ate
    if z_ate < z:
        raise ErroMapa("z_ate precisa ser maior ou igual a z.")
    px, py, pz = posicao(para)
    posicao([px + x2 - x1, py + y2 - y1, pz + z_ate - z])
    dx, dy, dz = px - x1, py - y1, pz - z
    if fonte.lower().endswith(".otbm"):
        quadrados = _otbm_com_criaturas(fonte)

        def le(*p):
            return quadrados.get(p)
    else:
        le = _leitor(fonte).quadrado
    fora, uids, casas, novos = [], 0, 0, {}

    def mudar(it):
        nonlocal uids
        it = dict(it)
        uids += it.pop("uid", None) is not None
        if d := it.get("destino"):
            if x1 <= d[0] <= x2 and y1 <= d[1] <= y2 and z <= d[2] <= z_ate:
                it["destino"] = [d[0] + dx, d[1] + dy, d[2] + dz]
            elif any(d):
                fora.append(d)
        if "dentro" in it:
            it["dentro"] = [mudar(i) for i in it["dentro"]]
        return it
    for k in range(z, z_ate + 1):
        for x, y, _ in _pontos(caixa, k):
            q = le(x, y, k)
            if not q or not q["i"]:
                continue
            casas += "h" in q
            novo = {"i": [mudar(i) for i in q["i"]]}
            if "f" in q:
                novo["f"] = q["f"]
            if criaturas:
                novo.update({t: [dict(c) for c in q[t]] for t in "mn" if t in q})
            novos[x + dx, y + dy, k + dz] = novo
    with Aberto(mapa, f"copiar de {fonte} {area} z {z} a {z_ate} para {para}") as p:
        for pos, q in novos.items():
            p.trocar(pos, q)
    r = [f"Copiados {len(novos)} quadrados para [{px}, {py}, {x2 + dx}, {y2 + dy}] z {pz}" + (f" a {z_ate + dz}" if z_ate > z else "") + f"; deslocamento {[dx, dy, dz]}."]
    if fora:
        r.append(f"Teleportes que ainda levam ao lugar original: {_lista(fora, 10)}. Refaça com ligar.")
    if uids:
        r.append(f"{uids} itens perderam o uid, que não pode repetir no servidor.")
    if casas:
        r.append(f"{casas} quadrados eram de casa e viraram chão comum.")
    if fonte == "jogo":
        s = _scripts_em(caixa, z, z_ate)
        r.append(s + ("" if s.endswith("nenhum") else "\nEles só valem no lugar original. Leia os arquivos e refaça o que importa com missao."))
    return "\n".join(r)


def _otbm_com_criaturas(arquivo):
    if not os.path.isfile(arquivo):
        raise ErroMapa(f"Não achei o arquivo {arquivo}.")
    if os.path.getsize(arquivo) > 40_000_000:
        raise ErroMapa("Arquivo grande demais para ler inteiro (limite de 40 MB). O mapa do jogo se copia com fonte 'jogo'.")
    quadrados = otbm.ler(arquivo)[0]
    for t, fim in (("m", "monster"), ("n", "npc")):
        for pos, c in pj.ler_criaturas(arquivo[:-5] + f"-{fim}.xml", fim):
            if pos in quadrados:
                quadrados[pos].setdefault(t, []).append(c)
    return quadrados


# ---------------------------------------------------------------- gerar, decorar, povoar

PADROES = {"caverna": ("cave", "earth"), "arena": ("cave", "earth"), "masmorra": ("white marble floor", "stone wall"), "ilha": ("grass", "sea")}


@ferramenta("Gera a planta de um lugar novo já pintada. caverna: câmaras ligadas por túneis, com voltas, para hunt. masmorra: salas e corredores com paredes. "
            "arena: sala oval de chefe. ilha: terra com praia e mar. Depois use decorar, povoar e ligar.", "mapa tipo origem largura altura", mapa=MAPA,
            tipo={"enum": list(PADROES)}, origem=com("[x, y, z] do canto de cima à esquerda.", POS),
            largura=com("De 12 a 200.", INTEIRO), altura=com("De 12 a 200.", INTEIRO), chao=com("Pincel do chão (padrão: cave, white marble floor ou grass).", TEXTO),
            parede=com("caverna e arena: pincel de chão bloqueado em volta (padrão earth). masmorra: pincel de parede (padrão stone wall). ilha: mar (padrão sea).", TEXTO),
            praia=com("ilha: pincel da beirada (padrão sand; vazio para nenhum).", TEXTO), salas=com("Quantas câmaras ou salas. Sem ele, conforme o tamanho.", INTEIRO),
            corredor=com("Largura dos corredores, 2 a 7 (padrão 3).", INTEIRO), voltas=com("0 a 1: quanto os caminhos se cruzam (padrão 0.35).", NUMERO), semente=SEMENTE)
def gerar(mapa, tipo, origem, largura, altura, chao=None, parede=None, praia="sand", salas=0, corredor=3, voltas=.35, semente=None):
    ox, oy, z = posicao(origem)
    if not (12 <= largura <= 200 and 12 <= altura <= 200):
        raise ErroMapa("largura e altura vão de 12 a 200.")
    posicao([ox + largura, oy + altura, z])
    piso = jogo().pincel(chao or PADROES[tipo][0], "ground")
    volta = jogo().pincel(parede or PADROES[tipo][1], "wall" if tipo == "masmorra" else "ground")
    beira = jogo().pincel(praia, "ground") if tipo == "ilha" and praia else None
    rnd, semente = _sorteio(semente)
    planta, centros = getattr(plantas, tipo)(rnd, largura, altura, salas=salas, largura=max(2, min(7, corredor)), voltas=voltas)
    if tipo == "ilha":
        tudo = {(x, y) for x in range(largura) for y in range(altura)}
        miolo = plantas.encolher(planta, 2) if beira else planta
        camadas = [(tudo - planta, volta), (planta - miolo, beira), (miolo, piso)]
    elif tipo == "masmorra":
        tudo = plantas.crescer(planta, 1)
        camadas = [(tudo, piso), (tudo - planta, volta)]
    else:
        aberto = planta
        if any(jogo().graficos.tipo(i).bloqueia for i in jogo().pinceis.borda_no_chao(piso, volta)):
            aberto = plantas.sem_fiapo(plantas.crescer(planta, 1))  # a beira da rocha fica em cima do chao e bloqueia
        tudo = {(x, y) for x, y in plantas.crescer(aberto, 3) if 0 <= x < largura and 0 <= y < altura}
        camadas = [(tudo - aberto, volta), (aberto, piso)]

    def no_mapa(ps):
        return [(ox + x, oy + y, z) for x, y in sorted(ps)]
    with Aberto(mapa, f"gerar {tipo} {largura} x {altura} em {origem} (semente {semente})") as p:
        for pos in no_mapa(tudo):
            p.trocar(pos, {"i": []})
        for ps, pin in camadas:
            if ps:
                p.pintar(rnd, no_mapa(ps), pin)
    a, b = max(((a, b) for a in centros for b in centros), key=lambda ab: math.dist(*ab))
    return (f"{tipo} pronta (semente {semente}): {len(planta)} quadrados de chão em {_caixa(no_mapa(tudo))}.\n"
            f"Centros das salas: {_lista(map(list, (no_mapa([c])[0] for c in centros)))}\n"
            f"Mais distantes entre si, bons para entrada e fim: {list(no_mapa([a])[0])} e {list(no_mapa([b])[0])}")


def _chao_livre(p, caixa, z, chao=None):
    """Onde se anda nesta area -> se nao ha nada especial ali (escada, portal, item com funcao)."""
    j, r = jogo(), {}
    for pos in _pontos(caixa, z):
        q = p.quadrado(*pos)
        if q and j.anda(q, porta=False) and (not chao or getattr(j.pinceis.chao(q), "nome", "") == chao):
            r[pos] = not any(len(i) > 1 or j.graficos.tipo(i["id"]).andar or i["id"] in pj.CORDA for i in q["i"])
    return r


@ferramenta("Espalha enfeites sorteados pelo chão livre: pedras, ossos, cogumelos, árvores, cristais. O que bloqueia nunca fecha uma passagem nem tapa escada, porta ou monstro.",
            "mapa area z enfeites", mapa=MAPA, area=AREA, z=Z,
            enfeites={"type": "array", "items": TEXTO, "description": "Pincéis de enfeite (procurar tipo pincel; analisar mostra os de uma hunt real)."},
            cobertura=com("% do chão que recebe enfeite (padrão 6). Hunts do jogo costumam ficar entre 3 e 15.", NUMERO),
            chao=com("Só em cima deste pincel de chão.", TEXTO), na_parede=com("0 a 1: preferência por encostar na parede (padrão 0.5).", NUMERO), semente=SEMENTE)
def decorar(mapa, area, z, enfeites, cobertura=6, chao=None, na_parede=.5, semente=None):
    j, caixa = jogo(), _area(area, z)
    pinceis = [j.pincel(e, "doodad") for e in enfeites]
    if not pinceis or not all(p.alternativas for p in pinceis):
        raise ErroMapa("Diga ao menos um pincel de enfeite que tenha itens.")
    chao = j.pincel(chao, "ground").nome if chao else None
    rnd, semente = _sorteio(semente)
    with Aberto(mapa, f"decorar {area} z {z}: {', '.join(enfeites)} (semente {semente})") as p:
        livre = _chao_livre(p, caixa, z, chao)
        bons = [pos for pos, ok in livre.items() if ok and not p.quadrado(*pos).keys() & {"m", "n"}]
        if not bons:
            raise ErroMapa("Não há chão livre nessa área.")
        sobram, tapados, feitos, usados = set(bons), {}, 0, set()

        def anda(x, y):
            if (x, y) not in tapados:
                tapados[x, y] = not j.anda(p.quadrado(x, y, z))
            return not tapados[x, y]
        junto = {(x, y) for x, y, _ in bons if any(not anda(x + dx, y + dy) for dx, dy in plantas.LADOS)}
        alvo = round(len(livre) * cobertura / 100)
        for _ in range(alvo * 15):
            if len(usados) >= alvo:
                break
            x, y, _ = rnd.choice(bons)
            if (x, y) not in junto and rnd.random() < na_parede:
                continue
            tentou = []

            def cabe(a, b, c, bloqueia):
                if (a, b, c) not in sobram or (bloqueia and plantas.fecha_passagem(anda, a, b)):
                    return False
                tentou.append((a, b, c))
                if bloqueia:
                    tapados[a, b] = True  # as outras partes do mesmo enfeite contam com esta no lugar
                return True
            if p.enfeitar(rnd, x, y, z, rnd.choice(pinceis), cabe):
                feitos += 1
                usados.update(tentou)
                sobram.difference_update(tentou)
            else:
                for a, b, _ in tentou:
                    tapados[a, b] = False
    return f"{feitos} enfeites em {len(usados)} quadrados, de {len(livre)} onde se anda (semente {semente})."


@ferramenta("Distribui monstros pelo chão onde se anda, com distância entre eles e longe da entrada.", "mapa area z monstros", mapa=MAPA, area=AREA, z=Z,
            monstros={"type": "object", "additionalProperties": NUMERO, "description": "Nome -> proporção. Ex.: {\"Dragon\": 4, \"Dragon Lord\": 1}"},
            um_a_cada=com("Quadrados de chão por monstro (padrão 25). analisar mostra o de uma hunt real.", INTEIRO),
            grupo=com("Quantos nascem juntos (padrão 1).", INTEIRO), tempo=com("Segundos para voltar (padrão 90).", INTEIRO),
            evitar={"type": "array", "items": POS, "description": "Posições que ficam sem monstro em volta, como a entrada."}, raio_evitar=com("Padrão 7.", INTEIRO),
            substituir=com("Tirar os monstros que já estão na área (padrão não).", SIM), semente=SEMENTE)
def povoar(mapa, area, z, monstros, um_a_cada=25, grupo=1, tempo=90, evitar=(), raio_evitar=7, substituir=False, semente=None):
    j, caixa = jogo(), _area(area, z)
    nomes = {j.monstro(n): v for n, v in monstros.items() if v > 0}
    if not nomes or min(um_a_cada, grupo, tempo) < 1:
        raise ErroMapa("Diga ao menos um monstro com proporção maior que zero; um_a_cada, grupo e tempo começam em 1.")
    evitar = [posicao(e) for e in evitar]
    rnd, semente = _sorteio(semente)
    with Aberto(mapa, f"povoar {area} z {z}: {', '.join(nomes)} (semente {semente})") as p:
        livre, postos = _chao_livre(p, caixa, z), []
        for pos in livre:
            if p.quadrado(*pos).get("m"):
                if substituir:
                    p.mexer(*pos).pop("m")
                else:
                    postos.append(pos)

        def serve(pos):
            q = p.quadrado(*pos)
            return (livre[pos] and pos not in postos and not q.get("n") and not q.get("f", 0) & MARCAS["protecao"] and
                    all(e[2] != z or max(abs(pos[0] - e[0]), abs(pos[1] - e[1])) > raio_evitar for e in evitar))
        bons = [pos for pos in livre if serve(pos)]
        alvo, feitos, folga = max(1, len(livre) // um_a_cada), Counter(), math.sqrt(um_a_cada * grupo) * 1.1
        while feitos.total() < alvo and folga > .8:  # comeca bem espalhado e aperta ate caber
            rnd.shuffle(bons)
            for q in bons:
                if feitos.total() >= alvo:
                    break
                if any(math.dist(q, o) < folga for o in postos):
                    continue
                perto = sorted((o for o in bons if o not in postos and max(abs(o[0] - q[0]), abs(o[1] - q[1])) <= 2), key=lambda o: math.dist(o, q))
                for o in perto[:min(grupo, alvo - feitos.total())]:
                    nome = rnd.choices(list(nomes), list(nomes.values()))[0]
                    p.mexer(*o)["m"] = [{"nome": nome, "tempo": tempo, "raio": 3}]
                    postos.append(o)
                    feitos[nome] += 1
            folga *= .8
    return f"{feitos.total()} monstros em {len(livre)} quadrados: {_lista(f'{v} {n}' for n, v in feitos.items())} (semente {semente})."


# ---------------------------------------------------------------- ligar e missao

@ferramenta("Liga dois pontos. teleporte: portal em 'de' que leva a 'para' (para ida e volta, chame duas vezes, chegando ao lado do outro portal). "
            "escada: buraco em 'de' e, no mesmo x, y do andar de baixo, escada para voltar; quem sobe sai em y + 1. corda: igual, mas volta com corda.",
            "mapa tipo de", mapa=MAPA, tipo={"enum": ["teleporte", "escada", "corda"]}, de=POS, para=com("Destino do teleporte.", POS),
            item=com("Outro item no lugar do portal (1949) ou do buraco (385), se quiser outro visual.", INTEIRO))
def ligar(mapa, tipo, de, para=None, item=None):
    x, y, z = posicao(de)
    j, avisos = jogo(), []

    def so_chao(q):
        return [i for i in q["i"] if j.graficos.tipo(i["id"]).camada == CHAO]
    with Aberto(mapa, f"ligar {tipo} {de}" + (f" a {para}" if para else "")) as p:
        q = p.mexer(x, y, z)
        if tipo == "teleporte":
            if not para:
                raise ErroMapa("Diga o destino em para.")
            para = posicao(para)
            q["i"] = [i for i in q["i"] if "destino" not in i] + [j.item({"id": item or 1949, "destino": para})]
            chega = p.quadrado(*para)
            if not j.anda(chega):
                avisos.append(f"não dá para pisar no destino {para}{_perto(p, para)}.")
            elif any("destino" in i for i in chega["i"]):
                avisos.append(f"o destino {para} tem outro teleporte, e quem chega é mandado de novo. Chegue ao lado.")
        else:
            if z == 15:
                raise ErroMapa("Não há andar abaixo do 15.")
            buraco = j.item(item or 385)
            t = j.graficos.tipo(buraco["id"])
            if t.andar != "down":
                raise ErroMapa(f"O item {buraco['id']} não desce de andar. Procure 'hole', 'trapdoor' ou 'stairs' com andar: down.")
            baixo = p.mexer(x, y, z + 1)
            q["i"] = [buraco] if t.camada == CHAO else so_chao(q) + [buraco]
            baixo["i"] = [{"id": 386}] if tipo == "corda" else so_chao(baixo) + [{"id": 1948}]
            q.pop("m", None)
            baixo.pop("m", None)
            if not j.anda(p.quadrado(x, y + 1, z)):
                avisos.append(f"quem sobe sai em {[x, y + 1, z]}, e lá não dá para pisar.")
            if not j.anda(baixo):
                avisos.append(f"falta chão em {[x, y, z + 1]}. Pinte o andar de baixo.")
            elif not any(j.anda(p.quadrado(x + dx, y + dy, z + 1)) for dx, dy in plantas.LADOS):
                avisos.append(f"quem desce fica preso em {[x, y, z + 1]}.")
    return "\n".join([f"Ligado: {tipo} em {[x, y, z]}.", *(f"Atenção: {a}" for a in avisos)])


@ferramenta("Monta a parte jogável de uma quest; o script sai pronto no exportar. "
            "bau: dá o prêmio uma vez por personagem. porta_missao: só abre para quem já pegou o baú da mesma missão. porta_nivel: só abre a partir do nível. "
            "alavanca: jogadores nas posições marcadas são levados à sala e o chefe nasce. remover: tira o script daquele lugar.", "mapa tipo em", mapa=MAPA,
            tipo={"enum": ["bau", "porta_missao", "porta_nivel", "alavanca", "remover"]}, em=com("[x, y, z] do baú, da porta (já deve haver parede ali) ou da alavanca.", POS),
            missao=com("bau e porta_missao: nome que liga os dois. Baús com a mesma missão são escolha: cada um pega só um.", TEXTO),
            premio={"type": "array", "description": "bau: [[id, quantidade], ...]", "items": {"type": "array", "items": INTEIRO, "minItems": 2, "maxItems": 2}},
            nivel=com("Nível mínimo (bau, porta_nivel, alavanca).", INTEIRO), item=com("Outro item para o baú (2472) ou a alavanca (8911).", INTEIRO),
            chefe=com("alavanca: nome do monstro.", TEXTO), chefe_em=com("alavanca: onde ele nasce.", POS),
            jogadores={"type": "array", "items": POS, "description": "alavanca: onde os jogadores ficam de pé. Quem puxa precisa estar numa delas."},
            chegada=com("alavanca: onde os jogadores aparecem.", POS), sala=com("alavanca: [x1, y1, x2, y2] da sala do chefe, no andar da chegada.", AREA),
            saida=com("alavanca: para onde vai quem sai ou quando acaba o tempo.", POS), horas=com("alavanca: espera para lutar de novo (padrão 20).", INTEIRO),
            minutos=com("alavanca: tempo de luta (padrão 15).", INTEIRO))
def missao(mapa, tipo, em, missao="", premio=None, nivel=0, item=None, chefe="", chefe_em=None, jogadores=None, chegada=None, sala=None, saida=None, horas=20, minutos=15):
    j, em = jogo(), posicao(em)
    with Aberto(mapa, f"missao: {tipo} em {em}") as p:
        todas = p.ficha.setdefault("missoes", [])
        todas[:] = [m for m in todas if m["em"] != em]
        if tipo == "remover":
            return "Removido o script daquele lugar. O item continua lá; use apagar se quiser tirar."
        if tipo in ("bau", "porta_missao") and not missao:
            raise ErroMapa("Diga o nome da missao.")
        q = p.mexer(*em)
        if tipo in ("porta_missao", "porta_nivel"):
            if tipo == "porta_nivel" and nivel < 1:
                raise ErroMapa("Diga o nivel.")
            parede = j.pinceis.parede(q)
            if not parede:
                raise ErroMapa(f"Não há parede de pincel em {em}. Pinte a parede e depois ponha a porta.")
            aid = 1000 + nivel if tipo == "porta_nivel" else _storage(p, missao)
            _porta(p, tuple(em), j.pinceis.paredes[parede["id"]][0], "magic" if tipo == "porta_nivel" else "quest", aid)
            return f"Porta em {em}."
        novo = {"tipo": tipo, "em": em, "nivel": nivel}
        if tipo == "bau":
            if not premio:
                raise ErroMapa("Diga o premio: [[id, quantidade], ...]")
            for i, n in premio:
                if not j.graficos.tipo(j.item(i)["id"]).pega or n < 1:
                    raise ErroMapa(f"O item {i} ({j.graficos.tipo(i).nome}) não serve de prêmio: não dá para carregar, ou a quantidade é zero.")
            novo.update(missao=missao, storage=_storage(p, missao), premio=premio)
        else:
            novo.update(_alavanca(p, chefe, chefe_em, jogadores, chegada, sala, saida), horas=horas, minutos=minutos)
        item = item or (2472 if tipo == "bau" else 8911)
        if not any(i["id"] == item for i in q["i"]):
            q["i"].append(j.item(item))
        todas.append(novo)
    return f"{tipo} em {em}. O script sai no exportar."


def _alavanca(p, chefe, chefe_em, jogadores, chegada, sala, saida):
    campos = {"chefe": chefe, "chefe_em": chefe_em, "jogadores": jogadores, "chegada": chegada, "sala": sala, "saida": saida}
    if falta := [n for n, v in campos.items() if not v]:
        raise ErroMapa(f"Faltam: {', '.join(falta)}.")
    chefe_em, chegada, saida, jogadores = posicao(chefe_em), posicao(chegada), posicao(saida), [posicao(x) for x in jogadores]
    x1, y1, x2, y2 = sala = _area(sala, chegada[2])

    def dentro(q):
        return x1 <= q[0] <= x2 and y1 <= q[1] <= y2 and q[2] == chegada[2]
    if not dentro(chefe_em) or not dentro(chegada):
        raise ErroMapa("chefe_em e chegada precisam ficar dentro da sala.")
    if dentro(saida) or any(map(dentro, jogadores)):
        raise ErroMapa("saida e jogadores precisam ficar fora da sala.")
    for x in (chefe_em, chegada, saida, *jogadores):
        if not jogo().anda(p.quadrado(*x)):
            raise ErroMapa(f"Não dá para pisar em {x}{_perto(p, x)}.")
    return {"chefe": jogo().monstro(chefe), "chefe_em": chefe_em, "jogadores": jogadores, "chegada": chegada, "sala": list(sala), "saida": saida}


def _storage(p, missao):
    """Numero que guarda, em cada personagem, se a missao foi feita."""
    meus = p.ficha.setdefault("storages", {})
    if missao not in meus:
        usados = set(jogo().numeros_usados) | set(meus.values())
        for nome in pj.listar():
            if nome != p.nome:
                usados.update(_leitor(nome).ficha.get("storages", {}).values())
        meus[missao] = next(n for n in range(60000, 65000) if n not in usados)
    return meus[missao]


# ---------------------------------------------------------------- conferir e entregar

@ferramenta("Confere o mapa antes de entregar: lugares sem acesso, monstro em cima de parede, chão faltando, teleporte para o nada, e o que não funciona por cima do mapa do jogo.",
            "mapa", le=True, mapa=MAPA, entrada=com("De onde o jogador começa. Sem ele, usa as chegadas de teleporte vindas do mapa do jogo.", POS))
def validar(mapa, entrada=None):
    erros, avisos = conferir(_leitor(mapa), entrada and posicao(entrada))
    return "\n".join([f"{len(erros)} erros, {len(avisos)} avisos.", *(f"ERRO: {e}" for e in erros), *(f"aviso: {a}" for a in avisos)])


def conferir(p, entrada=None):
    j, erros, avisos = jogo(), [], []
    meus = {k: q for k, q in p.quadrados.items() if q["i"]}
    vazios, _ = p.tirados()
    if not meus and not vazios:
        return ["o mapa está vazio"], []
    anda = {k for k, q in meus.items() if j.anda(q)}

    def diz(lista, texto, ps):
        if ps := sorted(ps):
            lista.append(f"{texto}: {len(ps)}, ex.: {_lista(map(list, ps[:5]))}")
    diz(avisos, "quadrados com itens e sem chão, onde não se pisa (o jogo tem alguns; numa cópia é normal)", (k for k, q in meus.items() if not any(j.graficos.tipo(i["id"]).camada == CHAO for i in q["i"])))
    diz(erros, "criaturas onde não se anda", (k for k, q in meus.items() if q.keys() & {"m", "n"} and not j.anda(q, porta=False)))
    diz(avisos, "monstros em zona de proteção", (k for k, q in meus.items() if q.get("m") and q.get("f", 0) & MARCAS["protecao"]))
    diz(avisos, "chão que encosta no vazio (falta parede ou borda)",
        (k for k in anda if not all((v := p.quadrado(k[0] + dx, k[1] + dy, k[2])) and v["i"] for dx, dy in plantas.LADOS)))
    saem = _saidas(p, meus, erros, avisos)
    for m in p.ficha.get("missoes", ()):
        if tuple(m["em"]) not in meus:
            erros.append(f"{m['tipo']} em {m['em']} ficou sem quadrado no mapa")
        for x in m.get("jogadores", ()):
            saem[tuple(x)] += [tuple(m["chegada"]), tuple(m["saida"])]
    _acesso(p, anda, saem, entrada, erros, avisos)
    diz(avisos, "quadrados de casa do jogo cobertos, que deixam de fazer parte da casa",
        (k for k, q in meus.items() if (b := j.quadrado(*k)) and "h" in b and any(q.get(c) != b.get(c) for c in ("i", "f"))))
    for nome, *templo in j.base.cidades.values():
        if tuple(templo) in set(vazios):
            erros.append(f"o templo de {nome}, em {templo}, foi removido: é para lá que os personagens voltam ao morrer")
    # Quem usa uma escada do jogo que dava na area removida cairia no vazio
    perto = {(x + dx, y + dy, z + dz) for x, y, z in vazios for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 1)}
    _saidas(p, {k: q for k in perto - meus.keys() if (q := p.quadrado(*k)) and q["i"]}, erros, avisos,
            "escadas, buracos ou rampas do jogo que davam na área removida (apague também, ou quem usar fica preso)")
    if rep := [u for u, n in Counter(i["uid"] for q in meus.values() for i in q["i"] if "uid" in i).items() if n > 1]:
        erros.append(f"uid repetido: {_lista(rep)}")
    return erros, avisos


def _saidas(p, meus, erros, avisos, aviso="escadas, buracos ou rampas que não chegam a lugar nenhum (falta copiar ou fazer o outro andar)"):
    """Para onde se vai de cada quadrado sem ser andando: teleporte, buraco, escada, corda."""
    j, saem, soltas = jogo(), defaultdict(list), []
    for k, q in meus.items():
        for i in q["i"]:
            t = j.graficos.tipo(i["id"])
            if d := i.get("destino"):
                saem[k].append(tuple(d))
                if not j.anda(p.quadrado(*d)):
                    erros.append(f"teleporte em {list(k)} leva a {d}, onde não se anda{_perto(p, d)}")
            dz = 1 if t.andar == "down" else -1 if t.andar or i["id"] in pj.CORDA else 0
            if dz:
                chega = [v for dy in (0, 1, -1, 2, -2) for dx in (0, 1, -1, 2, -2) if j.anda(p.quadrado(*(v := (k[0] + dx, k[1] + dy, k[2] + dz))))]
                saem[k] += chega[:6]
                if not chega:
                    soltas.append(f"{t.nome} {list(k)}")
    if soltas:
        avisos.append(f"{aviso}: {len(soltas)}, ex.: {_lista(soltas[:5])}")
    return saem


def _acesso(p, anda, saem, entrada, erros, avisos):
    """Avisa dos pedacos novos aonde o jogador nao chega. O que cobre o mapa do jogo se alcanca por la."""
    novos = {k for k in anda if not jogo().quadrado(*k)}
    if entrada and not jogo().anda(p.quadrado(*entrada)):
        erros.append(f"não dá para pisar na entrada {list(entrada)}{_perto(p, entrada)}")
    if not novos:
        return
    comeco = [tuple(entrada)] if entrada else [d for k, ds in saem.items() if k not in novos for d in ds if d in novos]
    if not comeco:
        avisos.append("nenhum teleporte do mapa do jogo traz para cá. Diga a entrada para conferir o acesso, e ligue o lugar ao mundo antes de instalar")
        comeco = [min(novos)]
    vistos, fila = set(comeco), deque(comeco)
    while fila:
        x, y, z = k = fila.popleft()
        for v in [(x + dx, y + dy, z) for dx, dy in plantas.VOLTA] + saem.get(k, []):
            if v in anda and v not in vistos:
                vistos.add(v)
                fila.append(v)
    for z in sorted({k[2] for k in novos - vistos}):
        for parte in plantas.partes({(x, y) for x, y, k in novos - vistos if k == z})[:6]:
            if len(parte) >= 4:
                avisos.append(f"{len(parte)} quadrados no andar {z} sem acesso a partir de {list(comeco[0])}, em volta de {[*min(parte), z]}")


@ferramenta("Grava o mapa no formato do servidor (.otbm, monstros, NPCs e script). Com instalar, também põe no Kaleria instalado: vale na próxima vez que um mundo abrir, em todos os mundos. "
            "Não mexe no otservbr.otbm. Só instale se a pessoa pediu.", "mapa", mapa=MAPA, instalar=com("Pôr no jogo (padrão não).", SIM),
            entrada=com("De onde o jogador começa, para conferir o acesso.", POS), forcar=com("Exportar mesmo com erros na conferência.", SIM))
def exportar(mapa, instalar=False, entrada=None, forcar=False):
    p = _leitor(mapa)
    erros, avisos = conferir(p, entrada and posicao(entrada))
    if erros and not forcar:
        raise ErroMapa("O mapa tem erros. Corrija ou use forcar:\n" + "\n".join(erros))
    arquivos = pasta_do_jogo.gravar(jogo(), p)
    r = ["Gravado:", *(f"  {a}" for a in arquivos)]
    if instalar:
        r += ["Instalado no jogo:", *(f"  {a}" for a in pasta_do_jogo.instalar(jogo(), p.nome, arquivos)), "Vale na próxima vez que um mundo for aberto."]
    return "\n".join(r + [f"aviso: {a}" for a in avisos])


@ferramenta("Tira um mapa do Kaleria instalado. O mapa em edição continua guardado.", "mapa", mapa=MAPA)
def desinstalar(mapa):
    tirados = pasta_do_jogo.desinstalar(jogo(), pj.nome_ok(mapa))
    return "\n".join(["Removidos:", *(f"  {a}" for a in tirados)]) if tirados else "Esse mapa não estava instalado."


TIPOS = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def chamar(nome, args):
    """Confere os argumentos pelo schema e chama. O erro volta como texto que o agente consegue usar."""
    f = FERRAMENTAS.get(nome)
    if not f:
        raise ErroMapa(f"Não existe a ferramenta '{nome}'. Existem: {', '.join(FERRAMENTAS)}.")
    args, campos = {k: v for k, v in args.items() if v is not None}, f["schema"]["properties"]
    if sobra := args.keys() - campos.keys():
        raise ErroMapa(f"{nome} não tem {', '.join(sorted(sobra))}. Campos: {', '.join(campos)}.")
    if falta := [c for c in f["schema"]["required"] if c not in args]:
        raise ErroMapa(f"Faltou: {', '.join(falta)}.")
    for k, v in args.items():
        _conferir(k, v, campos[k])
    return f["f"](**args)


def _conferir(nome, v, c):
    if "enum" in c:
        if v not in c["enum"]:
            raise ErroMapa(f"{nome} precisa ser um de: {', '.join(c['enum'])}.")
        return
    t = TIPOS.get(c.get("type"))
    if t and (not isinstance(v, t) or (isinstance(v, bool) and t is not bool)):
        raise ErroMapa(f"{nome} precisa ser do tipo {c['type']}.")
    if "minimum" in c and not c["minimum"] <= v <= c["maximum"]:
        raise ErroMapa(f"{nome} vai de {c['minimum']} a {c['maximum']}.")
    if isinstance(v, list):
        if not c.get("minItems", 0) <= len(v) <= c.get("maxItems", len(v)):
            raise ErroMapa(f"{nome} precisa ter {c['minItems']} valores.")
        for i in v:
            _conferir(nome, i, c.get("items", {}))
    if isinstance(v, dict) and isinstance(c.get("additionalProperties"), dict):
        for i in v.values():
            _conferir(nome, i, c["additionalProperties"])
