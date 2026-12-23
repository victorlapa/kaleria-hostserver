"""Le e grava mapas OTBM, o formato do Remere's e do Canary.

Um quadrado e um dicionario pequeno, que tambem serve de JSON:
  i  itens, de baixo para cima (o chao e o primeiro). Cada um e {"id": n} mais o que tiver:
     aid, uid, texto, descricao, destino [x, y, z], qtd, cargas, deposito, porta, dentro [itens]
  f  marcas do quadrado (soma de MARCAS)     h  numero da casa     zonas  lista de zonas
"""
import mmap
import re
import struct

MARCAS = {"protecao": 1, "sem_pvp": 4, "sem_sair": 8, "pvp": 16}
MAPA, AREA, QUADRADO, ITEM, CIDADES, CIDADE, CASA, PONTOS, PONTO, ZONA = 2, 4, 5, 6, 12, 13, 14, 15, 16, 19

_NO = re.compile(rb"\xfe(.)((?:[^\xfd\xfe\xff]|\xfd.)*)|\xff", re.S)
_ESCAPE = re.compile(rb"\xfd(.)", re.S)
_ESPECIAL = re.compile(rb"([\xfd\xfe\xff])")
# atributo -> (nome, formato)
_ATRIBUTOS = {4: ("aid", "<H"), 5: ("uid", "<H"), 6: ("texto", "s"), 7: ("descricao", "s"), 8: ("destino", "<HHB"),
              10: ("deposito", "<H"), 14: ("porta", "<B"), 15: ("qtd", "<B"), 22: ("cargas", "<H")}
_POR_NOME = {nome: (n, fmt) for n, (nome, fmt) in _ATRIBUTOS.items()}


class ErroMapa(Exception):
    """Algo que quem pediu consegue corrigir: a mensagem vai inteira para o agente."""


def _item(b):
    it, i = {"id": b[0] | b[1] << 8}, 2
    while i < len(b):
        a = _ATRIBUTOS.get(b[i])
        if not a:
            it["resto"] = b[i:].hex()  # atributo desconhecido: guarda como veio
            break
        nome, fmt = a
        if fmt == "s":
            n = b[i + 1] | b[i + 2] << 8
            it[nome] = b[i + 3:i + 3 + n].decode("latin-1")
            i += 3 + n
        else:
            v = struct.unpack_from(fmt, b, i + 1)
            it[nome] = list(v) if len(v) > 1 else v[0]
            i += 1 + struct.calcsize(fmt)
    return it


def _quadrado(tipo, b):
    q, i = {"i": []}, 2
    if tipo == CASA:
        q["h"] = struct.unpack_from("<I", b, 2)[0]
        i = 6
    while i < len(b):
        if b[i] == 3:
            f = struct.unpack_from("<I", b, i + 1)[0]
            if f:
                q["f"] = f
            i += 5
        elif b[i] == 9:
            q["i"].append({"id": b[i + 1] | b[i + 2] << 8})
            i += 3
        else:
            raise ErroMapa(f"Atributo de quadrado desconhecido no OTBM: {b[i]}")
    return q


def _nos(dados, inicio):
    """(profundidade, tipo, conteudo) de cada no; profundidade None quando um no fecha."""
    for m in _NO.finditer(dados, inicio):
        if m[1] is None:
            yield None, None, None
        else:
            b = m[2]
            yield 1, m[1][0], _ESCAPE.sub(rb"\1", b) if b"\xfd" in b else b


def _ler_area(dados, inicio, destino):
    """Le um no de area a partir do byte inicio e poe os quadrados em destino[(x, y, z)]."""
    pilha, bx, by, bz = [], 0, 0, 0
    for abre, tipo, b in _nos(dados, inicio):
        if not abre:
            pilha.pop()
            if not pilha:
                return
        elif tipo == AREA:
            bx, by, bz = struct.unpack("<HHB", b)
            pilha.append(None)
        elif tipo in (QUADRADO, CASA):
            q = _quadrado(tipo, b)
            destino[bx + b[0], by + b[1], bz] = q
            pilha.append(q["i"])
        elif tipo == ITEM:
            it = _item(b)
            dono = pilha[-1]
            if isinstance(dono, dict):
                dono = dono.setdefault("dentro", [])
            dono.append(it)
            pilha.append(it)
        elif tipo == ZONA:
            q["zonas"] = list(struct.unpack_from(f"<{b[0] | b[1] << 8}H", b, 2))
            pilha.append(None)
        else:
            raise ErroMapa(f"No desconhecido no OTBM: {tipo}")


def _fim_do_mapa(dados, inicio):
    """Cidades e pontos ficam depois das areas: {numero: (nome, x, y, z)}, {nome: (x, y, z)}."""
    cidades, pontos = {}, {}
    for abre, tipo, b in _nos(dados, inicio):
        if not abre or tipo not in (CIDADE, PONTO):
            continue
        i = 4 if tipo == CIDADE else 0
        n = b[i] | b[i + 1] << 8
        nome, lugar = b[i + 2:i + 2 + n].decode("latin-1"), struct.unpack_from("<HHB", b, i + 2 + n)
        if tipo == CIDADE:
            cidades[struct.unpack_from("<I", b)[0]] = (nome, *lugar)
        else:
            pontos[nome] = lugar
    return cidades, pontos


