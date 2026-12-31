$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]|Out-Null
[Windows.Storage.Streams.DataWriter,Windows.Storage.Streams,ContentType=WindowsRuntime]|Out-Null
[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]|Out-Null
[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]|Out-Null
[Windows.Media.Ocr.OcrEngine,Windows.Media.Ocr,ContentType=WindowsRuntime]|Out-Null
[Windows.Media.Ocr.OcrResult,Windows.Media.Ocr,ContentType=WindowsRuntime]|Out-Null
$method=[System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object {$_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Length -eq 1 -and $_.GetGenericArguments().Length -eq 1}|Select-Object -First 1
function Wait-Result($operation,[type]$type) {
 $task=$method.MakeGenericMethod($type).Invoke($null,@($operation));$task.Wait();$task.Result
}
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if(!$engine){throw 'Windows OCR is unavailable'}
[Console]::OutputEncoding=New-Object Text.UTF8Encoding($false)
[Console]::WriteLine('{"ready":true}');[Console]::Out.Flush()
while($null -ne ($line=[Console]::ReadLine())){
 if($line -eq 'quit'){break}
 $stream=$writer=$bitmap=$null
 try{
  $cx=$cy=$null;$board=$false
  if($line.StartsWith("board|")){$board=$true;$line=$line.Substring(6)}
  if($line -match '^([0-9]+),([0-9]+)\|(.+)$'){$cx=[double]$Matches[1];$cy=[double]$Matches[2];$line=$Matches[3]}
  $bytes=[Convert]::FromBase64String($line)
  $stream=New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
  $writer=New-Object Windows.Storage.Streams.DataWriter($stream)
  $writer.WriteBytes($bytes)
  $null=Wait-Result ($writer.StoreAsync()) ([uint32])
  $null=$writer.DetachStream()
  $stream.Seek(0)
  $decoder=Wait-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $bitmap=Wait-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $result=Wait-Result ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
  $lines=@($result.Lines|ForEach-Object {$_.Text})
  $near=@();$boxes=@()
  if($board){foreach($ol in $result.Lines){foreach($word in $ol.Words){$r=$word.BoundingRect;$boxes+=@{text=$word.Text;x=$r.X;y=$r.Y;w=$r.Width;h=$r.Height}}}}
  if($null -ne $cx){
    foreach($ol in $result.Lines){foreach($word in $ol.Words){
      $r=$word.BoundingRect
      if($word.Text -match '[\p{L}\d]' -and $cx -ge ($r.X-120) -and $cx -le ($r.X+$r.Width+120) -and [Math]::Abs($cy-($r.Y+$r.Height/2)) -le 35){
        $near+=@{x=$r.X;y=$r.Y;w=$r.Width;h=$r.Height}
      }
    }}
  }
  [Console]::WriteLine((@{lines=$lines;near=$near;boxes=$boxes}|ConvertTo-Json -Depth 4 -Compress))
 }catch{[Console]::WriteLine((@{error=$_.Exception.Message}|ConvertTo-Json -Compress))}
 finally{
  if($bitmap){$bitmap.Dispose()}
  if($writer){$writer.Dispose()}
  if($stream){$stream.Dispose()}
  [Console]::Out.Flush()
 }
}