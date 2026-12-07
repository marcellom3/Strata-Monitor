# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e versionamento [SemVer](https://semver.org/lang/pt-BR/).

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
- Ao iniciar, o app sempre abre no tema Escuro (padrão); a troca de tema vale para a sessão atual.
