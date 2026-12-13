$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $project
try {
    $containerCapture = docker compose exec -T gateway sh /lab/capture-modbus.sh
    if ($LASTEXITCODE -or $containerCapture -cnotmatch '^/logs/modbus-[a-zA-Z0-9]{6}\.pcap$') {
        throw 'Modbus capture failed. Check that the lab and HMI are running.'
    }
    try {
        New-Item -ItemType Directory -Path artifacts -Force | Out-Null
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
        $capture = Join-Path $project ('artifacts/modbus-lab-{0}-{1}' -f $stamp, (Split-Path -Leaf $containerCapture))
        docker compose cp "gateway:$containerCapture" "$capture"
        if ($LASTEXITCODE) { throw 'Failed to copy the capture from the gateway.' }
        Get-Item -LiteralPath $capture
    } finally {
        docker compose exec -T gateway rm -f -- $containerCapture
    }
} finally {
    Pop-Location
}
