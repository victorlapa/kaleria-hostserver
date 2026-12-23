# Editor de mapas para agentes de IA

Deixa um agente (Claude Code ou outro que fale MCP) editar o mapa do Tibia do Kaleria: copiar hunts e quests, desenhar lugares a partir de uma imagem e gerar mapas novos.

Precisa de Python 3.10 ou mais novo, `pip install pillow numpy` e o Kaleria HostServer aberto ao menos uma vez, para já ter o mapa. A pasta do jogo é achada sozinha; se não for, diga em `KALERIA_PASTA`. Na primeira vez são baixados os pincéis do Remere's.

- **MCP:** o `.mcp.json` da raiz já registra o servidor `kaleria-mapas`.
- **Terminal:** `python mapas/servidor.py ajuda` lista tudo. Exemplo: `python mapas/servidor.py ver '{"area": [32340, 32200, 32380, 32240], "z": 7}'`. Com `-` no lugar do JSON, ele vem pela entrada padrão.

## Guia do agente

### O que saber antes

- Posição é `[x, y, z]`. x cresce para a direita, y para baixo. z 7 é a superfície, 8 a 15 é subsolo, 6 a 0 é acima.
- O mapa que você edita é uma **camada por cima do mapa do jogo**. O original nunca muda, e cada operação pode ser desfeita com `desfazer`.
- Construa em lugar novo, a partir da origem que `criar_mapa` devolve (x acima de 50000), e ligue ao mundo com um teleporte. Dê uns 20 quadrados de folga entre uma construção e outra do mesmo andar.
- O que você cobre, muda ou apaga no mapa do jogo vale quando o mapa é instalado, e volta ao normal com `desinstalar`.
- Nomes de monstros, itens e pincéis são em inglês, como no jogo. Não chute números de item: use `procurar`.
- Bordas entre chãos e encaixes de parede são automáticos. Não coloque borda à mão.
- Olhe o resultado com `ver` depois de cada etapa. `validar` acha lugar sem acesso, mas não acha lugar feio.

### Reproduzir uma hunt que existe no jogo

1. `procurar` com tipo `lugar` e o nome do monstro: devolve as áreas com mais dele.
2. `ver` a área, com folga, e os andares vizinhos. Aumente até pegar a caverna toda.
3. `copiar`, com `z_ate` se tiver mais de um andar.
4. `ligar` um teleporte do mundo até a cópia e outro de volta. `validar` com a `entrada`.

### Reproduzir uma hunt ou quest que não está no mapa, por imagem ou de memória

1. Descubra o tamanho em quadrados e onde ficam salas, corredores e portas.
2. `procurar` pincéis de chão e parede parecidos. `analisar` um lugar do jogo com o mesmo estilo mostra quais ele usa.
3. `desenhar` por partes de até uns 60 x 60. Exemplo de sala com porta e um dragão:

```json
{"mapa": "teste", "origem": [50000, 50000, 8],
 "linhas": ["#########",
            "#.......#",
            "#...D...#",
            "#.......#",
            "####+####"],
 "legenda": {"#": ["white marble floor", "stone wall"],
             ".": "white marble floor",
             "D": ["white marble floor", {"monstro": "Dragon", "tempo": 90}],
             "+": ["white marble floor", {"pincel": "stone wall", "porta": "normal"}]}}
```

4. `ver` e compare com a referência. Corrija com `desenhar` só nas linhas erradas: espaço não mexe no quadrado.

Paredes têm um quadrado de espessura e levam chão embaixo. Porta precisa de parede dos dois lados, em linha reta.

### Reproduzir uma quest

1. `procurar` com tipo `lugar` e o nome da quest acha os scripts e as posições. `copiar` traz mapa e monstros, **mas não os scripts**: baú, porta e alavanca do original só funcionam no lugar original.
2. Leia os arquivos que `copiar` citar para saber prêmio, nível e chefe.
3. Refaça com `missao`:
   - `bau`: prêmio uma vez por personagem. Dois ou mais baús com a mesma `missao` são escolha de um só.
   - `porta_missao`: abre para quem pegou o baú da mesma `missao`. `porta_nivel`: abre a partir do nível.
   - `alavanca`: leva quem está nas posições marcadas para a sala e faz o chefe nascer. Todos saem 60 segundos depois da morte dele, ou quando acaba o tempo.
4. Mecânica diferente dessas (enigma, chefe em fases) pede um script Lua escrito à parte.

### Criar um mapa novo

1. `analisar` uma ou duas hunts do jogo com o clima e o nível desejados. Anote chão, parede, enfeites com a cobertura e quantos quadrados por monstro.
2. `gerar` a planta: `caverna`, `masmorra`, `arena` ou `ilha`. Não gostou? `desfazer` e outra `semente`. Para juntar duas plantas, passe `pintar` com forma `linha` e largura 3 ou mais entre elas.
3. `decorar` com os enfeites anotados, em duas ou três passadas: pouco do que bloqueia (3 a 5%), mais do que não bloqueia.
4. `povoar` com `evitar` na entrada. Monstros fortes no fundo: chame de novo só naquela área.
5. `ligar` andares e entrada, `missao` para o prêmio no fim, `validar`, `ver` tudo.

Terra vermelha em volta de caverna é o pincel `red earth`. Muitas hunts do jogo usam `cave` ou `sand` cercados por ele.

### Remover uma área

1. `ver` a área e os andares de cima e de baixo. Confirme com a pessoa os limites, se ela não deu as coordenadas.
2. `apagar` com `o_que` `tudo` e, se for o caso, `z_ate`. O lugar vira vazio, sem chão, e os monstros e NPCs de lá não nascem mais. Para tirar só parte, use `criaturas`, `enfeites`, `paredes` ou `item`.
3. `validar` acusa templo removido e escadas do jogo que davam ali. Teleportes e scripts do jogo que levem para dentro não são achados todos: leia os que `apagar` citar.
4. Quer outra coisa no lugar? `desenhar`, `gerar` ou `copiar` por cima, sem precisar apagar antes.

Casas do jogo ficam, porque podem ter itens de jogadores.

### Entregar

`exportar` grava `.otbm`, monstros, NPCs e script em `mapas/projetos/<mapa>/`. Os arquivos também abrem no Remere's.
Com `instalar`, eles vão para o jogo e valem na próxima vez que um mundo abrir, em todos os mundos. **Só instale se a pessoa pediu**, e diga a ela onde fica a entrada. `desinstalar` tira.

## Como é feito

| Arquivo | O que faz |
|---|---|
| `servidor.py` | MCP pela entrada e saída padrão, e o comando do terminal |
| `ferramentas.py` | As ferramentas que o agente chama, com a descrição de cada uma |
| `projeto.py` | Lê o jogo instalado e guarda os mapas em edição, com histórico |
| `otbm.py` | Lê e grava o formato do mapa |
| `pinceis.py` | Bordas, paredes, tapetes e enfeites, com as regras do Remere's |
| `gerar.py` | Plantas de caverna, masmorra, arena e ilha |
| `graficos.py` | Desenha o mapa em PNG com os gráficos do cliente |
| `instalar.py` | Arquivos do Canary e o script das missões |
| `testes.py` | `python mapas/testes.py`; o que depende do jogo instalado é pulado sem ele |

`mapas/dados/` (pincéis do [Remere's Map Editor](https://github.com/opentibiabr/remeres-map-editor), GPL-3.0) e `mapas/projetos/` ficam fora do repositório.
