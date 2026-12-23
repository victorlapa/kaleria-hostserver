"""Leva um mapa pronto para o servidor: arquivos do Canary e o script das missoes."""
import json
import os
import shutil

import otbm
import projeto as pj

SCRIPT = """-- Gerado pelo editor de mapas do Kaleria (mapas/instalar.py). Mudancas aqui se perdem.
"""

BAU = """
local BAUS = %s

for _, bau in ipairs(BAUS) do
	local acao = Action()
	function acao.onUse(player, item)
		if player:getStorageValue(bau.storage) > 0 then
			player:sendTextMessage(MESSAGE_EVENT_ADVANCE, "The " .. ItemType(item.itemid):getName() .. " is empty.")
			return true
		end
		if player:getLevel() < bau.nivel then
			player:sendTextMessage(MESSAGE_EVENT_ADVANCE, "You need level " .. bau.nivel .. " to open it.")
			return true
		end
		local peso, vagas, nomes = 0, 0, {}
		for _, premio in ipairs(bau.premio) do
			local tipo = ItemType(premio[1])
			peso = peso + tipo:getWeight(premio[2])
			vagas = vagas + (tipo:isStackable() and math.ceil(premio[2] / 100) or premio[2])
			table.insert(nomes, (premio[2] > 1 and premio[2] .. "x " or "") .. tipo:getName())
		end
		local mochila = player:getSlotItem(CONST_SLOT_BACKPACK)
		if not mochila or mochila:getEmptySlots(true) < vagas or player:getFreeCapacity() < peso then
			player:sendTextMessage(MESSAGE_EVENT_ADVANCE, "You have found " .. table.concat(nomes, ", ") .. ", but you have no room or capacity to take it.")
			return true
		end
		for _, premio in ipairs(bau.premio) do
			player:addItem(premio[1], premio[2])
		end
		player:setStorageValue(bau.storage, 1)
		player:sendTextMessage(MESSAGE_EVENT_ADVANCE, "You have found " .. table.concat(nomes, ", ") .. ".")
		return true
	end
	acao:position(bau.em)
	acao:register()
end
"""

# O BossLever do jogo guarda sala e chefe pelo nome do monstro. Aqui cada alavanca tem a propria sala, para poder
# repetir um chefe que ja tem alavanca no mapa original sem misturar as duas.
ALAVANCA = """
do
	local chave, chefe, onde = %s, %s, %s
	local config = %s
	config.boss = {
		name = chefe,
		position = onde,
		createFunction = function()
			local monstro = Game.createMonster(chefe, onde, true, true)
			if monstro then
				monstro:registerEvent(chave)
			end
			return monstro
		end,
	}
	local alavanca = BossLever(config)
	local sala = Zone(chave)
	function alavanca.getZone()
		return sala
	end
	local original = BossLever[chefe:lower()]
	alavanca:position(%s)
	alavanca:register()
	BossLever[chefe:lower()] = original

	local morte = CreatureEvent(chave)
	function morte.onDeath()
		if alavanca.timeoutEvent then
			stopEvent(alavanca.timeoutEvent)
		end
		sala:sendTextMessage(MESSAGE_EVENT_ADVANCE, "The " .. chefe .. " has been defeated. You have 60 seconds to leave the room.")
		alavanca.timeoutEvent = addEvent(function()
			sala:refresh()
			sala:removePlayers()
		end, 60 * 1000)
		return true
	end
	morte:register()
end
"""


