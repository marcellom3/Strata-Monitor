# Strata-Monitor 1.0.0 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Transformar o dashboard Strata-Monitor (Flask + HTML estático + .bat) num app único C#/.NET 8 (`Strata-Monitor.exe` v1.0.0) com bandeja, janela WebView2 encaixada no monitor ZeroMOD 1920×480, coletor a 1 Hz do `/metrics` do Strata como fonte única e temas escuro/claro.

**Architecture:** Top-level statements C# no formato do ZeroDash (`C:\IA-Local\Projetos\ZeroDash\src\ZeroDash\Program.cs`): mutex de instância única → coletor `PeriodicTimer`+`HttpClient` (1 Hz) → API mínima ASP.NET Core em `http://127.0.0.1:5150` (`GET /`, `GET /api/metrics`, `POST /api/tema`) → thread WinForms com `DashForm` (tray `NotifyIcon`, menu com autostart via `schtasks`, `Place()` a cada 5 s) → classe `Temas` (HTMLs embutidos `tema.<id>` + pasta `temas\` ao lado do exe sobrescrevendo; persistência em `%LocalAppData%\Strata-Monitor\tema.txt`). A UI consome `/api/metrics` a cada 500 ms.

**Tech Stack:** C# / .NET 8 (`Microsoft.NET.Sdk.Web`, WinExe, win-x64, publish single-file), WinForms, WebView2, ASP.NET Core minimal API, System.Text.Json (`JsonNode`), HTML/CSS/JS vanilla, PowerShell 5.1 (build/ícone), GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-06-strata-monitor-design.md`

## Global Constraints

- Windows 11 x64; .NET 8 SDK instalado (8.0.426); target `net8.0-windows`, `RuntimeIdentifier win-x64`, `SelfContained=false`, `PublishSingleFile=true`, `IncludeNativeLibrariesForSelfExtract=true`.
- API local em `http://127.0.0.1:5150`; coletor a **1 Hz** (`PeriodicTimer`), `HttpClient` timeout **1,5 s**; URL do Strata sobrescrita por `STRATA_MONITOR_STRATA_URL` (default `http://127.0.0.1:8080`).
- Monitor-alvo: tela de **exatamente 1920×480**; `Place()` a cada 5 s; se não existir, a janela fica oculta (nunca invade o monitor principal).
- Versão **1.0.0**: `<Version>1.0.0</Version>`, `AssemblyVersion`/`FileVersion` `1.0.0.0` no csproj.
- Legibilidade em 1920×480: KPIs ≥ 21 px, rótulos ≥ 11.5 px.
- UI: poll de `/api/metrics` a cada **500 ms**; relógio a cada **1 s**.
- Contratos: `GET /api/metrics` → `{ "online": bool, "stale": bool, "data": <snapshot|null> }`; `POST /api/tema` body `{ "id": "<tema>" }`; `GET /` serve o HTML do tema atual (`?tema=` sobrescreve, sem persistir).
- Snapshot = JSON cru do `/metrics` do Strata, com `live.prefill_tok_s_mean` sticky (último valor não-nulo) regravado pelo coletor.
- Temas: `escuro` (default) e `claro`, embutidos como `tema.<id>`; pasta `temas\` ao lado do exe sobrescreve; persistência `%LocalAppData%\Strata-Monitor\tema.txt`; WebView2 user data `%LocalAppData%\Strata-Monitor\wv2`.
- Bandeja: tarefa agendada `Strata-Monitor` (LogonTrigger delay `PT10S`, `InteractiveToken`, `RunLevel HighestAvailable`); mutex `StrataMonitor.single`; `error.log` em `AppContext.BaseDirectory`.
- Dist final: `dist\Strata-Monitor\` (pasta fixa, sem versão no nome) — shape igual ao `dist\ZeroDash` (exe + xmls do WebView2).
- Commits em **pt-BR conventional** (`feat:`, `fix:`, `docs:`, `chore:`), direto no `main` (sem worktree — ruling do usuário).
- Nunca parar/reiniciar o servidor Strata do usuário (porta 8080) — apenas leitura de `/metrics`.
- Arquivos: salvar em UTF-8; `.ps1` com CRLF (o `.gitattributes` da Task 5 garante); PowerShell 5.1 não usa `Get-Content`/`Set-Content` para escrever UTF-8 (corrompe) — usar o write tool ou `[IO.File]::WriteAllText`.
- Bash dos scripts SDD: `C:\Program Files\Git\bin\bash.exe` (não está no PATH), paths no formato `/c/...`, workdir = raiz do repo.

## Review Focus

Cinco modos de falha que o spec implica e nenhum teste cobre por padrão — cada um ganha teste na task dona do código:

1. **Strata offline no boot** (`data = null`): bolinha vermelha, cards `--`, tabela com row "—", telemetria plana, **sem exceção no JS** (chaves de `data` lidas com guarda). → Task 2: exe com `STRATA_MONITOR_STRATA_URL` em porta morta.
2. **Strata cai depois de ligado** (`stale = true`, `data != null`): cards continuam renderizando a última foto; bolinha vermelha. → Task 2: verificação da máquina de estados nos dois cenarios (boot morto → vivo).
3. **`requests[]` vazio** (Strata reiniciado agora): tabela renderiza a row "—" sem quebrar; fallback "último request" do card Velocidade tolera `null`; donut ocioso com `cached = 0`. → Task 4: mock A.
4. **Totais parciais** (`totals.prompt_ms = 0` / `decode_ms = 0`): card Velocidade mostra `--` em vez de `Infinity`/`NaN` (lição do I-1 da fase anterior). → Task 4: mock B.
5. **Ciclo de persistência do tema**: botão da página → `POST /api/tema` → reload serve o outro tema → restart mantém a escolha → submenu Temas da bandeja reflete o check. → Task 3.

## File Structure

```
Strata-Monitor/
├─ src/StrataMonitor/
│  ├─ Program.cs          top-level: mutex, error.log, coletor Strata, web, thread WinForms; classes DashForm e Temas
│  ├─ StrataMonitor.csproj    net8.0-windows, WinExe, win-x64, single-file; embute temas\*.html e stratamonitor.ico
│  ├─ app.manifest        requireAdministrator
│  ├─ stratamonitor.ico       gerado por scripts/gerar-icone.ps1 (não editar à mão)
│  └─ temas/
│     ├─ escuro.html      tema default: tokens escuros + Layout A completo (Task 2)
│     └─ claro.html       paleta clara, mesmos ids/estrutura (Task 3)
├─ assets/icons/stratamonitor.png   fonte do ícone (256×256)
├─ scripts/
│  ├─ build.ps1           compila para dist\Strata-Monitor\ (pasta fixa)
│  └─ gerar-icone.ps1     PNG → ICO (16–256 px, PNG dentro do ICO)
├─ docs/screenshots/      prints do README (Task 4)
├─ docs/superpowers/      specs/ (design) e plans/ (este arquivo)
├─ .github/workflows/build.yml   (Task 5)
├─ CHANGELOG.md · README.md · LICENSE · .gitignore · .gitattributes
└─ dist/                  saída do build (ignorada pelo git)
```

Removidos na Task 5: `server.py`, `static/`, `tests/`, `Iniciar-Strata-Monitor.bat`, `requirements.txt`, `__pycache__/`.

**Dev loop (tasks 1–3):** matar instância → rebuild → subir → conferir:

```powershell
Get-Process Strata-Monitor -ErrorAction SilentlyContinue | Stop-Process -Force
dotnet build src\StrataMonitor\StrataMonitor.csproj -c Release
Start-Process src\StrataMonitor\bin\Release\net8.0-windows\win-x64\Strata-Monitor.exe   # pode pedir UAC (manifest requireAdministrator)
curl.exe -s http://127.0.0.1:5150/api/metrics
```

---

### Task 1: Scaffold .NET + ícone + scripts + esqueleto que roda

**Files:**
- Create: `assets/icons/stratamonitor.png`
- Create: `scripts/gerar-icone.ps1`
- Create: `scripts/build.ps1`
- Create: `src/StrataMonitor/StrataMonitor.csproj`
- Create: `src/StrataMonitor/app.manifest`
- Create: `src/StrataMonitor/Program.cs`
- Create: `src/StrataMonitor/temas/escuro.html` (esqueleto mínimo: topbar + relógio + casca dos 6 cards + telemetria)
- Modify: `.gitignore` (acrescentar `dist/`)
- Create (commit): `docs/superpowers/specs/2026-12-06-strata-monitor-design.md` já existe e vai junto

**Interfaces:**
- Consumes: nada (primeira task).
- Produces:
  - `Temas.Current: string` · `Temas.Html(id: string): string` · `Temas.Set(id: string): void` · `Temas.List(): List<(string id, string name)>`
  - HTTP: `GET /` → HTML do tema; `GET /api/metrics` → `{ online, stale, data }`; `POST /api/tema` `{"id"}` → `{"ok":true}`
  - Snapshot = JSON cru do Strata com `live.prefill_tok_s_mean` sticky
  - Ícones: `assets/icons/stratamonitor.png` → `src/StrataMonitor/stratamonitor.ico` (embutido como `stratamonitor.ico`)

- [ ] **Step 1: Gerar o PNG do ícone**

Rodar PowerShell com System.Drawing e salvar `assets/icons/stratamonitor.png` (256×256, `Format32bppArgb`, fundo transparente):
- Barra vertical arredondada (canto ~12 px) de x=36 a x=84, y=36 a y=220, preenchida com `LinearGradientBrush` de `#00E5FF` (topo) a `#C04BFF` (base) — usar `GraphicsPath` para o retângulo arredondado.
- Monograma "IA" em `Segoe UI` Bold ~96 px (`GraphicsUnit.Pixel`), cor `#E8EDF5`, à direita da barra, verticalmente centralizado.
Conferir: arquivo existe e `Add-Type -AssemblyName System.Drawing; ([System.Drawing.Image]::FromFile("assets\icons\stratamonitor.png")).Size` → `256 x 256`.

