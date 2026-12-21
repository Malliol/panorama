param([string]$Destination = (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Panorama-Desktop'),[switch]$Run,[switch]$Test)
$ErrorActionPreference='Stop'
if(Test-Path -LiteralPath $Destination){throw "Folder already exists. Choose another -Destination: $Destination"}
$zip=Join-Path $env:TEMP ("Panorama-"+[guid]::NewGuid()+".zip")
try {
 Invoke-WebRequest -UseBasicParsing -Uri 'https://codeload.github.com/Malliol/panorama/zip/refs/heads/desktop' -OutFile $zip
 Expand-Archive -LiteralPath $zip -DestinationPath $Destination
} finally {if(Test-Path -LiteralPath $zip){Remove-Item -LiteralPath $zip}}
$root=Join-Path $Destination 'panorama-desktop'
if(!(Test-Path "$root\main.py")){throw 'Missing main.py'}
Write-Host "Files: $root"
if($Run -or $Test){
 Push-Location $root
 try {
  if(Get-Command py -ErrorAction SilentlyContinue){py -3.12 -m venv .venv}else{python -m venv .venv}
  if($LASTEXITCODE){throw 'Install Python 3.12 with Tcl/Tk'}
  $exe='.venv\Scripts\python.exe'
  & $exe -m pip install -r requirements.txt
  if($LASTEXITCODE){throw 'Dependency installation failed'}
  if($Test){& $exe -m pytest -v --cov=src;if($LASTEXITCODE){throw 'Tests failed'}}
  if($Run){& $exe main.py}
 } finally {Pop-Location}
}
