"""python mapas/testes.py. O que depende do jogo instalado e pulado sem ele. Nada e gravado fora de uma pasta temporaria."""
import json
import os
import random
import subprocess
import sys
import tempfile
import types
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
TEMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["KALERIA_MAPAS"] = os.path.join(TEMP.name, "projetos")
sys.path.insert(0, AQUI)
import ferramentas as f  # noqa: E402
import gerar  # noqa: E402
import instalar  # noqa: E402
import otbm  # noqa: E402
import projeto  # noqa: E402

try:
    projeto.achar_jogo()
    TEM_JOGO = True
except otbm.ErroMapa:
    TEM_JOGO = False


class SemJogo(unittest.TestCase):
    def test_otbm_ida_e_volta(self):
        # 253 a 255 sao os bytes de controle do formato e precisam de escape
        quadrados = {(50000 + x, 50253 + y, 7): {"i": [{"id": 253 + x}, {"id": 2472, "aid": 65533, "texto": "Olá, herói", "dentro": [{"id": 3043, "qtd": 100}]}], "f": 1}
                     for x in range(3) for y in range(3)}
        quadrados[1, 2, 15] = {"i": [{"id": 1949, "destino": [50000, 50253, 7]}]}
        arq = os.path.join(TEMP.name, "a.otbm")
        otbm.gravar(arq, quadrados, "a")
        self.assertEqual(otbm.ler(arq)[0], quadrados)

    def test_plantas_ligadas(self):
        for tipo in ("caverna", "masmorra", "arena", "ilha"):
            for semente in range(12):
                for l, a in ((30, 25), (70, 50)):
                    chao, centros = getattr(gerar, tipo)(random.Random(semente), l, a)
                    with self.subTest(tipo=tipo, semente=semente, l=l):
                        self.assertEqual(len(gerar.partes(chao)), 1)
                        self.assertTrue(centros and chao)
                        self.assertTrue(all(1 <= x < l - 1 and 1 <= y < a - 1 for x, y in chao))

    def test_fecha_passagem(self):
        corredor = {(x, y) for x in range(9) for y in range(1, 2)}
        sala = {(x, y) for x in range(9) for y in range(9)}
        self.assertTrue(gerar.fecha_passagem(lambda x, y: (x, y) in corredor, 4, 1))
        self.assertFalse(gerar.fecha_passagem(lambda x, y: (x, y) in sala, 0, 4))

    def test_instalar_e_desinstalar(self):
        jogo = types.SimpleNamespace(dados=os.path.join(TEMP.name, "d"), servidor=os.path.join(TEMP.name, "s"))
        arqs = []
        for fim in (".otbm", "-monster.xml", "-npc.xml", "-house.xml", "-zones.xml", ".lua"):
            arqs.append(os.path.join(TEMP.name, "kaleria-m" + fim))
            open(arqs[-1], "w").close()
        self.assertEqual(len(instalar.instalar(jogo, "m", arqs)), 6)
        self.assertTrue(instalar.instalado(jogo, "m"))
        self.assertEqual(len(instalar.desinstalar(jogo, "m")), 6)
        self.assertFalse(instalar.instalado(jogo, "m"))

    def test_mcp(self):
        pedidos = [{"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}, {"method": "notifications/initialized"},
                   {"id": 2, "method": "tools/list"}, {"id": 3, "method": "tools/call", "params": {"name": "guia"}},
                   {"id": 4, "method": "tools/call", "params": {"name": "ver", "arguments": {"z": 7}}}, {"id": 5, "method": "nada"}]
        r = subprocess.run([sys.executable, os.path.join(AQUI, "servidor.py")], capture_output=True, timeout=60,
                           input="".join(json.dumps({"jsonrpc": "2.0", **p}) + "\n" for p in pedidos).encode())
        r = {m["id"]: m for m in map(json.loads, r.stdout.decode("utf-8").splitlines())}
        self.assertEqual(sorted(r), [1, 2, 3, 4, 5])
        self.assertEqual(r[1]["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual({t["name"] for t in r[2]["result"]["tools"]}, set(f.FERRAMENTAS))
        self.assertIn("Guia do agente", r[3]["result"]["content"][0]["text"])
        self.assertTrue(r[4]["result"]["isError"])
        self.assertEqual(r[5]["error"]["code"], -32601)


@unittest.skipUnless(TEM_JOGO, "precisa do Kaleria HostServer instalado")
class ComJogo(unittest.TestCase):
    def setUp(self):
        self.mapa = self._testMethodName.replace("_", "-").lower()
        f.chamar("criar_mapa", {"mapa": self.mapa})

    def usar(self, nome, **args):
        return f.chamar(nome, {"mapa": self.mapa, **args})

    def ler(self, *pos):
        return f._leitor(self.mapa).quadrado(*pos)

    def test_guia_funciona(self):
        with open(os.path.join(AQUI, "README.md"), encoding="utf-8") as arq:
            exemplo = json.loads(arq.read().split("```json")[1].split("```")[0])
        f.chamar("desenhar", {**exemplo, "mapa": self.mapa})
        self.assertIn("door", f.jogo().graficos.tipo(self.ler(50004, 50004, 8)["i"][-1]["id"]).nome)
        self.assertEqual(self.ler(50004, 50002, 8)["m"][0]["nome"], "Dragon")

    def test_caverna_inteira_depois_de_decorar(self):
        for semente in range(4):
            y = 50000 + semente * 60
            self.usar("gerar", tipo="caverna", origem=[50000, y, 9], largura=60, altura=45, semente=semente)
            area = [50000, y, 50059, y + 44]
            self.usar("decorar", area=area, z=9, enfeites=["stones (dark jagged)"], cobertura=15, semente=semente)
            self.usar("povoar", area=area, z=9, monstros={"Rat": 1}, semente=semente)
            le = f._leitor(self.mapa).quadrado
            anda = {(a, b) for a in range(50000, 50060) for b in range(y, y + 45) if f.jogo().anda(le(a, b, 9))}
            self.assertLess(sum(map(len, gerar.partes(anda)[1:])), len(anda) * .01)
        self.assertTrue(self.usar("validar").startswith("0 erros"))

    def test_borda_que_tambem_e_tapete(self):
        # A borda da areia aparece no Remere's como o tapete "sand gravel" e ja foi refeita como se fosse um
        self.usar("pintar", pincel="grass", forma="retangulo", area=[50000, 50000, 50009, 50009], z=7)
        self.usar("pintar", pincel="sand", forma="retangulo", area=[50005, 50000, 50009, 50009], z=7)
        lados = {f.jogo().pinceis.eh_borda.get(i["id"]) for y in range(50002, 50008) for i in self.ler(50004, y, 7)["i"][1:]}
        self.assertEqual(lados, {"e"})

    def test_copiar_exportar_e_ler_de_volta(self):
        self.usar("copiar", area=[33200, 32240, 33230, 32270], z=11, para=[50000, 50000, 11])
        self.usar("exportar")
        arq = os.path.join(projeto.PROJETOS, self.mapa, f"kaleria-{self.mapa}.otbm")
        lidos = f._otbm_com_criaturas(arq)
        for (x, y, z), q in lidos.items():
            o = f.jogo().quadrado(x - 50000 + 33200, y - 50000 + 32240, z)
            self.assertEqual((q["i"], q.get("m")), (o["i"], o.get("m")))

    def test_desfazer_e_erro_nao_gravam(self):
        self.usar("pintar", pincel="grass", forma="retangulo", area=[50000, 50000, 50003, 50003], z=7)
        with self.assertRaises(otbm.ErroMapa):
            self.usar("colocar", quadrados=[{"em": [50000, 50000, 7], "pecas": [2472, {"monstro": "Nao Existe"}]}])
        self.assertEqual(len(self.ler(50001, 50001, 7)["i"]), 1)
        self.usar("desfazer")
        self.assertIsNone(self.ler(50001, 50001, 7))

    def test_remover_area_do_jogo(self):
        area = [33200, 32240, 33230, 32270]
        r = self.usar("apagar", area=area, z=10, z_ate=11, o_que="tudo")
        self.assertIn("do mapa original", r)
        self.assertEqual(self.ler(33215, 32255, 11)["i"], [])
        self.assertTrue(self.usar("validar").startswith("0 erros"))
        self.usar("exportar")
        pasta = os.path.join(projeto.PROJETOS, self.mapa, f"kaleria-{self.mapa}")
        base, lidos = f.jogo().quadrado, otbm.ler(pasta + ".otbm")[0]
        for k in (10, 11):
            for x in range(area[0], area[2] + 1):
                self.assertTrue(all(((x, y, k) in lidos) == bool((q := base(x, y, k)) and q["i"]) for y in range(area[1], area[3] + 1)))
        with open(pasta + ".lua", encoding="utf-8") as arq:
            self.assertIn("evento.onStartup", arq.read())
        self.usar("desfazer")
        self.assertTrue(self.ler(33215, 32255, 11)["i"])

    def test_casa_e_templo_nao_somem(self):
        nome, x, y, z = next(c for c in f.jogo().base.cidades.values() if c[0] == "Thais")
        self.assertIn("de casas", self.usar("apagar", area=[x - 60, y - 60, x + 60, y + 60], z=z, o_que="tudo"))
        self.assertIn("templo de Thais", self.usar("validar"))

    def test_missao_gera_script(self):
        self.usar("pintar", pincel="grass", forma="retangulo", area=[50000, 50000, 50030, 50010], z=7)
        self.usar("missao", tipo="bau", em=[50001, 50001, 7], missao="x", premio=[[3043, 1]])
        self.usar("missao", tipo="alavanca", em=[50002, 50003, 7], chefe="Demon", chefe_em=[50022, 50005, 7], jogadores=[[50001, 50003, 7]],
                  chegada=[50025, 50005, 7], sala=[50020, 50000, 50030, 50010], saida=[50005, 50005, 7])
        with self.assertRaises(otbm.ErroMapa):
            self.usar("missao", tipo="bau", em=[50003, 50001, 7], missao="y", premio=[[1949, 1]])  # portal nao e premio
        self.usar("exportar")
        with open(os.path.join(projeto.PROJETOS, self.mapa, f"kaleria-{self.mapa}.lua"), encoding="utf-8") as arq:
            lua = arq.read()
        self.assertIn("Position(50001, 50001, 7)", lua)
        self.assertIn('"Demon"', lua)


if __name__ == "__main__":
    unittest.main()