- [ ] **Step 2: Criar `scripts/gerar-icone.ps1`**

Espelhar `C:\IA-Local\Projetos\ZeroDash\scripts\gerar-icone.ps1` (param `Png`/`Ico`, tamanhos 16/24/32/48/64/128/256 filtrados pelo tamanho da fonte, PNG dentro do ICO via `BinaryWriter`), com defaults ajustados:
- `$Png = (Join-Path (Split-Path $PSScriptRoot -Parent) "assets\icons\stratamonitor.png")`
- `$Ico = (Join-Path (Split-Path $PSScriptRoot -Parent) "src\StrataMonitor\stratamonitor.ico")`

- [ ] **Step 3: Rodar o gerador de ícone**

Run: `powershell -ExecutionPolicy Bypass -File scripts\gerar-icone.ps1`
Expected: `Ícone gerado: ...stratamonitor.ico (7 tamanhos, de 16 a 256 px)` e `src\StrataMonitor\stratamonitor.ico` existe.

- [ ] **Step 4: Criar `scripts/build.ps1`**

Espelhar `C:\IA-Local\Projetos\ZeroDash\scripts\build.ps1`:
- `$root = Split-Path $PSScriptRoot -Parent`; `$proj = Join-Path $root "src\StrataMonitor\StrataMonitor.csproj"`; lê `<Version>` do csproj via `[xml]`.
- `$out = Join-Path $root "dist\Strata-Monitor"` (pasta fixa, sem versão — o autostart aponta para ela).
- Se `Get-Process Strata-Monitor` existir → avisar ("O Strata-Monitor está aberto. Feche-o (ícone da bandeja > Sair) e rode de novo."), `exit 1`.
- Rodar `gerar-icone.ps1`; se `$out` existir, `Remove-Item -Recurse -Force`; `dotnet publish $proj -c Release -o $out`; reportar `Strata-Monitor v$ver compilado em: $out`.

- [ ] **Step 5: Criar `src/StrataMonitor/StrataMonitor.csproj`**

```xml
<Project Sdk="Microsoft.NET.Sdk.Web">
  <PropertyGroup>
    <OutputType>WinExe</OutputType>
    <TargetFramework>net8.0-windows</TargetFramework>
    <RuntimeIdentifier>win-x64</RuntimeIdentifier>
    <SelfContained>false</SelfContained>
    <PublishSingleFile>true</PublishSingleFile>
    <IncludeNativeLibrariesForSelfExtract>true</IncludeNativeLibrariesForSelfExtract>
    <UseWindowsForms>true</UseWindowsForms>
    <Nullable>enable</Nullable>
    <ImplicitUsings>enable</ImplicitUsings>
    <InvariantGlobalization>true</InvariantGlobalization>
    <SatelliteResourceLanguages>en</SatelliteResourceLanguages>
    <DebugType>none</DebugType>
    <IsTransformWebConfigDisabled>true</IsTransformWebConfigDisabled>
    <NoWarn>$(NoWarn);MSB3277</NoWarn>

    <AssemblyName>Strata-Monitor</AssemblyName>
    <RootNamespace>StrataMonitor</RootNamespace>
    <ApplicationManifest>app.manifest</ApplicationManifest>
    <ApplicationIcon>stratamonitor.ico</ApplicationIcon>

    <!-- Versão única do projeto (SemVer). Atualize aqui e no CHANGELOG.md a cada release. -->
    <Version>1.0.0</Version>
    <AssemblyVersion>1.0.0.0</AssemblyVersion>
    <FileVersion>1.0.0.0</FileVersion>
    <Product>Strata-Monitor</Product>
    <Description>Dashboard Strata para o minimonitor ZeroMOD 1920x480</Description>
    <Copyright>Copyright (c) 2026 m3pixel</Copyright>
  </PropertyGroup>
  <ItemGroup>
    <PackageReference Include="Microsoft.Web.WebView2" Version="1.0.*" />
    <EmbeddedResource Include="temas\*.html" LogicalName="tema.%(Filename)" />
    <EmbeddedResource Include="stratamonitor.ico" LogicalName="stratamonitor.ico" />
  </ItemGroup>
</Project>
```

