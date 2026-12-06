# Compila o IA-Monitor em dist\IA-Monitor\ (pasta fixa, sem versão; requer .NET 8 SDK).
# O "Iniciar com Windows" é feito pelo próprio app (clique direito no ícone da bandeja).
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$proj = Join-Path $root "src\IAMonitor\IAMonitor.csproj"
[xml]$x = Get-Content $proj
$ver = @($x.Project.PropertyGroup.Version)[0]
$out = Join-Path $root "dist\IA-Monitor"   # pasta fixa (sem versão): o autostart aponta para ela
if (Get-Process IA-Monitor -ErrorAction SilentlyContinue) {
    Write-Host "O IA-Monitor está aberto. Feche-o (ícone da bandeja > Sair) e rode de novo." -ForegroundColor Yellow
    exit 1
}
& (Join-Path $PSScriptRoot "gerar-icone.ps1")   # assets\icons\iamonitor.png -> src\IAMonitor\iamonitor.ico
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
dotnet publish $proj -c Release -o $out
if ($LASTEXITCODE -ne 0) { Write-Host "Falha na compilação." -ForegroundColor Red; exit $LASTEXITCODE }
Write-Host "`nIA-Monitor v$ver compilado em: $out" -ForegroundColor Green
Write-Host "Abra o IA-Monitor.exe e ative 'Iniciar com Windows' no menu da bandeja"
Write-Host "para iniciá-lo junto com o Windows."