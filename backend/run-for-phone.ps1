# Start the backend so the Android app on a phone can reach it.
#   powershell -ExecutionPolicy Bypass -File backend\run-for-phone.ps1
# Binds to every network interface (0.0.0.0), not just this laptop. Allow Python
# through Windows Firewall on "Private networks" when Windows asks.
Set-Location $PSScriptRoot
$ips = Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -match '^(192\.168|10\.|172\.)' -and $_.IPAddress -ne '192.168.56.1' } | Select-Object -ExpandProperty IPAddress
Write-Host "In the app: Settings > Server address > one of:" ($ips -join ', ')
.\.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
