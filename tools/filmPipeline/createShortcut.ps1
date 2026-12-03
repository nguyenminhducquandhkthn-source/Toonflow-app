# Tạo lối tắt RocesFilm (có biểu tượng) trên Desktop, mở app không hiện cửa sổ dòng lệnh.
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pyw = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
if (-not $pyw) { $pyw = (Get-Command python).Source -replace 'python\.exe$', 'pythonw.exe' }
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'RocesFilm.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = $pyw
$s.Arguments = '"' + (Join-Path $dir 'app.py') + '"'
$s.WorkingDirectory = $dir
$s.IconLocation = (Join-Path $dir 'web\rocesFilm.ico')
$s.Description = 'RocesFilm - tu dong lam phim AI'
$s.Save()
Write-Host "Da tao loi tat: $lnk"