- [ ] **Step 6: Criar `src/StrataMonitor/app.manifest`**

Cópia de `C:\IA-Local\Projetos\ZeroDash\src\ZeroDash\app.manifest` (`requireAdministrator`, `uiAccess="false"`).

- [ ] **Step 7: Criar `src/StrataMonitor/Program.cs`**

Top-level statements espelhando o ZeroDash, nesta ordem:

1. `using Microsoft.Web.WebView2.Core; using Microsoft.Web.WebView2.WinForms; using System.Text.Json.Nodes;`
2. Mutex `StrataMonitor.single` (`using var mtx = new Mutex(true, "StrataMonitor.single", out var first); if (!first) return;`) + handler `AppDomain.CurrentDomain.UnhandledException` appending to `error.log` em `AppContext.BaseDirectory`.
3. `const string Url = "http://127.0.0.1:5150"; const int PollMs = 1000;` e `var strataUrl = Environment.GetEnvironmentVariable("STRATA_MONITOR_STRATA_URL") ?? "http://127.0.0.1:8080";` + `var http = new HttpClient { Timeout = TimeSpan.FromMilliseconds(1500) };`
4. Estado do coletor: `JsonNode? data = null; bool online = false, stale = false; double? lastPrefill = null;`
5. Loop do coletor em `Task.Run` com `PeriodicTimer(TimeSpan.FromMilliseconds(PollMs))`:
   - `var json = await http.GetStringAsync(strataUrl + "/metrics"); var node = JsonNode.Parse(json);`
   - Guarda Strata (do `fetch_strata` do server.py): se `node?["engine"] == null` → `online = false; stale = data != null; continue;`
   - Sticky prefill: ler `node["live"]["prefill_tok_s_mean"]` (`GetValue<double?>()`); se não-nulo, guarda em `lastPrefill`; se `lastPrefill != null`, regrava em `node["live"]["prefill_tok_s_mean"]` (o JSON sempre carrega o último valor lido).
   - `data = node; online = true; stale = false;`
   - `catch` → `online = false; stale = data != null;`
6. Web: `WebApplication.CreateSlimBuilder()`, `builder.WebHost.UseUrls(Url)`, e:
   - `web.MapGet("/", (HttpContext c) => { c.Response.Headers.CacheControl = "no-store"; var id = c.Request.Query["tema"].ToString(); return Results.Text(Temas.Html(id == "" ? Temas.Current : id), "text/html; charset=utf-8"); });`
   - `web.MapGet("/api/metrics", () => Results.Json(new { online, stale, data }));`
   - `web.MapPost("/api/tema", async (HttpContext c) => { var b = await c.Request.ReadFromJsonAsync<TemaBody>(); if (b?.Id != null) Temas.Set(b.Id); return Results.Json(new { ok = true }); });`
   - `record TemaBody(string Id);` (bind case-insensitive: `{"id"}` funciona) — declarar junto com as classes no fim do arquivo (regra dos top-level statements: toda declaração de tipo vem depois das statements, como o ZeroDash faz com `struct MemSt`, `class DashForm` e `static class Temas`).
   - `web.Start();`
7. Thread WinForms (STAs): `Application.SetHighDpiMode(HighDpiMode.PerMonitorV2); Application.EnableVisualStyles(); Application.Run(new DashForm(Url));` → `ui.Join(); web.StopAsync().Wait();`
8. `class DashForm : Form` — espelhar o ZeroDash (linhas 115–197), com os ajustes:
   - `LoadIcon(size)` lê o recurso embutido `"stratamonitor.ico"`; `Ver => Assembly.GetName().Version!.ToString(3)` (→ `1.0.0`).
   - `const string TaskName = "Strata-Monitor";` helpers `Schtasks(args)` / `AutostartOn()` / `AutostartSet(bool)` idênticos ao ZeroDash; o XML da tarefa usa `<Description>Strata-Monitor - dashboard Strata do monitor ZeroMOD</Description>` e apaga tarefas legadas inexistentes sem erro (o `Schtasks("/Delete ...")` do ZeroDash já faz isso).
   - Tray: `NotifyIcon` com `Text = "Strata-Monitor v" + Ver`; `ContextMenuStrip` com: rótulo bold `Strata-Monitor v1.0.0`, separador, **Iniciar com Windows** (toggle + `ShowBalloonTip` em falha + `Checked = AutostartOn()` no `Opening`), **Temas** (submenu montado no `Opening` a partir de `Temas.List()`, `Checked` no atual, clique → `Temas.Set(id)` + `wv.CoreWebView2?.Reload()`), **Recarregar**, **Sair**.
   - `Load`: `Place()`; `CoreWebView2Environment.CreateAsync(null, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Strata-Monitor", "wv2"))`; `EnsureCoreWebView2Async(env)`; settings: `AreDefaultContextMenusEnabled = false`, `IsZoomControlEnabled = false`, `IsStatusBarEnabled = false`, `AreBrowserAcceleratorKeysEnabled = false`; `wv.Source = new Uri(url)`.
   - `Timer` 5000 ms → `Place()`. `Place()`: primeiro screen com `Bounds` 1920×480; se `null` → `Hide()`; senão `Show()` + ajusta `Bounds` (idêntico ao ZeroDash).
9. `static class Temas` — espelhar o ZeroDash (linhas 200–224): `Default = "escuro"`; `Dir = Path.Combine(AppContext.BaseDirectory, "temas")`; `Cfg = Path.Combine(LocalApplicationData, "Strata-Monitor", "tema.txt")`; `Current = Load()`; `Set(id)` grava o id; `Read(id)` valida `^[a-z0-9-]+$`, pasta tem prioridade sobre o recurso `"tema." + id`; `Html(id)` com fallback pro default; `List()` junta recursos + pasta; `Name(id)` lê `<meta name="tema-nome" content="...">`.