# A camada nao apaga: ela troca o quadrado por um chao simples, e aqui esse chao sai. Criatura original nao pode ser
# removida, porque o servidor faria nascer outra; viva num quadrado fechado fora do mapa, ela nao volta.
TIRAR = """
do
	local vazios = "%s" -- x1 x2 y z
	local criaturas = "%s" -- x y z, quantos monstros e NPCs deste mapa ficam ali, NPCs originais
	local evento = GlobalEvent("%s")
	function evento.onStartup()
		local longe = Position(65200, 65200, 15)
		if criaturas ~= "" and not Tile(longe) then
			Game.createTile(longe, true)
			Game.createItem(%d, 1, longe)
		end
		for x, y, z, monstros, npcs, nomes in criaturas:gmatch("(%%d+) (%%d+) (%%d+) (%%d+) (%%d+) ([^;]*)") do
			local lugar = Position(tonumber(x), tonumber(y), tonumber(z))
			local grupos = { { fica = tonumber(monstros) }, { fica = tonumber(npcs) } }
			-- Com o lugar ocupado, o servidor poe a criatura ate 2 quadrados ao lado
			for dx = -2, 2 do
				for dy = -2, 2 do
					local tile = Tile(Position(lugar.x + dx, lugar.y + dy, lugar.z))
					for _, criatura in ipairs(tile and tile:getCreatures() or {}) do
						if criatura:isMonster() and criatura:getSpawnPosition() == lugar then
							table.insert(grupos[1], criatura)
						elseif criatura:isNpc() and ("," .. nomes .. ","):find("," .. criatura:getName() .. ",", 1, true) then
							table.insert(grupos[2], criatura)
						end
					end
				end
			end
			for _, grupo in ipairs(grupos) do
				-- As do mapa do jogo nascem primeiro, com numero menor
				table.sort(grupo, function(a, b)
					return a:getId() < b:getId()
				end)
				for n = 1, #grupo - grupo.fica do
					local criatura = grupo[n]
					if criatura:isNpc() then
						criatura:setMasterPos(longe)
					end
					criatura:teleportTo(longe)
					if criatura:isMonster() then
						criatura:setSpawnPosition(80000)
					end
				end
			end
		end
		for x1, x2, y, z in vazios:gmatch("(%%d+) (%%d+) (%%d+) (%%d+)") do
			for x = tonumber(x1), tonumber(x2) do
				local tile = Tile(Position(x, tonumber(y), tonumber(z)))
				local chao = tile and tile:getGround()
				if chao then
					chao:remove()
				end
			end
		end
		return true
	end
	evento:register()
end
"""
CHAO_TIRADO = 409


def _tirar(nome, vazios, criaturas):
    faixas = []
    for x, y, z in sorted(vazios, key=lambda p: (p[2], p[1], p[0])):
        if faixas and faixas[-1][1:] == [x - 1, y, z]:
            faixas[-1][1] = x
        else:
            faixas.append([x, x, y, z])

    def texto(linhas):
        return ";".join(" ".join(map(str, linha)) for linha in linhas)
    return TIRAR % (texto(faixas), texto(criaturas), f"kaleria.{nome}.abrir", CHAO_TIRADO)


def _pos(p):
    return f"Position({p[0]}, {p[1]}, {p[2]})"


def _lua(v):
    """Tabela Lua. Texto que comeca com Position( vai como codigo."""
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {_lua(x)}" for k, x in v.items()) + " }"
    if isinstance(v, (list, tuple)):
        return "{ " + ", ".join(map(_lua, v)) + " }"
    return v if isinstance(v, str) and v.startswith("Position(") else json.dumps(v, ensure_ascii=False)


def script(missoes, nome, vazios=(), criaturas=()):
    baus = [{"em": _pos(m["em"]), "storage": m["storage"], "nivel": m["nivel"], "premio": m["premio"]} for m in missoes if m["tipo"] == "bau"]
    r = SCRIPT + (BAU % _lua(baus).replace("}, { em", "},\n\t{ em") if baus else "")
    for m in missoes:
        if m["tipo"] == "alavanca":
            x1, y1, x2, y2 = m["sala"]
            z = m["chegada"][2]
            config = {"requiredLevel": m["nivel"], "timeToFightAgain": m["horas"] * 3600, "timeToDefeat": m["minutos"] * 60,
                      "playerPositions": [{"pos": _pos(j), "teleport": _pos(m["chegada"])} for j in m["jogadores"]],
                      "specPos": {"from": _pos([x1, y1, z]), "to": _pos([x2, y2, z])}, "exit": _pos(m["saida"])}
            chave = f"kaleria.{nome}.{'-'.join(map(str, m['em']))}"
            r += ALAVANCA % (_lua(chave), _lua(m["chefe"]), _pos(m["chefe_em"]), _lua(config), _pos(m["em"]))
    if vazios or criaturas:
        r += _tirar(nome, vazios, criaturas)
    return r if len(r) > len(SCRIPT) else ""


