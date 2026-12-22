Set-Location $env:RUNNER_TEMP
$b = 'C:\Program Files\Git\bin\bash.exe'
'printf "[%s]" "$1"; echo' | Set-Content e.sh
foreach ($s in "it's", 'say "hi"', '$HOME', 'a\b', "it's `"x`"", '*.txt', '/c/x', '//c') { & $b e.sh $s }
(Get-Command bash -All).Source
& $b -c 'echo "$1"' _ "it's"
