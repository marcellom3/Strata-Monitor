# Strata-Monitor 1.0.0 — Design da reforma (2026-12-06)

## Intent e porquê

O Strata-Monitor atual (Flask + HTML estático + .bat) vira um app único com a lógica
do ZeroDash: um `Strata-Monitor.exe` na bandeja do sistema, janela WebView2 encaixada
no minimonitor ZeroMOD 1920×480, servidor local a 1 Hz e **Strata como fonte
única** de dados. O painel vive ao lado da estação de inferência e mostra as
principais estatísticas da página `#monitor` do Strata em fontes legíveis.

## Goals

- Dashboard só Strata: sem nvidia-smi, sem llama.cpp, sem .bat.
- Layout escolhido (mockup validado no navegador com dados ao vivo): **Opção A** —
  topbar (marca, bolinha verde do Strata, data/relógio, botão tema) + faixa de
  6 cards (Modelo, Velocidade, GPU, Memória, Contexto, Sistema) + tabela de
  requests recentes + telemetria de GPU no rodapé.
- Mecânica ZeroDash: janela sem borda no monitor de exatamente 1920×480; bandeja
  com versão, "Iniciar com Windows" (tarefa agendada), Temas, Recarregar, Sair;
  instância única; `error.log`; temas embutidos + pasta de override;
  `build.ps1` → `dist\Strata-Monitor\`; versão no csproj; CHANGELOG; GitHub Actions.
- Claro/escuro: botão sol/lua ao lado do relógio (como hoje) **e** submenu Temas
  na bandeja, compartilhando a mesma persistência.

## Non-goals / anti-goals

- Sem instalador MSI/Inno — a "instalação" é a pasta fixa `dist\Strata-Monitor\` +
  tarefa de autostart criada pela bandeja.
- Sem nvidia-smi e sem llama.cpp (Strata é a fonte única).
- Sem FPS/RTSS (não existe no Strata).
- Sem framework de frontend novo — HTML/CSS/JS vanilla como hoje.
- Não mexer no Strata do usuário (porta 8080): apenas leitura de `/metrics`.

## Constraints

- Windows 11 x64; .NET 8 SDK já usado pelo ZeroDash nesta máquina; runtime .NET 8
  e WebView2 Runtime já instalados.
- Monitor secundário ZeroMOD 1920×480 (o encaixe é por resolução, não por posição).
- Contrato do `/metrics` do Strata 0.2.28 / engine 0.1.75.1 (mapeado abaixo).
- Legibilidade em 1920×480: KPIs ≥ 21 px, rótulos ≥ 11.5 px (mockup validado).
- Na troca, o painel velho (Flask na 5150 + janela Chrome do perfil
  `perfil_painel_f11`) é encerrado e o exe assume a 5150.

## Approaches (escolhidos na conversa)

- **A — espelho ZeroDash (escolhido):** C#/.NET 8 (`Microsoft.NET.Sdk.Web`,
  WinExe, win-x64, publish single-file), WinForms + WebView2, API mínima, temas
  HTML embutidos. Trade-off aceito: precisa do SDK para compilar e do runtime
  para rodar (ambos presentes).
- **B — Python + PyInstaller + pystray:** descartado — se afasta da lógica do
  ZeroDash pedida e o empacotamento é mais frágil no Windows.
- **C — Tauri/Electron:** descartado — toolchain nova sem ganho.

Layout: Opção A (faixa de 6 KPIs + tabela + telemetria), validada com mockup no
companion usando dados ao vivo; Opção B (rail + grade 3×2) ficou de fora.

## As partes

### Fonte de dados — `/metrics` do Strata (única)

Coletor C# a 1 Hz (`PeriodicTimer` + `HttpClient`), timeout 1.5 s, porta
sobrescrevível por `STRATA_MONITOR_STRATA_URL` (default `http://127.0.0.1:8080`).
Em falha: mantém o último snapshot e marca `stale`.