class Base:
    """O mapa do jogo, so para leitura. Sao 180 MB: so vira quadrado o pedaco que alguem pede."""

    GUARDAR = 48  # pedacos de 256 x 256 mantidos na memoria

    def __init__(self, caminho):
        with open(caminho, "rb") as f:
            self.dados = d = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        self.areas, self._prontos, i, ultima = {}, {}, 0, 0
        while (i := d.find(b"\xfe\x04", i)) >= 0:
            k = i - 1
            while d[k] == 0xFD:
                k -= 1
            if (i - k) % 2:  # numero par de escapes antes: e mesmo o comeco de um no
                b, j = d[i + 2:i + 12], 0
                b = _ESCAPE.sub(rb"\1", b)
                self.areas.setdefault(struct.unpack_from("<HHB", b), []).append(i)
                ultima = i
            i += 2
        if any(x & 255 or y & 255 for x, y, _ in self.areas):
            raise ErroMapa("O mapa do jogo tem áreas fora da grade de 256; abra e salve no Remere's.")
        self.cidades, self.pontos = _fim_do_mapa(d, ultima)

    def _pedaco(self, chave):
        p = self._prontos.pop(chave, None)
        if p is None:
            p = {}
            for i in self.areas.get(chave, ()):
                _ler_area(self.dados, i, p)
            while len(self._prontos) >= self.GUARDAR:
                self._prontos.pop(next(iter(self._prontos)))
        self._prontos[chave] = p
        return p

    def quadrado(self, x, y, z):
        return self._pedaco((x & ~255, y & ~255, z)).get((x, y, z))


def ler(caminho):
    """Le um OTBM inteiro: {(x, y, z): quadrado}, cidades, pontos. Para mapas pequenos."""
    with open(caminho, "rb") as f:
        dados = f.read()
    quadrados, pilha, cidades, pontos, i = {}, 0, {}, {}, 4
    while m := _NO.search(dados, i):
        if m[1] and m[1][0] == AREA:
            fim = {}
            _ler_area(dados, m.start(), fim)
            quadrados.update(fim)
            i = _depois(dados, m.start())
        elif m[1] and m[1][0] in (CIDADES, PONTOS):
            cidades, pontos = _fim_do_mapa(dados, m.start())
            break
        else:
            i = m.end()
    return quadrados, cidades, pontos


def _depois(dados, inicio):
    fundo = 0
    for m in _NO.finditer(dados, inicio):
        fundo += 1 if m[1] is not None else -1
        if not fundo:
            return m.end()
    raise ErroMapa("OTBM cortado no meio.")


def _no(tipo, dados, filhos=b""):
    return b"\xfe" + bytes([tipo]) + _ESPECIAL.sub(b"\xfd\\1", dados) + filhos + b"\xff"


def _texto(s):
    b = s.encode("latin-1", "replace")
    return struct.pack("<H", len(b)) + b


def _gravar_item(it):
    b = struct.pack("<H", it["id"])
    for nome, (n, fmt) in _POR_NOME.items():
        v = it.get(nome)
        if v is not None:
            b += bytes([n]) + (_texto(v) if fmt == "s" else struct.pack(fmt, *(v if isinstance(v, list) else [v])))
    b += bytes.fromhex(it.get("resto", ""))
    return _no(ITEM, b, b"".join(map(_gravar_item, it.get("dentro", ()))))


def _gravar_quadrado(x, y, q):
    b, itens = bytes([x & 255, y & 255]), q["i"]
    if q.get("h"):
        b += struct.pack("<I", q["h"])
    if q.get("f"):
        b += b"\x03" + struct.pack("<I", q["f"])
    if itens and len(itens[0]) == 1:  # item sem nada a mais cabe no proprio quadrado
        b += b"\x09" + struct.pack("<H", itens[0]["id"])
        itens = itens[1:]
    filhos = b"".join(map(_gravar_item, itens))
    if z := q.get("zonas"):
        filhos += _no(ZONA, struct.pack(f"<{len(z) + 1}H", len(z), *z))
    return _no(CASA if q.get("h") else QUADRADO, b, filhos)


def gravar(caminho, quadrados, nome, pontos=None):
    """Grava {(x, y, z): quadrado}. nome e o comeco dos arquivos de criaturas, casas e zonas."""
    areas = {}
    for (x, y, z), q in sorted(quadrados.items(), key=lambda p: (p[0][2], p[0][1], p[0][0])):
        areas.setdefault((x & ~255, y & ~255, z), []).append(_gravar_quadrado(x, y, q))
    dados = b"\x01" + _texto("Kaleria HostServer") + b"".join(
        bytes([n]) + _texto(f"{nome}-{fim}.xml") for n, fim in ((11, "monster"), (23, "npc"), (13, "house"), (24, "zones")))
    filhos = b"".join(_no(AREA, struct.pack("<HHB", *a), b"".join(qs)) for a, qs in areas.items())
    filhos += _no(CIDADES, b"") + _no(PONTOS, b"", b"".join(
        _no(PONTO, _texto(n) + struct.pack("<HHB", *p)) for n, p in (pontos or {}).items()))
    with open(caminho, "wb") as f:
        f.write(b"\0\0\0\0" + _no(0, struct.pack("<IHHII", 2, 65000, 65000, 3, 62), _no(MAPA, dados, filhos)))