- [ ] **Step 8: Criar `src/StrataMonitor/temas/escuro.html` (esqueleto mínimo)**

HTML único (sem dependências externas), `<html lang="pt-BR" data-tema="escuro">`, `<meta name="tema-nome" content="Escuro">`, título `Strata-Monitor`. Conteúdo:
- `:root` com os tokens escuros atuais do painel (`static/index.html` linhas 9–45: `--bg:#04060c`, `--cyan:#00e5ff`, `--purple:#c04bff`, `--green:#00ff9d`, `--amber:#ffb020`, `--red:#ff4757`, superfícies glass, raios, fontes — copiar o bloco).
- `.wrap` flex column `height:100vh`, `padding:10px 14px`, `gap:10px`, `overflow:hidden`.
- Topbar (`.topbar`, 56 px, glass): brand-mark (barra gradiente cyan→purple), título **Strata-Monitor**, subtítulo `RTX 5070 Ti - developed by <span class="accent">m3pixel.com.br</span>` (accent verde); à direita: `<span class="dot" id="dot"></span>` + label `Strata`, `#date`, `#clock` (mono), botão `#themeToggle` (38 px circular) com os SVGs sol/lua do index.html atual.
- `.grid` (flex:1, `min-height:0`, `grid-template-columns:1.25fr 1.1fr .95fr 1.2fr 1.25fr 1.05fr`, gap 10 px) com 6 `.card` glass, cada um com `.card-title` e placeholders `--`: **Modelo**, **Velocidade**, **GPU**, **Memória**, **Contexto**, **Sistema**.
- Card da tabela de requests (glass, `flex:0 0 118px`): título **Requests recentes** + `<table>` com thead `Hora · Fim · Prompt · Reusado · Saída · Decode t/s · Hit · Duração` e `<tbody id="reqBody"></tbody>` vazio.
- Telemetria (glass, `flex:0 0 62px`): label **Telemetria** / `GPU · 60 amostras` + `<canvas id="sparkline" width="1560" height="46"></canvas>`.
- JS mínimo: `updateClock()` a cada 1 s (`pad2` HH:MM:SS e DD/MM/YYYY, idêntico ao index.html atual); `tick()` a cada 500 ms buscando `/api/metrics` e ligando `#dot` (`dot on` se `online`, `dot off` senão); `#themeToggle` → `fetch('/api/tema', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({id: document.documentElement.dataset.tema === 'claro' ? 'escuro' : 'claro'})}).then(() => location.reload())`.

- [ ] **Step 9: Atualizar `.gitignore`**

Acrescentar a linha `dist/` (o arquivo já tem `__pycache__/`, `*.pyc`, `*.log`, `.venv/`, `venv/`, `.pytest_cache/`, `.superpowers/`).

- [ ] **Step 10: Compilar**

Run: `dotnet build src\StrataMonitor\StrataMonitor.csproj -c Release`
Expected: build sem erros (0 warnings bloqueantes; restore do NuGet do WebView2 incluído).

- [ ] **Step 11: Encerrar o painel velho (Flask + janelas Chrome)**

```powershell
Get-Process Strata-Monitor -ErrorAction SilentlyContinue | Stop-Process -Force
$conn = Get-NetTCPConnection -LocalPort 5150 -State Listen -ErrorAction SilentlyContinue
if ($conn) { Stop-Process -Id ($conn.OwningProcess | Select-Object -First 1) -Force }
Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" |
  Where-Object { $_.CommandLine -like '*perfil_painel_f11*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
```
Conferir: `Get-NetTCPConnection -LocalPort 5150 -State Listen` não retorna nada (porta livre).

- [ ] **Step 12: Subir o esqueleto e verificar ponta a ponta**

```powershell
Start-Process src\StrataMonitor\bin\Release\net8.0-windows\win-x64\Strata-Monitor.exe
```
(UAC pode aparecer — confirmar.) Conferir:
1. Janela sem borda apareceu no monitor ZeroMOD (1920×480); ícone na bandeja perto do relógio.
2. `curl.exe -s http://127.0.0.1:5150/api/metrics` → `"online":true`, `data.engine.model` presente (Strata do usuário ao vivo).
3. `curl.exe -s http://127.0.0.1:5150/` → HTML com `Strata-Monitor`, `id="dot"`, `id="sparkline"`.
4. Menu da bandeja: título **Strata-Monitor v1.0.0**, itens Iniciar com Windows / Temas (mostra **Escuro** com check) / Recarregar / Sair.
5. Estado offline: matar o processo, subir com `$env:STRATA_MONITOR_STRATA_URL='http://127.0.0.1:9999'` → `"online":false,"stale":false,"data":null`; subir de novo sem a env (Strata real) → `"online":true`.

- [ ] **Step 13: Commit**

```powershell
git add docs/superpowers/specs
git commit -m "docs: design da reforma 1.0.0"
git add .gitignore assets/ scripts/ src/
git commit -m "feat: esqueleto .NET 8 com coletor Strata, bandeja, temas e build"
```

---

### Task 2: Tema escuro — Layout A completo

**Files:**
- Modify: `src/StrataMonitor/temas/escuro.html` (reescrever o esqueleto da Task 1 com o Layout A completo)

**Interfaces:**
- Consumes (Task 1): `GET /api/metrics` → `{ online, stale, data }`; `data` = JSON cru do Strata com as chaves do spec ("Formatos verificados"): `engine.{model,kv,spec,mtp_max,max_context,gen,expert_slots,expert_cache_mib}`, `live.{state,queued,prompt_tokens,prompt_read,generated,tok_s,prefill_tok_s_mean,reused}`, `totals.{requests,prompt_tokens,reused,output_tokens,prompt_ms,decode_ms,drafts_offered,drafts_accepted,since}`, `hardware.*`, `hardware_static.{gpu_name,cpu_name,cores,threads}`, `history.{gpu_util,tok_s,...}` (dict de 10 séries × 60 valores), `conversation_cache.{bytes,slots,parked}`, `requests[]` (mais novo primeiro: `time,finish,prompt_tokens,reused,output_tokens,decode_tok_s,hit_rate,duration_s,prompt_ms,gen`); `POST /api/tema` `{"id"}`.
- Produces: ids usados pela Task 3 (claro.html espelha a estrutura): `#dot`, `#date`, `#clock`, `#themeToggle`, `#mModel`, `#mState`, `#mQueued`, `#mTech`, `#mFoot`, `#vDecode`, `#vPrefill`, `#vWindow`, `#gUtil`, `#gSpark`, `#gTemp`, `#gPower`, `#memVramPct`, `#memVram`, `#barVram`, `#memRamPct`, `#memRam`, `#barRam`, `#memExperts`, `#ctxPct`, `#ctxSub`, `#segCached`, `#segRead`, `#segAnswer`, `#legCached`, `#legRead`, `#legAnswer`, `#legFree`, `#ctxConv`, `#sCpu`, `#sNvme`, `#sPcie`, `#sCpuName`, `#reqBody`, `#sparkline`.