| Bloco | Chaves usadas |
|---|---|
| `engine` | model, kv, spec, mtp_max, context, max_context, gen, expert_slots, expert_cache_mib |
| `live` | state, queued, prompt_tokens, prompt_read, generated, tok_s, prefill_tok_s_mean, reused |
| `totals` | requests, prompt_tokens, reused, output_tokens, prompt_ms, decode_ms, drafts_offered, drafts_accepted, since |
| `hardware` | gpu_util, gpu_mem_used, gpu_mem_total, gpu_temp, gpu_power, gpu_power_limit, gpu_pcie_gen, gpu_pcie_gen_max, gpu_pcie_width, gpu_pcie_width_max, gpu_pcie_rx_mb, gpu_pcie_tx_mb, cpu, ram_used, ram_total, disk_read_mb, disk_write_mb |
| `hardware_static` | gpu_name, cpu_name, cores, threads |
| `history` | gpu_util, tok_s (60 amostras) — sparklines |
| `conversation_cache` | bytes, slots, parked |
| `requests[]` | últimas 6: time, finish, prompt_tokens, reused, output_tokens, decode_tok_s, hit_rate, duration_s |

### Formatos verificados (Strata 0.2.28 ao vivo, 2026-12-06)

O coletor repassa o snapshot cru; o JS faz toda a formatação. Tipos confirmados
contra `http://127.0.0.1:8080/metrics`:

- `totals.since`: **epoch float** (segundos) → cliente formata `desde HH:MM`.
- `requests[]`: **mais novo primeiro** (`time` decrescente). Strata devolve as
  recentes que mantém em memória (hoje 12; chega a 255) — a UI corta nas 6.
- `requests[].time`: epoch float; `finish`: string (`stop`, …); `hit_rate`:
  **fração 0–1** (0.945 → 94.5%); `decode_tok_s`, `duration_s`, `prompt_ms`,
  `decode_ms`: float; `reused`, `prompt_tokens`, `output_tokens`: int.
- `history`: **dict** com 10 séries nomeadas, cada uma uma lista de 60 valores:
  `gpu_util`, `gpu_mem_used` (bytes), `gpu_temp`, `gpu_power`,
  `gpu_pcie_rx_mb`, `cpu`, `ram_used` (bytes), `disk_read_mb`, `tok_s`,
  `prefill_tok_s_mean`.
- `conversation_cache.bytes`: **bytes** (284172564 = 271 MiB) → cliente divide
  por 1048576.
- `hardware.gpu_mem_used/total`, `ram_used/total`: **bytes** → GiB = /2³⁰.
- `engine.max_context` (== `context`): janela em tokens (262144). `engine.gen`:
  geração do processo do engine (guard do donut no estado ocioso).
- `live`: `state` (`idle`/`reading`/`generating`/`queued`/`unloaded`), `queued`
  int; ocioso, os campos por-request (`prompt_tokens`, `prompt_read`,
  `generated`, `tok_s`, `prefill_tok_s_mean`, `reused`) vêm **null**.
- `hardware_static.gpu_vram_total_mib` vem **null** — usar `hardware.gpu_mem_total`.

### Cards do Layout A

- **Topbar:** marca "Strata-Monitor" + subtítulo "RTX 5070 Ti - developed by
  m3pixel.com.br" (acento verde); bolinha verde quando `/metrics` responde;
  data e relógio no cliente; botão tema (sol/lua) ao lado do relógio.
- **Modelo:** `engine.model` (mono, ellipsis); chip de estado com `live.state`
  (ociosa/lendo/gerando/descarregado) + `live.queued`; linha "KV {kv} · spec
  {spec} · MTP máx {mtp_max}"; rodapé "{totals.requests} requests · cache
  {reused/prompt_tokens}% · desde {since}".
