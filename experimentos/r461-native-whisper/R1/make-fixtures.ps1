# Generate authored SAPI fixture only; run inside isolated round folder (Windows).
$ErrorActionPreference='Stop'
$d=$PSScriptRoot
$spec=Get-Content -Raw -LiteralPath (Join-Path $d 'PREREG.json')|ConvertFrom-Json
$dir=Join-Path $d 'fixtures'
if (Test-Path -LiteralPath $dir) { throw 'fixtures directory already exists; preserve prior evidence' }
New-Item -ItemType Directory -Path $dir|Out-Null
$v=New-Object -ComObject SAPI.SpVoice
$voices=$v.GetVoices()
foreach($x in $spec.fixtures){
  $name=if($x.lang -eq 'pt'){'Microsoft Maria Desktop'}else{'Microsoft Zira Desktop'}
  $match=$null
  for($i=0;$i -lt $voices.Count;$i++){if($voices.Item($i).GetDescription().StartsWith($name)){$match=$voices.Item($i);break}}
  if($null -eq $match){throw "Expected neutral system voice unavailable: $name"}
  $v.Voice=$match;$v.Rate=[int]$x.rate
  $f=New-Object -ComObject SAPI.SpFileStream
  $f.Open((Join-Path $dir ($x.id+'.wav')),3,$false)
  try {$v.AudioOutputStream=$f;$null=$v.Speak($x.text)} finally {$f.Close()}
}
