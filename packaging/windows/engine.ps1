# Transformer 版：kā 小狼毫的 rime.dll 換做有整句重排的版本（由 phah-taibun.iss 以系統管理員執行）。
#   engine.ps1 -Install  <安裝包的 engine 資料夾>
#   engine.ps1 -Restore  <安裝包的 engine 資料夾>   解除安裝：換轉原本的 rime.dll
# 小狼毫家己的 get-rime.ps1 -use weasel 就是按呢換 rime.dll。
# 原本的那份備份做 rime.dll.phah-backup；rime.dll.phah 記換入的那份的 SHA-256，
# 小狼毫若家己更新了 rime.dll（SHA 對袂著）就莫閣動伊。
param(
    [Parameter(Mandatory = $true)][ValidateSet("Install", "Restore")][string]$Mode,
    [Parameter(Mandatory = $true)][string]$EngineDir
)
$ErrorActionPreference = "Stop"
# 視窗隱藏：過程記佇 engine.log（裝袂起來的時看這）
Start-Transcript -Path (Join-Path $EngineDir "engine.log") -Append -Force | Out-Null
$backup = "rime.dll.phah-backup"
$marker = "rime.dll.phah"
# 毋用 Get-FileHash：對 PowerShell 7 開出的 5.1 會繼承伊的 PSModulePath，彼个指令會揣無
function Get-Sha256([string]$Path) {
    $stream = [System.IO.File]::OpenRead($Path)
    try { return [BitConverter]::ToString([System.Security.Cryptography.SHA256]::Create().ComputeHash($stream)).Replace("-", "") }
    finally { $stream.Dispose() }
}
$server = $null
$dll = $null

# 小狼毫的位置看登錄（NSIS 寫佇 32 位元檢視）：這支可能是 32 位元 PowerShell 咧跑，
# 靠 $env:ProgramFiles 會揣毋著裝佇 C:\Program Files 的小狼毫
$hklm = [Microsoft.Win32.RegistryKey]::OpenBaseKey("LocalMachine", "Registry32")
$key = $hklm.OpenSubKey("SOFTWARE\Rime\Weasel")
$root = if ($key) { [string]$key.GetValue("WeaselRoot") } else { "" }
if ($root -and (Test-Path (Join-Path $root "WeaselServer.exe")) -and (Test-Path (Join-Path $root "rime.dll"))) {
    $server = Join-Path $root "WeaselServer.exe"
    $dll = Join-Path $root "rime.dll"
}
if (-not $dll) { Write-Host "engine: 找不到小狼毫的 rime.dll，改裝基本版"; exit 0 }

# 放開 rime.dll：小狼毫安裝程式拄裝好的部署程式、WeaselServer 攏會共伊載咧。
# 先好禮仔叫 server 結束、等部署程式做完（上濟 2 分鐘），猶佇咧的才停掉。
function Stop-Weasel {
    (Start-Process $server "/quit" -PassThru -ErrorAction SilentlyContinue).WaitForExit(30000) | Out-Null
    Get-Process WeaselDeployer -ErrorAction SilentlyContinue | ForEach-Object { $_.WaitForExit(120000) | Out-Null }
    Get-Process WeaselDeployer, WeaselServer -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}

# 載入中的 DLL 袂使崁掉，毋過會使改名：舊檔改名徙開，新檔囥入原名。佔咧的程序重開了後就用新的。
function Copy-Dll([string]$From, [string]$To) {
    Stop-Weasel
    $aside = "$To.phah-old-$PID"
    Remove-Item "$To.phah-old-*" -Force -ErrorAction SilentlyContinue
    try { Copy-Item $From $To -Force; return }
    catch {
        Write-Host "engine: rime.dll 予別个程序佔咧：$((& tasklist.exe /m rime.dll /nh 2>$null) -join ' / ')"
        Move-Item $To $aside -Force
        try { Copy-Item $From $To -Force }
        catch { Move-Item $aside $To -Force; throw }
    }
}

if ($Mode -eq "Restore") {
    $old = "$dll.phah-backup"
    if ((Test-Path "$dll.phah") -and (Test-Path $old)) {
        $recorded = (Get-Content "$dll.phah" -Raw).Trim()
        if ((Get-Sha256 $dll) -eq $recorded) {
            Copy-Dll $old $dll
            Write-Host "engine: 已換轉小狼毫原本的 rime.dll"
        }
        Remove-Item "$dll.phah", $old -ErrorAction SilentlyContinue
    }
    exit 0
}

# 只出 x64 的 rime.dll；Win32／ARM64 小狼毫改裝基本版
function Get-PeMachine([string]$Path) {
    $fs = [System.IO.File]::OpenRead($Path)
    try {
        $br = New-Object System.IO.BinaryReader $fs
        $fs.Position = 0x3C
        $pe = $br.ReadInt32()
        $fs.Position = $pe + 4
        return $br.ReadUInt16()
    } finally { $fs.Dispose() }
}
# 引擎佮小狼毫 0.18 內附的 librime 仝版（1.18.0）：別版的小狼毫莫換
if ((Split-Path (Split-Path $dll) -Leaf) -notlike "weasel-0.18*") { Write-Host "engine: 干焦支援小狼毫 0.18，改裝基本版"; exit 0 }
if ((Get-PeMachine $dll) -ne 0x8664) { Write-Host "engine: 這个小狼毫毋是 x64，改裝基本版"; exit 0 }

$new = Join-Path $EngineDir "rime.dll"
$hash = (Get-Sha256 $new)
if ((Test-Path "$dll.phah") -and ((Get-Content "$dll.phah" -Raw).Trim() -eq $hash) -and
    ((Get-Sha256 $dll) -eq $hash)) { exit 0 }  # 早就換好矣

# 備份小狼毫原本的 rime.dll。有記錄閣佮現此時仝款＝現此時這份是阮頂擺換入的，備份袂使崁掉；
# 無仝（小狼毫家己更新過）就備份新的這份
if (-not (Test-Path "$dll.phah") -or (Get-Content "$dll.phah" -Raw).Trim() -ne (Get-Sha256 $dll)) {
    Copy-Item $dll "$dll.phah-backup" -Force
}
try {
    Copy-Dll $new $dll
} catch {
    Write-Host "engine: rime.dll 換無成功（$($_.Exception.Message)），改裝基本版"
    if (-not (Test-Path "$dll.phah")) { Remove-Item "$dll.phah-backup" -ErrorAction SilentlyContinue }
    exit 0
}
[System.IO.File]::WriteAllText("$dll.phah", $hash)
Write-Host "engine: 已換入整句重排的 rime.dll"
exit 0