- [ ] **Step 1: Reescrever `temas/escuro.html` com o Layout A completo**

Layout validado no mockup (`.superpowers/brainstorm/875-1796581862/content/dashboard-layout.html`, opção A) — vertical: topbar 56 px → grid de 6 cards (flex:1 ≈ 194 px) → tabela de requests (~118 px) → telemetria 62 px. Vocabulário CSS do mockup: `.d-wrap` (tokens), `.d-card`, `.d-ct`, `.d-kpi` (`.d-xl` 38 px / `.d-lg` 27 px / `.d-md` 21 px), `.d-lbl`, `.d-row`, `.d-bar-bg/.d-bar-fill`, `.d-chip` (+`.on` verde, `.info` âmbar), `.d-table`, `.d-tele`. Manter os tokens `:root` do esqueleto (Task 1) e o fundo com glow cyan/purple + vinheta (body::before/after do index.html atual).

Conteúdo de cada card (fórmulas fixas; `last` = `data.requests[0]` ou `null`; `fmt(v,d)` → `--` se null/NaN, senão `toFixed(d)`; `kfmt(v)` → `v >= 1000 ? (v/1000).toFixed(1)+'K' : Math.round(v)`):

- **Topbar:** dot (`online` → `dot on`, senão `dot off`) + label **Strata**; `#date`/`#clock` a 1 s; `#themeToggle` (handler da Task 1).
- **Modelo:** `#mModel` = `engine.model` (mono, ellipsis); chip `#mState` com `live.state` mapeado `{idle:'ociosa', reading:'lendo', generating:'gerando', unloaded:'descarregado', queued:'na fila'}` (chip `.info` quando reading/generating); `#mQueued` = `live.queued + ' na fila'` (só se > 0); `#mTech` = `KV {engine.kv} · spec {engine.spec} · MTP máx {engine.mtp_max}`; `#mFoot` = `{totals.requests} requests · cache {cache}% · desde {HH:MM}`, onde cache = `totals.prompt_tokens > 0 ? (totals.reused/totals.prompt_tokens*100).toFixed(1) : '--'` e desde = `new Date(totals.since*1000)` → `pad2(HH):pad2(MM)`.
- **Velocidade:** `#vDecode` (`.d-xl` + unidade `t/s`): `live.state==='generating' && live.tok_s != null ? live.tok_s : (totals.decode_ms > 0 ? totals.output_tokens/(totals.decode_ms/1000) : (last ? last.decode_tok_s : null))` → `fmt(...,1)`; `#vPrefill` (`.d-lg` + `t/s`): `live.prefill_tok_s_mean != null ? live.prefill_tok_s_mean : (totals.prompt_ms > 0 ? (totals.prompt_tokens - totals.reused)/(totals.prompt_ms/1000) : (last && last.prompt_ms > 0 ? last.prompt_tokens/(last.prompt_ms/1000) : null))` → `fmt(...,0)` (valores ~2,3 mil); rótulos `Decode · média exec.` / `Prefill · agora`; `#vWindow` = `janela 60 s · máx {max} · mín {min} t/s` com máx/mín de `history.tok_s` (`fmt(...,0)`).
- **GPU:** `#gUtil` (`.d-xl` + `%`) = `hardware.gpu_util`; sparkline `#gSpark` (SVG `<polyline>` + área, viewBox `0 0 300 34`, `preserveAspectRatio="none"`, 60 pontos de `history.gpu_util`, max 100 — desenhar como o `sparklineDraw` do index.html atual, mas em SVG); `#gTemp` = `{hardware.gpu_temp} °C`; `#gPower` = `{hardware.gpu_power} / {hardware.gpu_power_limit} W`.
- **Memória:** duas linhas (VRAM, RAM) cada uma com label, `%` à direita e valor + barra: VRAM = `hardware.gpu_mem_used`/`gpu_mem_total` → GiB (`/2^30`, `fmt(...,1)` cada) e `pct = used/total*100` (arredonda, barra `width:pct%`); RAM = `hardware.ram_used`/`ram_total` igual; `#memExperts` = `experts em VRAM: {engine.expert_slots.toLocaleString('pt-BR')} ({(engine.expert_cache_mib/1024).toFixed(1)} GB)`.
- **Contexto:** donut SVG (viewBox `0 0 90 90`): circle de fundo (trilho, `stroke rgba(148,163,190,.15)`, width 10) + 3 circles de segmento (`#segCached` ciano `#00e5ff`, `#segRead` âmbar `#ffb020`, `#segAnswer` roxo `#c04bff`), todos `cx=45 cy=45 r=36`, `transform="rotate(-90 45 45)"`, `stroke-dasharray="{len} 226.2"` com offsets cumulativos (C = 226.2 = 2π·36); centro: `#ctxPct` (17 px bold mono) + `#ctxSub` (9 px, `{kfmt(used)} / {kfmt(ctx)}`). Matemática (idêntica ao `contextParts` do Strata, app.js:553):
  ```
  ctx = engine.max_context
  reading/generating: p = live.prompt_tokens || 0
    cached = min(live.reused || 0, p)
    read   = generating ? p - cached : min(max(0, (live.prompt_read || 0) - cached), p - cached)
    answer = generating ? max(0, live.generated || 0) : 0
  idle (e engine.gen == last.gen, quando ambos != null):
    cached = (last.prompt_tokens || 0) + (last.output_tokens || 0); read = answer = 0
  used = cached + read + answer
  scale = ctx > 0 && used > ctx ? ctx / used : 1
  pct   = ctx ? Math.round(Math.min(1, used / ctx) * 100) : null
  len_i = 226.2 * part_i * scale / ctx   (opacity 0 se len < 1)
  tone: danger se used > ctx (vermelho no centro); warn se pct >= 85 (âmbar)
  ```
  Legenda (4 linhas com quadrinho colorido): Cached/Lendo/Resposta/Livre = `kfmt(cached)`/`kfmt(read)`/`kfmt(answer)`/`kfmt(max(0, ctx - used))`; `#ctxConv` = `conv cache: {Math.round(conversation_cache.bytes/1048576)} MiB · {conversation_cache.slots} slots · {conversation_cache.parked} parked`.
