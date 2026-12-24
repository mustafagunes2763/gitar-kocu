# Gitar Kocu guncelleme: bu klasordeki yeni dosyalari kurulu uygulamanin uzerine kopyalar.
# Sarkilar, kayitlar, ayarlar ve puan gecmisi pakette yoktur, bu yuzden dokunulmaz.
$ErrorActionPreference = 'Stop'
$kaynak = (Resolve-Path $PSScriptRoot).Path

function Kurulu($yol) {
    if (-not $yol) { return $false }
    try { return (Test-Path (Join-Path $yol 'app.py')) -and (Test-Path (Join-Path $yol '.venv')) } catch { return $false }
}

Write-Host ''
Write-Host '=========================================='
Write-Host '   GITAR KOCU - GUNCELLEME'
Write-Host '=========================================='
Write-Host ''

if (Kurulu $kaynak) {
    Write-Host 'Bu klasor zaten kurulu uygulamanin klasoru: dosyalar guncel.' -ForegroundColor Green
    Write-Host 'Masaustundeki Gitar Kocu simgesiyle acabilirsin.'
    exit 0
}

# 1) Kurulu klasoru bul: once masaustu kisayolundan, olmazsa bilinen yerlerden
$adaylar = @()
try {
    $masa = [Environment]::GetFolderPath('Desktop')
    $kabuk = New-Object -ComObject WScript.Shell
    foreach ($k in Get-ChildItem -LiteralPath $masa -Filter 'Gitar Ko*.lnk') {
        $adaylar += $kabuk.CreateShortcut($k.FullName).WorkingDirectory
    }
} catch { }
$indir = Join-Path $HOME 'Downloads'
$adaylar += (Join-Path $indir 'GitarKocu\GitarKocu'), (Join-Path $indir 'GitarKocu'), 'C:\GitarKocu', 'C:\GitarKocu\GitarKocu'
$hedef = $null
foreach ($a in $adaylar) { if (Kurulu $a) { $hedef = (Resolve-Path $a).Path; break } }

if (-not $hedef) {
    Write-Host 'Kurulu Gitar Kocu bulunamadi.' -ForegroundColor Yellow
    Write-Host 'Ilk kurulumsa bu klasordeki kur.bat dosyasina cift tikla.'
    exit 1
}
Write-Host "Kurulu uygulama: $hedef"

# 2) Uygulama aciksa kapatilmasini iste
$acik = { @(Get-Process -Name pythonw, python -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($hedef, [StringComparison]::OrdinalIgnoreCase) }) }
while ((& $acik).Count -gt 0) {
    Write-Host ''
    Write-Host 'Gitar Kocu su an acik. Kapat, sonra Enter tusuna bas.' -ForegroundColor Yellow
    [void](Read-Host)
}

# 3) Kopyala
Get-ChildItem -LiteralPath $kaynak -Force | Where-Object { $_.Name -notin @('.venv', 'sarkilar', 'kayitlar', 'kabinler', 'onceki_surum', 'ayarlar.json', 'istatistik.json') } |
    ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $hedef -Recurse -Force }
Write-Host 'Yeni dosyalar kopyalandi. Sarkilarina ve ayarlarina dokunulmadi.'

# 4) Kisa kontrol
Write-Host ''
Write-Host 'Kontrol ediliyor (yaklasik 1 dakika)...'
$py = Join-Path $hedef '.venv\Scripts\python.exe'
if (Test-Path $py) {
    & $py (Join-Path $hedef 'testler\test_hatalar.py')
    if ($LASTEXITCODE -ne 0) {
        Write-Host ''
        Write-Host 'Guncelleme kopyalandi ama bir kontrol basarisiz oldu.' -ForegroundColor Yellow
        Write-Host 'Bu pencerenin ekran goruntusunu Claude''a gonder.'
        exit 1
    }
}
Write-Host ''
Write-Host '=========================================='
Write-Host '   GUNCELLEME TAMAM' -ForegroundColor Green
Write-Host '   Masaustundeki Gitar Kocu simgesiyle ac.'
Write-Host '=========================================='
exit 0