- **Velocidade:** decode grande — `live.tok_s` gerando, senão média da execução
  `totals.output_tokens / (totals.decode_ms/1000)`, senão `last.decode_tok_s`;
  prefill — `live.prefill_tok_s_mean` lendo, senão
  `(totals.prompt_tokens - totals.reused) / (totals.prompt_ms/1000)`, senão o
  último request; linha "janela 60 s · máx/mín" de `history.tok_s`.
- **GPU:** `hardware.gpu_util` grande + sparkline `history.gpu_util`;
  `hardware.gpu_temp`; `hardware.gpu_power / gpu_power_limit`.
- **Memória:** VRAM `gpu_mem_used/total` e RAM `ram_used/total` em GiB com
  barras e %; experts = `engine.expert_slots` + `engine.expert_cache_mib`.
- **Contexto:** donut com a mesma matemática da página do Strata (`contextParts`,
  app.js:553), onde `last` = `requests[0]` (mais novo) e `ctx = engine.max_context`:
  - **lendo/gerando** (`live.state`): `p = live.prompt_tokens`;
    `cached = min(live.reused, p)`; `read = generating ? p - cached :
    min(max(0, live.prompt_read - cached), p - cached)`;
    `answer = generating ? max(0, live.generated) : 0`.
  - **ocioso** (`live.state === 'idle'` e o engine não reiniciou desde o último
    request, `last.gen === engine.gen`): `cached = last.prompt_tokens +
    last.output_tokens`; `read = answer = 0`.
  - `used = cached + read + answer`; `free = max(0, ctx - used)`;
    `pct = round(min(1, used/ctx) * 100)`; tone: **danger** se `used > ctx`,
    **warn** (amber) se `pct ≥ 85`.
  - Legenda Cached/Lendo/Resposta/Livre; centro mostra `pct` e `used / ctx`;
    linha "conv cache: {bytes/2²⁰} MiB · {slots} slots · {parked} parked".
- **Sistema:** `hardware.cpu`; NVMe `disk_read_mb/disk_write_mb`; PCIe
  `{gen} ×{width}` + RX/TX; `hardware_static.cpu_name` + cores/threads.
- **Tabela:** últimas 6 de `requests[]` — Hora, Fim, Prompt, Reusado, Saída,
  Decode t/s, Hit, Duração.
- **Rodapé:** sparkline `history.gpu_util` (60 amostras), estilo da telemetria
  atual.

### API local (127.0.0.1:5150)

- `GET /` → HTML do tema (`?tema=` ou o persistido); `Cache-Control: no-store`.
- `GET /api/metrics` → `{ online, stale, data: {…snapshot…} }`; a UI consome a
  cada 500 ms.
- `POST /api/tema` com `{id}` → persiste a escolha e devolve ok.

### Sticky e estados (máquina de `online`/`stale`)

O coletor guarda o último snapshot bem-sucedido. `GET /api/metrics` devolve
`{ online, stale, data }`:

- `online` = a última poll (1 Hz) ao `/metrics` respondeu.
- `stale` = a última poll falhou mas **existe** snapshot (Strata caiu depois de
  subir). `data` = último snapshot bom (ou `null` antes da primeira poll OK).
- **Bolinha** segue `online`: verde só com poll recente OK; vermelha se `!online`.
- **Cards/tabela/telemetria** renderizam de `data` sempre que ela existe —
  inclusive quando `stale` (o painel continua mostrando a última foto). `--`,
  tabela vazia e telemetria plana só quando `data` é `null` (Strata nunca
  respondeu desde o boot do app).
- `prefill_tok_s_mean` nulo (ocioso) mantém o último valor não-nulo (sticky,
  como no contrato atual).

### Temas

- `temas/escuro.html` (default) e `temas/claro.html`, embutidos como
  `tema.<id>` (mesmo mecanismo do ZeroDash); pasta `temas` ao lado do exe
  sobrescreve; nome no menu via `<meta name="tema-nome">`.