- **Sistema:** `#sCpu` (`.d-lg` + `%`) = `hardware.cpu`; `#sNvme` = `NVMe R {fmt(disk_read_mb,1)} / W {fmt(disk_write_mb,1)} MB/s`; `#sPcie` = `PCIe {hardware.gpu_pcie_gen} ×{hardware.gpu_pcie_width} · RX {fmt(gpu_pcie_rx_mb,1)} / TX {fmt(gpu_pcie_tx_mb,1)} MB/s`; `#sCpuName` = `{hardware_static.cpu_name} · {cores}c/{threads}t` (11.5 px, muted).
- **Tabela:** `#reqBody` = últimas 6 de `data.requests` (já vem mais novo primeiro): Hora = `new Date(time*1000)` → `pad2:pad2:pad2`; Fim = `finish`; Prompt/Reusado/Saída = `toLocaleString('pt-BR')`; Decode t/s = `fmt(decode_tok_s,1)`; Hit = `hit_rate != null ? (hit_rate*100).toFixed(1)+'%' : '--'`; Duração = `fmt(duration_s,1)+' s'`. Sem requests → uma row com `colspan=8` e `—`.
- **Telemetria:** `#sparkline` com `sparklineDraw` do index.html atual (linhas-guia 25/50/75/100, área em gradiente ciano, linha 2 px, max 100) a partir de `history.gpu_util`.
- **`tick()` (500 ms):** busca `/api/metrics`; se `!r.online` → dot off; se `r.data == null` → tudo `--`, barras 0%, `#ctxPct` `--`, tabela com row `—`, sparkline vazia; senão renderiza tudo acima (stale não muda nada além do dot). `catch` → console.error.

- [ ] **Step 2: Rebuild e reiniciar**

```powershell
Get-Process Strata-Monitor -ErrorAction SilentlyContinue | Stop-Process -Force
dotnet build src\StrataMonitor\StrataMonitor.csproj -c Release
Start-Process src\StrataMonitor\bin\Release\net8.0-windows\win-x64\Strata-Monitor.exe
```

- [ ] **Step 3: Verificar os 6 cards com dados ao vivo**

Abrir `http://127.0.0.1:5150/` no navegador via chrome-devtools (viewport 1920×480) e conferir:
1. Modelo: nome do modelo real, chip de estado coerente com `live.state`, fila, linha KV/spec/MTP, rodapé com total de requests, cache % e "desde".
2. Velocidade: decode e prefill numéricos (ou `--` se Strata nunca leu), linha "janela 60 s · máx · mín".
3. GPU: % grande, sparkline desenhada (60 pontos), temp, power/limite.
4. Memória: VRAM e RAM em GB com % e barras; linha de experts.
5. Contexto: donut com segmentos (ocioso: cached do último request), centro com % e `used / ctx`, legenda, linha conv cache.
6. Sistema: CPU, NVMe R/W, PCIe gen×largura RX/TX, nome da CPU 8c/16t.
7. Tabela com até 6 rows (hora, fim, prompt, reusado, saída, decode, hit %, duração).
8. Telemetria com a curva de GPU.
9. Console limpo (zero erros); `document.documentElement.scrollHeight <= 480` (sem rolagem).

- [ ] **Step 4: Verificar o estado offline (Review Focus 1)**

```powershell
Get-Process Strata-Monitor -ErrorAction SilentlyContinue | Stop-Process -Force
$env:STRATA_MONITOR_STRATA_URL='http://127.0.0.1:9999'
Start-Process src\StrataMonitor\bin\Release\net8.0-windows\win-x64\Strata-Monitor.exe
```
Conferir no navegador: bolinha vermelha, todos os valores `--`, tabela com row `—`, telemetria plana, **console sem exceções**. Matar, limpar a env (`Remove-Item Env:STRATA_MONITOR_STRATA_URL`) e subir de novo com o Strata real → bolinha verde e dados voltam (Review Focus 2: `stale` só aparece quando houve snapshot; o código da Task 1 já cobre — conferir por inspeção: `stale = data != null` no catch).

- [ ] **Step 5: Commit**

```powershell
git add src/StrataMonitor/temas/escuro.html
git commit -m "feat: tema escuro com layout A completo e dados ao live do Strata"
```

---

### Task 3: Tema claro — alternância e persistência

**Files:**
- Create: `src/StrataMonitor/temas/claro.html`

**Interfaces:**
- Consumes (Task 2): estrutura/ids/fórmulas do `escuro.html`; `POST /api/tema` (Task 1); `Temas.List()`/`Temas.Set()` (Task 1).
- Produces: tema `claro` listado na bandeja; persistência em `%LocalAppData%\Strata-Monitor\tema.txt`.

- [ ] **Step 1: Criar `src/StrataMonitor/temas/claro.html`**

Mesma estrutura, ids e JS do `escuro.html` (copiar), com estas diferenças:
- `<html lang="pt-BR" data-tema="claro">` e `<meta name="tema-nome" content="Claro">`.
- Tokens: o bloco `[data-theme="light"]` do `static/index.html` atual (linhas 47–76: `--bg:#e9eef6`, `--bg-1:#f5f8fc`, `--bg-2:#dce3ee`, superfícies brancas glass, `--text:#0f1826`, `--cyan:#00a8c8`, `--purple:#9b2fd6`, `--green:#00a86b`, `--amber:#d98800`, `--red:#d63a48`, ai-tints) aplicado direto no `:root` deste arquivo.
- `#sparkline` com o filtro do modo claro: `filter: brightness(0.45) drop-shadow(0 0 6px rgba(0,150,190,0.3))`.
- Botão `#themeToggle` mostra a **lua** (no escuro mostra o sol — inverter a exibição via `data-tema`).

- [ ] **Step 2: Rebuild e reiniciar**

```powershell
Get-Process Strata-Monitor -ErrorAction SilentlyContinue | Stop-Process -Force
dotnet build src\StrataMonitor\StrataMonitor.csproj -c Release
Start-Process src\StrataMonitor\bin\Release\net8.0-windows\win-x64\Strata-Monitor.exe
```

- [ ] **Step 3: Verificar o ciclo de alternância (Review Focus 5)**

1. No navegador (5150, tema escuro atual): clicar no botão de tema → página recarrega em **claro**.
2. Conferir persistência: `Get-Content "$env:LOCALAPPDATA\Strata-Monitor\tema.txt"` → `claro`.
3. Matar o processo e subir de novo → abre em **claro** (a escolha sobrevive ao restart).
4. Bandeja → Temas: lista **Claro** e **Escuro** (ordem alfabética), check no atual; clicar em Escuro → WebView recarrega escuro; `tema.txt` → `escuro`.
5. Clicar de novo no botão da página → volta claro; recarregar a página (F5) mantém.
6. Console limpo em todos os passos.

