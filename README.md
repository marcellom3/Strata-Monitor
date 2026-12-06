# IA-Monitor — RTX 5070 Ti + Strata / llama.cpp

Dashboard fullscreen para monitor secundário (1920x480), exibindo em tempo real:
- **Detecção automática do servidor de IA**: Strata (porta 8080) ou llama.cpp
  (porta 1234) — o que estiver rodando acende o painel;
- **GPU** (via `nvidia-smi`): utilização, VRAM, temperatura, fan, power;
- **Memória**: VRAM e RAM do sistema em GB e %;
- **Sistema**: CPU %, NVMe leitura/escrita (MB/s), PCIe RX/TX (MB/s);
- **Card IA dinâmico**: modelo carregado, tok/s de prompt e geração,
  requisições ativas, uso de contexto — com extras do Strata: cache hit %,
  MTP aceito %, estado e prefill tok/s;
- **Telemetria**: sparkline da última hora de utilização de GPU;
- **Tema** dark (padrão) e light, com persistência em `localStorage`.

## Versões em que a solução foi construída e testada

Matriz real do ambiente onde o dashboard foi desenvolvido e validado.
Use como referência ao atualizar qualquer componente — se a lógica quebrar
após um update, é provável que a mudança esteja em um dos itens abaixo
(especialmente os backends, cujas métricas variam entre builds — ver notas
nas seções 1 e 2).

| Componente | Versão | Observação |
|---|---|---|
| OS | Windows 11 Pro 10.0.26200 | |
| GPU | NVIDIA GeForce RTX 5070 Ti (16 GB) | single-GPU, WDDM |
| Driver NVIDIA | 610.88 (KMD 610.88, UMD 13.3) | fornece `nvidia-smi` |
| CUDA Toolkit | 13.3 (V13.3.73) | runtime do Strata / llama.cpp |
| **Strata** (backend primário) | 0.2.28 — engine 0.1.75.1 | porta 8080; modelo Qwen4-35B-A3B UD-Q4_K_XL (n_ctx 262144, KV int8); registrado em 2026-12-06 |
| llama.cpp (backend secundário) | commit `ee4c505a4` (~`b10499`+6) | binário `llama-server.exe` compilado em 2026-08-17; flags do processo: `-c 131072 --cache-type-k q4_0 --cache-type-v q4_0 -kvu --cache-ram 12288 -ngl 99 -fa on --spec-type draft-mtp --metrics --host 0.0.0.0 --port 1234` |
| Modelo testado (llama.cpp) | Qwen3.8-27B-UD-IQ3_XXS (Q4_K) | 27.3B params, n_ctx 131072, spec-decode MTP (draft n-max 2) |
| Python | 3.11.15 | (mínimo aceito: 3.9+) |
| Flask | 3.1.3 | |
| requests | 2.33.0 | |
| Navegador do painel | Chrome, modo `--app` | perfil `C:\temp\perfil_painel_f11` |

### Pontos de ruptura conhecidos ao atualizar

1. **Strata** — formato do JSON de `/metrics` (chaves `engine`/`live`/
   `totals`/`hardware`). Se quebrar, confira `http://localhost:8080/metrics`
   e ajuste `extract_strata()` em `server.py`.
2. **llama.cpp** — os nomes/semântica das métricas `llamacpp:*` variam entre
   builds (ex.: neste build os gauges `*_tokens_seconds` ficam em 0; o tok/s
   é derivado do delta dos contadores em `server.py`). Se quebrar, confira
   `http://localhost:1234/metrics` e ajuste `fetch_llama()`.
3. **Driver NVIDIA** — as colunas de `--query-gpu` são estáveis entre versões
   recentes, mas o parser assume **ordem fixa** dos campos (ver `poll_gpu()`).
   Se quebrar, confira a saída de
   `nvidia-smi --query-gpu=... --format=csv,noheader,nounits`.
4. **Python/Flask** — risco baixo. API do Flask 3.x usada é estável;
   mantenha 3.9+ e `flask>=3.0.0`.

## 1. Instalar dependências

```bash
cd ia-monitor
pip install -r requirements.txt
```

Requisitos mínimos:

| Requisito | Observação |
|---|---|
| Python 3.9+ | para o backend Flask |
| `flask`, `requests` | via `requirements.txt` |
| Driver NVIDIA | o `nvidia-smi` precisa estar no PATH (vem com o driver Windows/Linux) |
| CUDA + toolkit | somente para os backends rodarem o modelo na GPU |
| Strata ou `llama-server` | ao menos um dos dois; o que não estiver rodando aparece como offline no painel |

## 2. Habilitar métricas nos backends

- **llama.cpp**: ao subir o `llama-server`, adicione a flag `--metrics`:

  ```bash
  llama-server -m seu_modelo.gguf --port 1234 --metrics
  ```

  Sem essa flag, o dashboard ainda funciona normalmente — só mostra o card do
  llama.cpp como "offline" e foca nas métricas de GPU.

- **Strata**: expõe `/metrics` em JSON nativamente, **sem nenhuma flag**.

