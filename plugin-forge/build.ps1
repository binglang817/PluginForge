$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

Write-Host "== PluginForge 打包（onedir 目录版）==" -ForegroundColor Cyan
python -c "import PySide6, numpy, soundfile, imageio_ffmpeg, mutagen, Crypto, PyInstaller; from PySide6.QtWebEngineWidgets import QWebEngineView; from PySide6.QtWebChannel import QWebChannel" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "缺少依赖，请先运行：python -m pip install -r requirements.txt" -ForegroundColor Yellow
    exit 1
}
if (-not (Test-Path -LiteralPath "web\index.html")) {
    Write-Host "缺少 web\index.html。请先构建 zui 前端：" -ForegroundColor Yellow
    Write-Host "  cd zui_frontend; npm install; npm run build" -ForegroundColor Yellow
    exit 1
}

Get-ChildItem -Path . -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue build, dist

python -m PyInstaller --noconfirm --clean PluginForge.spec
if ($LASTEXITCODE -ne 0) {
    Write-Host "打包失败，请查看上方日志。" -ForegroundColor Red
    exit $LASTEXITCODE
}

$release = Join-Path "dist" "PluginForge"
if (-not (Test-Path -LiteralPath (Join-Path $release "PluginForge.exe"))) {
    Write-Host "打包结果缺少 dist\PluginForge\PluginForge.exe" -ForegroundColor Red
    exit 1
}

Copy-Item -LiteralPath README.md -Destination (Join-Path $release "README.md") -Force
New-Item -ItemType Directory -Force -Path (Join-Path $release "docs") | Out-Null
Copy-Item -LiteralPath "docs\插件开发指南.md" -Destination (Join-Path $release "docs\") -Force
Copy-Item -LiteralPath "docs\Bili23-安全审查.md" -Destination (Join-Path $release "docs\") -Force
Copy-Item -LiteralPath "docs\screenshots" -Destination (Join-Path $release "docs\") -Recurse -Force
Copy-Item -LiteralPath "examples" -Destination (Join-Path $release "examples") -Recurse -Force

$total = (Get-ChildItem -LiteralPath $release -Recurse -File | Measure-Object Length -Sum).Sum
Write-Host ("发布目录：{0}（{1:N1} MB，{2} 个文件）" -f $release, ($total / 1MB), (Get-ChildItem -LiteralPath $release -Recurse -File).Count) -ForegroundColor Green
Write-Host "完成：dist\PluginForge\PluginForge.exe" -ForegroundColor Green