- [ ] **Step 4: Commit**

```powershell
git add src/StrataMonitor/temas/claro.html
git commit -m "feat: tema claro com alternância persistida e submenu na bandeja"
```

---

### Task 4: Verificação ponta a ponta + screenshots

**Files:**
- Create: `docs/screenshots/painel-escuro.png`
- Create: `docs/screenshots/painel-claro.png`
- Create (scratch, não commitar): `mock_metrics.py` na raiz (apagado no Step 6)

**Interfaces:**
- Consumes (Tasks 1–3): exe compilado; `dist\Strata-Monitor\` (via build.ps1); endpoints; temas.
- Produces: screenshots do README; `dist\Strata-Monitor\Strata-Monitor.exe` rodando como painel de produção na 5150.

- [ ] **Step 1: Compilar o artefato final**

```powershell
Get-Process Strata-Monitor -ErrorAction SilentlyContinue | Stop-Process -Force
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```
Expected: `Strata-Monitor v1.0.0 compilado em: ...dist\Strata-Monitor`. Conferir o shape da dist (igual ao ZeroDash): `dist\Strata-Monitor\` contém `Strata-Monitor.exe` + os xmls `Microsoft.Web.WebView2.*.xml`.

- [ ] **Step 2: Subir o exe de dist e verificar a janela**

```powershell
Start-Process dist\Strata-Monitor\Strata-Monitor.exe
```
Conferir: janela encaixada no ZeroMOD (1920×480, sem borda); ícone na bandeja com tooltip `Strata-Monitor v1.0.0`; menu com título bold, Iniciar com Windows (desmarcado), Temas, Recarregar, Sair.

- [ ] **Step 3: Verificar o contrato com o Strata real**

`curl.exe -s http://127.0.0.1:5150/api/metrics` e conferir:
1. `"online":true`, `"stale":false`.
2. `data.engine.model` = modelo do usuário; `data.engine.max_context` = 262144.
3. `data.history.gpu_util` tem 60 amostras.
4. `data.requests` vem do mais novo pro mais antigo (primeiro `time` ≥ segundo).
5. `data.hardware.gpu_util`, `gpu_temp`, `gpu_power` numéricos; `hardware_static.cpu_name` preenchido.

- [ ] **Step 4: Mocks de borda (Review Focus 3 e 4)**

Criar `mock_metrics.py` (scratch na raiz) — um `http.server` em `127.0.0.1:8081` que serve o JSON do Strata **na rota `/metrics`** (o coletor busca `{STRATA_MONITOR_STRATA_URL}/metrics`), configurável por flag. Dois cenários:

- **Mock A (ocioso, requests vazio):** `live.state = "idle"` e todos os campos por-request `null`; `totals` com `requests: 0`, `prompt_tokens: 0`, `reused: 0`, `prompt_ms: 0`, `decode_ms: 0`, `since: <epoch>`; `requests: []`. Esperado no painel: tabela com row `—`; donut com `cached = 0` e free cheio (`pct` 0%); Velocidade `--`/`--` e janela 60 s; Modelo com `0 requests` e cache `--`.
- **Mock B (totais parciais):** igual ao A, porém `live.state = "generating"`, `live.tok_s = 95.3`, `live.prompt_tokens = 5000`, `live.prompt_read = 5000`, `live.generated = 120`, `live.reused = 2000`, `totals.prompt_ms = 0` e `totals.decode_ms = 0`, `requests: [{time, finish:"stop", prompt_tokens: 5000, reused: 2000, output_tokens: 120, decode_tok_s: 95.3, hit_rate: 0.9, duration_s: 12.5, prompt_ms: 0, gen: 1}]`. Esperado: decode 95.3 (vem do `live.tok_s`), prefill cai no último request (`5000/(0)/...` → guard: `last.prompt_ms > 0` falso → `--`) **sem** `Infinity`/`NaN` em lugar nenhum.

Rodar cada cenário (matar o Strata-Monitor entre eles):
```powershell
python mock_metrics.py A   # sobe o mock na 8081
$env:STRATA_MONITOR_STRATA_URL='http://127.0.0.1:8081'
Start-Process dist\Strata-Monitor\Strata-Monitor.exe
# conferir no navegador (chrome-devtools, 1920x480); depois matar o processo
```
Console limpo nos dois cenários.

- [ ] **Step 5: Voltar ao Strata real e capturar os screenshots**

```powershell
Get-Process Strata-Monitor -ErrorAction SilentlyContinue | Stop-Process -Force
Remove-Item Env:STRATA_MONITOR_STRATA_URL -ErrorAction SilentlyContinue
Start-Process dist\Strata-Monitor\Strata-Monitor.exe
```
No chrome-devtools, abrir `http://127.0.0.1:5150/` com viewport 1920×480:
1. Tema escuro → screenshot → salvar `docs/screenshots/painel-escuro.png`.
2. Abrir `http://127.0.0.1:5150/?tema=claro` (serve o claro sem persistir) → screenshot → salvar `docs/screenshots/painel-claro.png`.

- [ ] **Step 6: Testar o autostart e limpar o scratch**

1. Bandeja → **Iniciar com Windows** (marcar) → conferir: `schtasks /Query /TN Strata-Monitor` sai com código 0 e a lista mostra a tarefa (gatilho de logon, delay 10 s).
2. Desmarcar → `schtasks /Query /TN Strata-Monitor` falha (tarefa removida). **Deixar desmarcado** — ligar/desligar fica a critério do usuário; avisar na mensagem final.
3. `Remove-Item mock_metrics.py`.

- [ ] **Step 7: Commit**

```powershell
git add docs/screenshots/
git commit -m "docs: screenshots do painel escuro e claro"
```

---

### Task 5: Limpeza do repo + README + CHANGELOG + CI

**Files:**
- Delete: `server.py`, `static/index.html`, `static/favicon.ico`, `tests/test_server.py`, `tests/mock_llama.py`, `tests/__init__.py`, `Iniciar-Strata-Monitor.bat`, `requirements.txt`
- Modify: `README.md` (reescrever)
- Create: `CHANGELOG.md`
- Create: `.github/workflows/build.yml`
- Create: `.gitattributes`

**Interfaces:**
- Consumes (Tasks 1–4): estrutura final do repo; screenshots em `docs/screenshots/`.
- Produces: repo limpo e documentado; CI que compila a cada push e publica release em tags `v*`.

- [ ] **Step 1: Remover os arquivos velhos**

