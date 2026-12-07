# Strata-Monitor

Dashboard Strata em tempo real para o minimonitor **ZeroMOD 1920×480**.
Mostra modelo, velocidade, GPU, memória, contexto e sistema em uma tela dedicada, com o Strata como **fonte única** de dados (`/metrics`), coletor a 1 Hz, temas escuro e claro e inicialização automática com o Windows.

> **Versão atual: 1.0.0** · Windows 11 x64 · feito para rodar **somente no monitor secundário ZeroMOD**

![Strata-Monitor - tema escuro](docs/screenshots/painel-escuro.png)

## Sumário
[Recursos](#recursos) · [Como funciona](#como-funciona) · [Requisitos](#requisitos) · [Compilar](#compilar) · [Executar e autostart](#executar-e-autostart) · [Temas](#temas) · [Estrutura](#estrutura-do-repositório) · [Versionamento](#versionamento) · [Créditos](#licença-e-créditos)

## Recursos
- **Topbar**: marca, bolinha de status do Strata (verde = coletor respondendo), data/relógio e botão de tema ao lado do relógio.
- **6 cards**:
  - **Modelo**: nome do modelo, estado (ociosa/lendo/gerando/descarregado/na fila), fila, KV/spec/MTP, total de requests, cache % e "desde";
  - **Velocidade**: decode (média da execução), prefill (agora) e janela de 60 s com máx/mín;
  - **GPU**: carga com sparkline de 60 amostras, temperatura e potência vs limite;
  - **Memória**: VRAM e RAM em GB com % e barras, experts em VRAM;
  - **Contexto**: donut cached/lendo/resposta/livre com o cache de conversa;
  - **Sistema**: CPU, NVMe leitura/escrita, PCIe geração×largura com RX/TX e nome da CPU.
- **Tabela de requests recentes** (hora, fim, prompt, reusado, saída, decode t/s, hit, duração).
- **Telemetria** com a curva de GPU no rodapé.
- Janela **sem borda**, encaixada sozinha no monitor 1920×480; se ele não estiver ligado, a janela **não aparece** no monitor principal.
- Ícone na **bandeja do sistema** com menu (clique direito): nome/versão, **Iniciar com Windows** (liga/desliga), **Temas**, Recarregar e Sair. Instância única e `error.log` para falhas.
- Um único `Strata-Monitor.exe` com os temas embutidos.

## Como funciona
```
 Strata /metrics ──►  Strata-Monitor.exe  ──►  http://127.0.0.1:5150  ──►  janela WebView2 no ZeroMOD
                     (coleta a 1 Hz)        /  e  /api/metrics         (HTML/CSS/JS embutido)
                                            /api/tema
```
O coletor (C#/.NET 8) lê o `/metrics` do Strata a cada 1 s — **fonte única dos dados** —, serve uma API JSON local e a interface consome `/api/metrics` a cada 500 ms. O servidor escuta **apenas em 127.0.0.1**. A URL do Strata pode ser trocada pela variável de ambiente `STRATA_MONITOR_STRATA_URL` (padrão `http://127.0.0.1:8080`).

## Requisitos
| Programa | Para quê | Onde obter |
|---|---|---|
| **.NET 8 Runtime** | Executar o `Strata-Monitor.exe`. | [dotnet.microsoft.com/download/dotnet/8.0](https://dotnet.microsoft.com/download/dotnet/8.0) |
| **WebView2 Runtime** | Desenha a janela. Já vem no Windows 11. | [developer.microsoft.com/microsoft-edge/webview2](https://developer.microsoft.com/microsoft-edge/webview2/) |
| **.NET 8 SDK** | Só para **compilar**. | mesmo link do .NET |
| **Strata rodando** | Fonte dos dados (`/metrics`). | sua instalação do Strata |

O Strata-Monitor roda **como administrador** (necessário para a tarefa de autostart sem UAC).

## Compilar
No PowerShell, na raiz do repositório:
```powershell
.\scripts\build.ps1
```
> **Erro de "política de execução" / "arquivo não assinado"?** Libere só a janela atual: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` e `Get-ChildItem -Recurse .\scripts | Unblock-File`. Ou rode: `powershell -ExecutionPolicy Bypass -File .\scripts\build.ps1`.

O resultado fica sempre em `dist\Strata-Monitor\` (`Strata-Monitor.exe`), uma **pasta fixa, sem a versão no nome**, para o caminho do "Iniciar com Windows" não quebrar a cada atualização. O repositório também tem um workflow do GitHub Actions (`.github/workflows/build.yml`) que compila a cada push e publica um `.zip` na release ao criar uma tag `v*`.

## Executar e autostart
1. Feche o app se já estiver aberto e rode `dist\Strata-Monitor\Strata-Monitor.exe` (confirma o UAC). A janela aparece no ZeroMOD e o ícone vai para a bandeja, perto do relógio.
2. **Clique direito no ícone da bandeja:**
   - **Strata-Monitor v1.0.0**: nome e versão (apenas informativo);
   - **Iniciar com Windows**: marcado = inicia sozinho 10 s após o logon, como administrador e sem UAC (cria/remove a tarefa agendada `Strata-Monitor`); desmarcado = não inicia;
   - **Temas**: Escuro (padrão) e Claro; troca na hora; ao reiniciar o app, volta para o Escuro;
   - **Recarregar**: recarrega a interface;
   - **Sair**: fecha o app.

   ![Menu da bandeja: nome/versão, Iniciar com Windows, Temas, Recarregar e Sair](docs/screenshots/bandeja-autostart.png)

3. Se mover a pasta do executável, desmarque e marque **Iniciar com Windows** de novo para apontar para o novo local.

## Temas
O layout é um só (o painel completo, em pt-BR). Os **temas** mudam apenas as cores. Troque pelo **botão ao lado do relógio** ou por **clique direito na bandeja → Temas**; a troca vale na hora e **ao reiniciar o app ele sempre abre no Escuro** (o padrão é Escuro).

| Escuro (padrão) | Claro |
|:---:|:---:|
| ![Tema escuro](docs/screenshots/painel-escuro.png) | ![Tema claro](docs/screenshots/painel-claro.png) |

- **Onde ficam:** um `.html` por tema em `src/StrataMonitor/temas/` (embutidos no exe). Têm o mesmo desenho, mudando só a paleta.
- **Adicionar sem recompilar:** crie a pasta `temas` ao lado do `Strata-Monitor.exe` e coloque ali um `.html`. Ele aparece no menu; se tiver o mesmo nome de um embutido, substitui o embutido. O nome exibido vem de `<meta name="tema-nome" content="Meu tema">`, e o arquivo deve usar só `a-z`, `0-9` e `-`.
- **Pré-visualizar no navegador:** `http://127.0.0.1:5150/?tema=claro` (com o app rodando).
- **Dados disponíveis** em `/api/metrics` → `{ online, stale, data }`, com `data` sendo o JSON cru do Strata: `engine` (modelo, KV, spec, MTP, contexto), `live` (estado, fila, tokens, tok/s), `totals`, `hardware`/`hardware_static` (GPU, RAM, discos, PCIe, CPU), `history` (10 séries × 60 amostras), `conversation_cache` e `requests[]`.

## Estrutura do repositório
```
Strata-Monitor/
├─ src/StrataMonitor/          código-fonte (Program.cs, StrataMonitor.csproj, app.manifest, stratamonitor.ico)
│  └─ temas/              temas de cor embutidos (.html)
├─ assets/icons/          ícone original (PNG 256x256)
├─ scripts/               build.ps1, gerar-icone.ps1
├─ docs/screenshots/      prints para o README
├─ docs/superpowers/      design e plano da reforma 1.0.0
├─ .github/workflows/     build automático (GitHub Actions)
├─ README.md · CHANGELOG.md · LICENSE · .gitignore · .gitattributes
└─ dist/                  saída da compilação (ignorada pelo git)
```
O `stratamonitor.ico` é **gerado automaticamente** de `assets/icons/stratamonitor.png` a cada compilação (`scripts/gerar-icone.ps1`, tamanhos de 16 a 256 px, conforme o tamanho do PNG). Para trocar o ícone do app, da bandeja e do executável, basta substituir esse PNG.

## Versionamento
[SemVer](https://semver.org/lang/pt-BR/). A versão fica em `<Version>` no `StrataMonitor.csproj` e aparece no tooltip da bandeja. Para lançar: atualize o `.csproj` e o `CHANGELOG.md`, faça o commit e crie a tag:
```powershell
git tag v1.0.0; git push origin v1.0.0
```

## Licença e créditos
[MIT](LICENSE). Usa [Microsoft WebView2](https://developer.microsoft.com/microsoft-edge/webview2/) e o Strata como fonte dos dados. Marcas citadas pertencem aos seus respectivos donos. Developed by **m3pixel.com.br**.