> Nota: os nomes exatos das métricas Prometheus expostas pelo llama.cpp podem
> variar um pouco entre versões. Se os campos de tokens/s aparecerem como
> `--` mesmo com `--metrics` ativo, acesse `http://localhost:1234/metrics`
> no navegador, veja os nomes reais das métricas retornadas, e ajuste o
> dicionário `m.get(...)` em `fetch_llama()` dentro de `server.py`.

## 3. Rodar o sistema

**Manual:**

```bash
python server.py
```

Ele sobe em `http://localhost:5150`.

**Automático (recomendado para este cenário):** rode `Iniciar-IA-Monitor.bat`.
O script:

1. inicia o `server.py` numa janela minimizada;
2. espera o Flask ficar disponível (checando `http://127.0.0.1:5150/api/stats`);
3. abre o Chrome em modo app no monitor secundário (1920x480):

```bat
chrome --app="http://localhost:5150" --window-position=320,1440 --window-size=1920,480 --force-device-scale-factor=1 --start-fullscreen --user-data-dir="C:\temp\perfil_painel_f11"
```

A posição `--window-position` depende de onde o monitor secundário ficou na
disposição do Windows — veja a seção "Chrome em modo app no monitor
secundário" abaixo para fazer a conta.

**Portas dos backends:** os defaults são Strata `8080` e llama.cpp `1234`,
definidos no topo do `server.py` (`STRATA_SERVER_URL` / `LLAMA_SERVER_URL`).
Para teste ou cenário diferente, sobrescreva pelas variáveis de ambiente sem
editar código:

```powershell
$env:IA_MONITOR_STRATA_URL = 'http://127.0.0.1:8080'
$env:IA_MONITOR_LLAMA_URL  = 'http://127.0.0.1:1234'
```

## 4. Particularidades deste projeto (cenario atual)

Este projeto foi desenvolvido para o cenário específico:
**Strata / llama.cpp + RTX 5070 Ti + monitor secundário 1920x480** — um painel
sempre ligado ao lado da estação de inferência. Os comandos de janela abaixo
são ajustados para esse cenário; adapte se o seu for diferente.

### Chrome em modo app no monitor secundário

```bash
chrome --app="http://localhost:5150" --window-position=320,1440 --window-size=1920,480 --force-device-scale-factor=1 --start-fullscreen --user-data-dir="C:\temp\perfil_painel_f11"
```

- `--window-position=X,Y`: coordenada (em pixels) onde o segundo monitor
  começa na disposição geral da tela. Veja em
  **Configurações do Windows → Tela → Disposição de telas**: arraste o
  retângulo do monitor 2 e confira onde ele começa em relação ao monitor 1.
  O valor ativo hoje no `Iniciar-IA-Monitor.bat` (`320,1440`) corresponde à
  disposição em uso registrada em 2026-12-06; alternativas comentadas no
  arquivo (`0,1080` monitor abaixo, `1920,0` monitor à direita) continuam lá.
  - Se o seu monitor principal tiver outra resolução, refaça a conta: o `X`
    ou `Y` é a largura/altura (em pixels) do monitor principal, conforme o
    lado em que o monitor 2 foi posicionado.
- `--force-device-scale-factor=1`: força escala 100%, evitando que o
  Windows DPI escalonamento distorja o tamanho da janela.
- `--user-data-dir`: perfil dedicado para o painel — evita conflitar com a
  sessão normal do Chrome e permite que a janela do app rode em paralelo.

### Inicialização automática

Coloque um atalho de `Iniciar-IA-Monitor.bat` na pasta de Inicialização do
Windows (`shell:startup`) para subir junto com o PC.

## Estrutura do projeto

```
ia-monitor/
├── server.py               # backend Flask: polling GPU + detecção Strata/llama.cpp
├── requirements.txt
├── LICENSE                 # MIT
├── Iniciar-IA-Monitor.bat  # sobe o server e abre o Chrome no monitor secundário
├── static/
│   └── index.html          # dashboard (frontend, tema dark/light)
├── tests/
│   ├── test_server.py      # testes unitários (python -m unittest tests.test_server -v)
│   └── mock_llama.py       # mock do llama.cpp para teste manual da UI
└── README.md
```

## Personalização rápida

- **Intervalo de atualização**: `POLL_INTERVAL_SECONDS` em `server.py` e
  `POLL_MS` em `index.html` (mantenha os dois em sincronia).
- **Portas dos backends**: `STRATA_SERVER_URL` / `LLAMA_SERVER_URL` em
  `server.py` (ou env vars `IA_MONITOR_STRATA_URL` / `IA_MONITOR_LLAMA_URL`).
- **Cores/tema**: variáveis CSS no topo de `index.html`
  (`:root { ... }` para dark, `[data-theme="light"] { ... }` para light).
- **Métricas adicionais do nvidia-smi**: adicione ao parâmetro
  `--query-gpu` em `poll_gpu()` — veja a lista completa com
  `nvidia-smi --help-query-gpu`.
- **Testes**: `python -m unittest tests.test_server -v` (a partir da raiz
  do repo).
