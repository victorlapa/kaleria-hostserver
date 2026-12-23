# Kaleria HostServer

**Seu próprio Tibia, no seu PC.** Jogue sozinho, sem internet, ou em coop local com quem está na mesma rede, no PC ou no celular.

Funciona como um mundo do Minecraft: você instala, abre o jogo, cria um mundo e joga. Não precisa compilar servidor, configurar banco nem mexer no roteador. Cada um pode levar uma cópia do próprio personagem para o mundo do outro.

**Só na mesma rede.** O mundo não fica na internet, e não dá para jogar com alguém de outra casa. É de propósito: não tem mensalidade, conta para criar nem porta aberta para fora.

## Como funciona

| Parte | O que faz |
|---|---|
| `Kaleria HostServer.exe` | Abre o jogo e cria a permissão no firewall (`instalador/Kaleria.cs`) |
| `kaleria.py` | Roda escondido e atende a tela inicial do cliente |
| `controle.py` | Lê controles de Xbox e PlayStation e aperta as teclas do jogo |
| `nucleo.py` | Liga banco e servidor, anuncia o mundo na rede, controla senha e limite, copia personagens |
| `cliente/modules/client_hostserver` | Tela inicial, lista de mundos e janela Chamar amigos |
| `navegador/` | Versão para o celular: página, HUD de toque, ponte HTTPS e QR code |
| `ferramentas/` | Desenha logo, botões e o tema da HUD (precisa de Pillow e numpy) |
| `mapas/` | Editor de mapas para agentes de IA: copia hunts e quests e gera mapas novos ([guia](mapas/README.md)) |

Portas, só na rede local: TCP 7171, 7172, 8088 e 8450 (celular); UDP 8089.

## Montar o projeto

O repositório tem só o código deste projeto. O resto vem dos projetos originais:

1. `servidor/`: [Canary](https://github.com/opentibiabr/canary) 3.2.0 para Windows, com o mapa, e `instalador/config.lua` no lugar do `config.lua`
2. `cliente/`: [OTClient](https://github.com/opentibiabr/otclient) 4.2 e os assets 13.40; os arquivos de `cliente/` daqui vão por cima
3. `runtime/mysql/`: MySQL 8.0. `runtime/python/`: Python 3.12 embutível
4. `downloads/otclient-src.zip`: código do OTClient 4.2, usado pelo tema
5. `python ferramentas/tema.py` e `python ferramentas/gerar_arte.py`
6. `instalador/montar.ps1` gera o instalador em `saida/` (precisa do Inno Setup 6)

## Celular

`navegador/motor/` tem o OTClient 4.2 compilado para o navegador (`otclient.js` e `otclient.wasm`), sem mudanças; os ajustes são feitos por `montar_web.py`. Os gráficos não vêm junto: na primeira vez, cada PC monta o próprio pacote em `celular/`, com os arquivos do cliente instalado nele. Não publique essa pasta: ela tem os gráficos e a chave do certificado.

## Lançar uma versão

1. Mude `VERSAO` em `nucleo.py` e rode `instalador/montar.ps1`. Saem em `saida/`:
   - `Kaleria-HostServer-Atualizacao-X.Y.Z.exe`: só os arquivos deste projeto.
   - `Kaleria-HostServer-Setup.exe`: para quem ainda não tem o jogo. Baixa o mapa e os gráficos na primeira vez, dos projetos que os publicam.
   - `Kaleria HostServer Setup X.Y.Z.exe`: só com `-Completo`. Leva tudo dentro; não publique.
2. Crie a Release com a tag `vX.Y.Z` e anexe os dois primeiros.

Ao abrir, o jogo consulta a última Release. Se a versão for maior, mostra o botão de atualizar e, com um clique, baixa o pacote, confere o SHA-256 informado pelo GitHub e instala. Se a versão mexer no Canary, no OTClient ou no mapa, o pacote não basta: cada pessoa precisa do instalador completo.

## Site

A página fica em `docs/`. O link do botão de baixar, a versão e o tamanho ficam em `docs/config.js`; sem link, o botão mostra "Em breve". O fundo e as texturas saem de `ferramentas/arte_site.py`.

## Textos e idiomas

O código fica em português. A tradução para o inglês fica em `ferramentas/textos.py`, que gera `hostserver_en.otui` e `textos.lua`. Depois de mudar um texto ou um botão, rode `python ferramentas/gerar_arte.py`. Os outros idiomas do cliente usam o inglês nas nossas telas.

## Licenças

Canary e MySQL são GPL-2.0 e o OTClient é MIT. Gráficos, sons e a marca Tibia pertencem à CipSoft e não estão neste repositório. O instalador não leva as músicas e os sons originais. Projeto de fã, sem ligação com a CipSoft.