- Persistência em `LocalAppData\Strata-Monitor\tema.txt`.
- Botão da página → `POST /api/tema` + reload; menu Temas da bandeja → `Temas.Set`
  + reload do WebView2. Paletas: escura = tokens atuais do painel; clara =
  override `[data-theme=light]` atual.

### Bandeja e autostart

- `NotifyIcon` com `stratamonitor.ico`; menu: rótulo em negrito "Strata-Monitor
  v1.0.0"; **Iniciar com Windows** (liga/desliga tarefa agendada `Strata-Monitor`:
  LogonTrigger com delay PT10S, RunLevel HighestAvailable, InteractiveToken;
  estado conferido via `schtasks /Query`); **Temas**; **Recarregar**; **Sair**.
- Mutex `StrataMonitor.single`; `UnhandledException` → `error.log` em
  `AppContext.BaseDirectory`.

### Janela

- `DashForm` sem borda, `ShowInTaskbar=false`, fundo preto; WebView2 `Dock.Fill`;
  user data folder `LocalAppData\Strata-Monitor\wv2`; settings: sem menu de contexto
  padrão, sem zoom, sem status bar, sem teclas de acelerador.
- `Place()` a cada 5 s: primeiro screen com `Bounds` 1920×480; se não existir,
  `Hide()` (nunca invade o monitor principal).

### Build, CI e versão

- `scripts/build.ps1`: avisa se o processo estiver aberto, roda
  `gerar-icone.ps1`, limpa `dist\Strata-Monitor`, `dotnet publish -c Release -o
  dist\Strata-Monitor`.
- `scripts/gerar-icone.ps1`: `assets/icons/stratamonitor.png` → ico 16–256 px.
- `.github/workflows/build.yml`: compila a cada push; tag `v*` publica release
  com zip (espelho do ZeroDash).
- `<Version>1.0.0</Version>` no csproj + entrada 1.0.0 no `CHANGELOG.md`.

### Estrutura do repositório

```
Strata-Monitor/
├─ src/StrataMonitor/          Program.cs, StrataMonitor.csproj, app.manifest, stratamonitor.ico
│  └─ temas/               escuro.html, claro.html
├─ assets/icons/           stratamonitor.png
├─ scripts/                build.ps1, gerar-icone.ps1
├─ docs/screenshots/       prints para o README
├─ .github/workflows/      build.yml
├─ CHANGELOG.md · LICENSE · .gitignore · .gitattributes
├─ docs/superpowers/specs/ este design
└─ dist/                   saída da compilação (ignorada pelo git)
```

Removidos na reforma: `server.py`, `static/`, `tests/`, `Iniciar-Strata-Monitor.bat`.
`.gitignore` ganha `dist/` (já tem `.superpowers/`).

### Ícone

`stratamonitor.png` (256×256): fundo escuro com a barra de marca em gradiente
cyan→purple e o monograma "IA" — gerado via canvas no navegador (chrome-devtools)
e salvo em `assets/icons/`; o `gerar-icone.ps1` deriva os tamanhos.

### Troca (cutover)

1. `scripts\build.ps1`.
2. Encerrar o Flask velho (processo na 5150) e as janelas Chrome do perfil
   `perfil_painel_f11`.
3. Rodar `dist\Strata-Monitor\Strata-Monitor.exe`.
4. Conferir: janela no ZeroMOD, bolinha verde, dados ao vivo, toggle claro/escuro
   persistindo, itens da bandeja funcionando.
5. "Iniciar com Windows" fica a critério do usuário no menu da bandeja.

## O que fica a cargo do builder

- Estrutura do `Program.cs` (top-level statements + `DashForm` + `Temas`, no
  formato do ZeroDash).
- Detalhe dos HTMLs de tema (reaproveitar tokens de design do painel atual).
- Numeração de linhas da tabela e microtipografia dentro de 480 px.

## Fora deste doc

- Rename do repo no GitHub (`marcellom3/gpu-monitor-llama`) — decisão separada do
  usuário.
