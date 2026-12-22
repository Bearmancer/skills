[void](New-Item -ItemType Directory "$HOME\.agents\skills" -Force); Copy-Item "$PSScriptRoot\..\skills\ps-wizard" "$HOME\.agents\skills\ps-wizard" -Recurse
& "$PSScriptRoot\..\skills\ps-wizard\scripts\test-launch.ps1"
"inner exit $LASTEXITCODE"
