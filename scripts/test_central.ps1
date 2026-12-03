$ErrorActionPreference = "Stop"
$base = "http://127.0.0.1:8765"
Invoke-RestMethod "$base/health"
Invoke-RestMethod "$base/api/v1/sources" | Format-Table
Invoke-RestMethod "$base/api/v1/status" | ConvertTo-Json -Depth 6