def gravar(jogo, p):
    """Grava na pasta do mapa so o que difere do jogo. Devolve os arquivos."""
    nome = f"kaleria-{p.nome}"
    pasta = os.path.join(pj.PROJETOS, p.nome)
    shutil.rmtree(pasta, ignore_errors=True)
    os.makedirs(pasta)
    quadrados, bichos = {}, {"m": {}, "n": {}}
    vazios, saem = p.tirados()
    saem = {t: set(v) for t, v in saem.items()}
    for pos, q in p.quadrados.items():
        original = jogo.quadrado(*pos) or {}
        if not q["i"]:
            continue
        if any(q.get(k) != original.get(k) for k in ("i", "f", "zonas")):  # so criatura mudou: o quadrado do jogo serve
            quadrados[pos] = {k: v for k, v in q.items() if k in ("i", "f", "zonas")}
        for t in "mn":  # as do jogo ja nascem pelo arquivo dele, menos onde alguma saiu: ali saem todas e as que ficam vao no nosso
            if novas := [c for c in q.get(t, ()) if pos in saem[t] or c not in original.get(t, ())]:
                bichos[t][pos] = novas
    quadrados.update({pos: {"i": [{"id": CHAO_TIRADO}]} for pos in vazios})
    # Monstros do mesmo lugar se revezam, entao so um esta vivo por vez
    criaturas = []
    for pos in sorted(saem["m"] | saem["n"]):
        nomes = [c["nome"] for c in jogo.quadrado(*pos).get("n", ())] if pos in saem["n"] else []
        ficam = sum(c["nome"] in nomes for c in bichos["n"].get(pos, ()))
        criaturas.append((*pos, min(1, len(bichos["m"].get(pos, ()))), ficam, ",".join(nomes)))
    arq = {f: os.path.join(pasta, nome + f) for f in (".otbm", "-monster.xml", "-npc.xml", "-house.xml", "-zones.xml", ".lua")}
    otbm.gravar(arq[".otbm"], quadrados, nome)
    pj.gravar_criaturas(arq["-monster.xml"], "monster", bichos["m"])
    pj.gravar_criaturas(arq["-npc.xml"], "npc", bichos["n"])
    for fim, no in (("-house.xml", "houses"), ("-zones.xml", "zones")):
        with open(arq[fim], "w", encoding="utf-8", newline="\n") as f:
            f.write(f'<?xml version="1.0"?>\n<{no} />\n')
    if lua := script(p.ficha.get("missoes", ()), p.nome, vazios, criaturas):
        with open(arq[".lua"], "w", encoding="utf-8", newline="\n") as f:
            f.write(lua)
    else:
        del arq[".lua"]
    return list(arq.values())


def _destinos(jogo, nome):
    """Onde cada arquivo deste mapa fica no servidor."""
    mundo, scripts = os.path.join(jogo.dados, "world", "custom"), os.path.join(jogo.servidor, "data", "scripts", "kaleria_mapas")
    return {f"kaleria-{nome}{f}": scripts if f == ".lua" else mundo for f in (".otbm", "-monster.xml", "-npc.xml", "-house.xml", "-zones.xml", ".lua")}


def instalado(jogo, nome):
    return os.path.exists(os.path.join(jogo.dados, "world", "custom", f"kaleria-{nome}.otbm"))


def instalar(jogo, nome, arquivos):
    desinstalar(jogo, nome)
    destinos, r = _destinos(jogo, nome), []
    for a in arquivos:
        pasta = destinos[os.path.basename(a)]
        os.makedirs(pasta, exist_ok=True)
        r.append(shutil.copy(a, pasta))
    return r


def desinstalar(jogo, nome):
    r = []
    for arquivo, pasta in _destinos(jogo, nome).items():
        a = os.path.join(pasta, arquivo)
        if os.path.exists(a):
            os.remove(a)
            r.append(a)
    return r
