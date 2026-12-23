"""Plantas geradas: devolvem conjuntos de (x, y) a partir de zero, sem saber nada de itens."""
import math
from collections import deque

LADOS = ((0, -1), (-1, 0), (1, 0), (0, 1))
VOLTA = [(dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]


def partes(chao):
    """Pedacos do chao que nao se encostam, do maior para o menor."""
    falta, r = set(chao), []
    while falta:
        fila = deque([falta.pop()])
        parte = set(fila)
        while fila:
            x, y = fila.popleft()
            for dx, dy in LADOS:
                p = x + dx, y + dy
                if p in falta:
                    falta.remove(p)
                    parte.add(p)
                    fila.append(p)
        r.append(parte)
    return sorted(r, key=len, reverse=True)


def _mancha(rnd, cx, cy, rx, ry):
    """Elipse de beirada irregular."""
    ondas = [(k, rnd.uniform(0, 6.3), rnd.uniform(.05, .22) / k ** .5) for k in (2, 3, 5, 7)]
    r = set()
    for y in range(int(cy - ry * 1.6), int(cy + ry * 1.6) + 1):
        for x in range(int(cx - rx * 1.6), int(cx + rx * 1.6) + 1):
            dx, dy = (x - cx) / rx, (y - cy) / ry
            a = math.atan2(dy, dx)
            if math.hypot(dx, dy) <= 1 + sum(f * math.sin(k * a + o) for k, o, f in ondas):
                r.add((x, y))
    return r


def _espalhar(rnd, n, l, a, folga, margem):
    """Ate n pontos distantes entre si."""
    pontos = []
    for _ in range(n * 60):
        p = rnd.uniform(margem, l - margem), rnd.uniform(margem, a - margem)
        if all(math.dist(p, q) >= folga for q in pontos):
            pontos.append(p)
            if len(pontos) == n:
                break
    return pontos


def _ligar(rnd, pontos, voltas):
    """Ligacoes que alcancam todos (as mais curtas) e mais algumas, para a hunt ter volta e nao so beco."""
    todas = sorted((math.dist(p, q), i, j) for i, p in enumerate(pontos) for j, q in enumerate(pontos) if i < j)
    grupo, usadas, sobra = list(range(len(pontos))), [], []
    for d, i, j in todas:
        if grupo[i] != grupo[j]:
            g = grupo[j]
            grupo = [grupo[i] if k == g else k for k in grupo]
            usadas.append((i, j))
        else:
            sobra.append((i, j))
    perto = sobra[:len(pontos)]
    rnd.shuffle(perto)
    return usadas + perto[:round(len(pontos) * voltas)]


def caverna(rnd, l, a, salas=0, largura=3, voltas=.35):
    """Camaras irregulares ligadas por tuneis tortos. Devolve chao e centros das camaras."""
    n = salas or max(3, l * a // 260)
    folga = math.sqrt(l * a / n) * .72
    centros = _espalhar(rnd, n, l, a, folga, max(5, largura + 3))
    chao = set()
    for x, y in centros:
        chao |= _mancha(rnd, x, y, rnd.uniform(.26, .42) * folga + 1, rnd.uniform(.24, .38) * folga + 1)
    for i, j in _ligar(rnd, centros, voltas):
        (x, y), (fx, fy) = centros[i], centros[j]
        rumo, d = 0, math.dist((x, y), (fx, fy))
        while d > 1.5:
            rumo = max(-.9, min(.9, rumo + rnd.uniform(-.35, .35))) * (1 if d > 6 else .3)
            ang = math.atan2(fy - y, fx - x) + rumo
            x, y = x + math.cos(ang), y + math.sin(ang)
            r = largura / 2 + rnd.uniform(-.2, .4)
            chao |= {(round(x + dx), round(y + dy)) for dx in range(-3, 4) for dy in range(-3, 4) if math.hypot(dx, dy) <= r}
            d = math.dist((x, y), (fx, fy))
    chao = {(x, y) for x, y in chao if 3 <= x < l - 3 and 3 <= y < a - 3}
    for _ in range(2):  # alisa: tira ponta e enche buraco de 1 quadrado, que a borda nao sabe desenhar
        cheios = {(x, y): sum((x + dx, y + dy) in chao for dx, dy in VOLTA) for x in range(3, l - 3) for y in range(3, a - 3)}
        chao = {p for p, v in cheios.items() if v >= 5 or (v == 4 and p in chao)}
    chao = partes(sem_fiapo(chao))[0]
    return chao, [min(chao, key=lambda p: math.dist(p, c)) for c in centros]


def sem_fiapo(chao):
    """Fecha parede de 1 quadrado de espessura: as pecas de borda dos dois lados se atropelam."""
    chao = set(chao)
    while True:
        fino = set()
        for x, y in chao:
            for dx, dy in ((1, 0), (0, 1)):
                if (x + dx, y + dy) not in chao and (x + 2 * dx, y + 2 * dy) in chao:
                    fino.add((x + dx, y + dy))
        if not fino:
            return chao
        chao |= fino


def masmorra(rnd, l, a, salas=0, largura=3, voltas=.35):
    """Salas retas ligadas por corredores. As paredes ficam em volta do chao."""
    n, feitas = salas or max(3, l * a // 220), []
    for _ in range(n * 80):
        w, h = rnd.randint(6, 12), rnd.randint(5, 10)
        if w > l - 4 or h > a - 4:
            continue
        x, y = rnd.randint(2, l - w - 2), rnd.randint(2, a - h - 2)
        if all(x > s[0] + s[2] + 2 or s[0] > x + w + 2 or y > s[1] + s[3] + 2 or s[1] > y + h + 2 for s in feitas):
            feitas.append((x, y, w, h))
            if len(feitas) == n:
                break
    chao = {(i, j) for x, y, w, h in feitas for i in range(x, x + w) for j in range(y, y + h)}
    centros = [(x + w // 2, y + h // 2) for x, y, w, h in feitas]
    for i, j in _ligar(rnd, centros, voltas):
        (x1, y1), (x2, y2) = centros[i], centros[j]
        if rnd.random() < .5:
            x1, y1, x2, y2 = x2, y2, x1, y1
        m = largura // 2
        chao |= {(x, y1 + d) for x in range(min(x1, x2) - m, max(x1, x2) + largura - m) for d in range(-m, largura - m)}
        chao |= {(x2 + d, y) for y in range(min(y1, y2) - m, max(y1, y2) + largura - m) for d in range(-m, largura - m)}
    return sem_fiapo({(x, y) for x, y in chao if 1 <= x < l - 1 and 1 <= y < a - 1}), centros


def arena(rnd, l, a, **_):
    cx, cy = (l - 1) / 2, (a - 1) / 2
    return {(x, y) for x in range(l) for y in range(a)
            if math.hypot((x - cx) / (cx - 2.5), (y - cy) / (cy - 2.5)) <= 1}, [(round(cx), round(cy))]


def ilha(rnd, l, a, **_):
    terra = _mancha(rnd, (l - 1) / 2, (a - 1) / 2, l * .33, a * .33)
    terra = {(x, y) for x, y in terra if 3 <= x < l - 3 and 3 <= y < a - 3}
    return partes(sem_fiapo(terra))[0], [(l // 2, a // 2)]


def encolher(chao, n):
    for _ in range(n):
        chao = {(x, y) for x, y in chao if all((x + dx, y + dy) in chao for dx, dy in VOLTA)}
    return chao


def crescer(chao, n):
    for _ in range(n):
        chao = chao | {(x + dx, y + dy) for x, y in chao for dx, dy in VOLTA}
    return chao


def fecha_passagem(livre, x, y):
    """Se tapar (x, y) separa o chao em volta. livre(x, y) diz se da para andar."""
    volta = [(0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)]
    v = [livre(x + dx, y + dy) for dx, dy in volta]
    for i in (1, 3, 5, 7):  # diagonal so liga se um dos lados tambem esta livre
        v[i] = v[i] and (v[i - 1] or v[(i + 1) % 8])
    return sum(v[i] and not v[i - 1] for i in range(8)) > 1 or sum(v) < 3
