<#
.SYNOPSIS
    一键创建并初始化 dsh-latex-studio 伴生工作台所需的 Python 虚拟环境（.venv）。
.DESCRIPTION
    自动完成：
    1. 在仓库根目录创建 .venv 虚拟环境；
    2. 安装 workbench/requirements.txt 中的依赖（FastAPI、Uvicorn、pytest）；
    3. 检测本机 Node.js、MiKTeX (pdflatex / xelatex) 与 DeepSeek Harness (dsh) 可用性；
    4. 打印一键启动工作台与运行全套测试的命令。
.EXAMPLE
    pwsh -NoProfile -ExecutionPolicy Bypass -File .\workbench\setup_venv.ps1
#>

$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$venvDir  = Join-Path $repoRoot '.venv'
$reqFile  = Join-Path $PSScriptRoot 'requirements.txt'

Write-Host "==> 仓库根目录：$repoRoot" -ForegroundColor Cyan

# 1. 检测 Python 3
$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pyCmd) {
    throw "未检测到 python 命令，请先安装 Python 3.10+ 并加入 PATH。"
}
$pyVer = & python --version 2>&1
Write-Host "    Python 版本：$pyVer" -ForegroundColor Green

# 2. 创建虚拟环境
if (-not (Test-Path (Join-Path $venvDir 'Scripts\python.exe'))) {
    Write-Host "==> 正在创建虚拟环境：$venvDir" -ForegroundColor Cyan
    & python -m venv $venvDir
    if ($LASTEXITCODE -ne 0) { throw "创建 .venv 失败。" }
} else {
    Write-Host "==> 检测到已有虚拟环境：$venvDir（复用）" -ForegroundColor Yellow
}

$venvPy = Join-Path $venvDir 'Scripts\python.exe'

# 3. 安装依赖
Write-Host "==> 正在安装依赖：$reqFile" -ForegroundColor Cyan
& $venvPy -m pip install --upgrade pip --quiet
& $venvPy -m pip install -r $reqFile
if ($LASTEXITCODE -ne 0) { throw "pip 安装依赖失败，请检查网络连接或镜像源。" }

# 4. 检测本机配套工具链（非阻断，缺失仅给出提示）
Write-Host "`n==> 正在检查本机配套工具链..." -ForegroundColor Cyan
foreach ($tool in @('node', 'pdflatex', 'xelatex', 'pdftoppm', 'dsh')) {
    $found = Get-Command $tool -ErrorAction SilentlyContinue
    if ($found) {
        Write-Host ("    [OK]   {0,-10} -> {1}" -f $tool, $found.Source) -ForegroundColor Green
    } else {
        Write-Host ("    [MISS] {0,-10} -> 未在 PATH 中找到（若仅离线演示可忽略 dsh）" -f $tool) -ForegroundColor Yellow
    }
}

Write-Host "`n==> 初始化完成！常用命令：" -ForegroundColor Cyan
Write-Host "    1) 激活虚拟环境：   .\.venv\Scripts\Activate.ps1"
Write-Host "    2) 启动伴生工作台： .\.venv\Scripts\python.exe workbench\app.py"
Write-Host "       浏览器打开：     http://127.0.0.1:8765"
Write-Host "    3) 运行 Python 单测：.\.venv\Scripts\python.exe -m pytest workbench\tests -v"
Write-Host "    4) 运行插件内核测试：npm test"