```powershell
git rm server.py requirements.txt Iniciar-Strata-Monitor.bat
git rm -r static tests
Remove-Item __pycache__ -Recurse -Force -ErrorAction SilentlyContinue
```
Conferir: `git status` mostra as remoções staged; a árvore tem só `assets/ docs/ scripts/ src/ .github/ (a criar) + LICENSE README.md CHANGELOG.md (a criar) .gitignore .gitattributes (a criar)`.

- [ ] **Step 2: Reescrever `README.md`**

Espelhar a estrutura do README do ZeroDash (`C:\IA-Local\Projetos\ZeroDash\README.md`), adaptada:
- Título **Strata-Monitor** + uma linha: dashboard Strata em tempo real para o minimonitor **ZeroMOD 1920×480**; Strata como fonte única (`/metrics`), coletor a 1 Hz, temas escuro/claro.
- Citação de versão atual **1.0.0** — Windows 11 x64.
- Screenshot: `![Strata-Monitor - tema escuro](docs/screenshots/painel-escuro.png)`.
- Sumário (âncoras) → Recursos → Como funciona → Requisitos → Compilar → Executar e autostart → Temas → Estrutura → Versionamento.
- **Recursos:** topbar (marca, bolinha de status do Strata, data/relógio, botão de tema); 6 cards — Modelo (nome, estado, fila, KV/spec/MTP, total de requests, cache %, desde), Velocidade (decode médio da execução, prefill, janela 60 s máx/mín), GPU (carga + sparkline, temp, power vs limite), Memória (VRAM e RAM em GB com % e barras, experts em VRAM), Contexto (donut cached/lendo/resposta/livre, conv cache), Sistema (CPU, NVMe R/W, PCIe gen×largura RX/TX, nome da CPU); tabela de requests recentes; telemetria de GPU no rodapé.
- **Como funciona:** diagrama tipo `Strata /metrics → Strata-Monitor.exe (coleta a 1 Hz) → http://127.0.0.1:5150 → janela WebView2 no ZeroMOD`; API: `/`, `/api/metrics`, `/api/tema`; UI consome a cada 500 ms; servidor escuta só em 127.0.0.1.
- **Requisitos:** tabela — .NET 8 Runtime (executar), WebView2 Runtime (janela), .NET 8 SDK (só compilar), Strata rodando (fonte dos dados; a porta pode ser trocada via `STRATA_MONITOR_STRATA_URL`). Nota: roda como administrador (necessário para a tarefa de autostart sem UAC).
- **Compilar:** `.\scripts\build.ps1` → `dist\Strata-Monitor\` (pasta fixa); dica de execution policy igual ao ZeroDash; GitHub Actions compila a cada push e publica `.zip` em tags `v*`.
- **Executar e autostart:** passos numerados + lista do menu da bandeja (versão, Iniciar com Windows — tarefa agendada `Strata-Monitor`, logon +10 s, sem UAC; Temas; Recarregar; Sair); mover a pasta → desmarcar/marcar de novo.
- **Temas:** Escuro (padrão) e Claro; botão ao lado do relógio e submenu da bandeja; escolha salva em `%LocalAppData%\Strata-Monitor\tema.txt`; temas extras soltos na pasta `temas` ao lado do exe (sem recompilar). Tabela com os 2 screenshots.
- **Estrutura do repositório:** a árvore da seção "File Structure" deste plano, sem `dist/` e `__pycache__`.
- **Versionamento:** SemVer; versão única no `.csproj` + `CHANGELOG.md`.
- **Créditos:** developed by m3pixel.com.br.

- [ ] **Step 3: Criar `CHANGELOG.md`**

Formato Keep a Changelog pt-BR (espelhar o cabeçalho do `C:\IA-Local\Projetos\ZeroDash\CHANGELOG.md`), entrada:

```markdown
## [1.0.0] - 2026-12-06
### Adicionado
- Primeira versão em C#/.NET 8: `Strata-Monitor.exe` único com temas embutidos.
- Coletor do Strata a 1 Hz (fonte única dos dados; nvidia-smi e llama.cpp descartados), com prefill sticky.
- Layout em 6 cards (Modelo, Velocidade, GPU, Memória, Contexto, Sistema) + tabela de requests recentes + telemetria de GPU no rodapé.
- Janela WebView2 sem borda encaixada no monitor ZeroMOD 1920×480 (oculta se ele não existir).
- Ícone na bandeja com menu: versão, Iniciar com Windows (tarefa agendada), Temas, Recarregar e Sair.
- Temas Escuro (padrão) e Claro, com botão ao lado do relógio, submenu na bandeja e escolha salva.
- Endpoints locais `/`, `/api/metrics` e `/api/tema` (somente 127.0.0.1:5150).
- Workflow do GitHub Actions: compila a cada push e publica release com `.zip` em tags `v*`.
### Alterado
- Painel antigo (Flask + HTML estático + .bat) substituído pelo exe; a porta do dashboard continua 5150.
```

- [ ] **Step 4: Criar `.github/workflows/build.yml`**

Espelhar `C:\IA-Local\Projetos\ZeroDash\.github\workflows\build.yml` com os paths do Strata-Monitor: `on: push (main + tags v*) / pull_request / workflow_dispatch`; `permissions: contents: write`; job `build` em `windows-latest`: checkout@v4 → setup-dotnet@v4 (8.0.x) → `./scripts/build.ps1` → Empacotar (`[xml]$x = Get-Content src/StrataMonitor/StrataMonitor.csproj`; `$ver = @($x.Project.PropertyGroup.Version)[0]`; `Compress-Archive -Path "dist/Strata-Monitor/*" -DestinationPath "Strata-Monitor-v$ver.zip"`; `ASSET=Strata-Monitor-v$ver.zip` no `GITHUB_ENV`) → upload-artifact@v4 → `softprops/action-gh-release@v2` se `startsWith(github.ref, 'refs/tags/v')`.

- [ ] **Step 5: Criar `.gitattributes`**

```
* text=auto
*.ps1 text eol=crlf
*.ico binary
*.png binary
```

- [ ] **Step 6: Verificar a limpeza**

1. `git grep -l -i "llama\|nvidia-smi\|server\.py\|Iniciar-Strata-Monitor\|flask"` → vazio (ou só `CHANGELOG.md` mencionando a remoção).
2. A seção "Estrutura do repositório" do README bate com a árvore real.
3. `dotnet build src\StrataMonitor\StrataMonitor.csproj -c Release` → verde.

- [ ] **Step 7: Commit**

```powershell
git add -A
git commit -m "chore: repo limpo, README 1.0.0, CHANGELOG e CI"
```

