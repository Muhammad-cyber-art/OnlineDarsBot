param(
    [ValidateSet('enable','disable','status')][string]$Action='enable',
    [int]$InterfaceIndex=0
)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$state=Join-Path $root '.local\hotspot-firewall.json'
$program=(Resolve-Path -LiteralPath (Join-Path $root '.local\tools\livekit-server.exe')).Path
$names=@('OnlineDars-Hotspot-UDP','OnlineDars-Hotspot-TCP')
$group='OnlineDars Local Hotspot'
function Write-State($data) {
    $data|ConvertTo-Json -Depth 4|Set-Content -Encoding UTF8 -LiteralPath $state
}
try {
    if ($Action -ne 'status') {
        $admin=([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
        if (-not $admin) {throw 'Run setup-hotspot-firewall.cmd and approve the Windows administrator prompt.'}
    }
    foreach ($name in $names) {
        $existing=Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue
        if ($existing -and $existing.Group -ne $group) {throw 'A rule with this name belongs to another configuration; it was not changed.'}
    }
    if ($Action -eq 'disable') {
        foreach ($name in $names) {Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue|Remove-NetFirewallRule}
        Write-State @{status='disabled'}
        Write-Host 'Only OnlineDars hotspot firewall rules removed.'
        exit 0
    }
    $physical=@(Get-NetAdapter -Physical|Where-Object Status -eq 'Up'|Select-Object -ExpandProperty ifIndex)
    $configs=@(Get-NetIPConfiguration|Where-Object {$_.InterfaceIndex -in $physical -and $_.IPv4DefaultGateway -and ($InterfaceIndex -eq 0 -or $_.InterfaceIndex -eq $InterfaceIndex)})
    if ($configs.Count -ne 1) {throw 'Select one connected hotspot interface with -InterfaceIndex; no firewall changes were made.'}
    $config=$configs[0]
    $address=@($config.IPv4Address|Where-Object {$_.IPAddress -notlike '169.254.*'})[0].IPAddress
    if (-not $address) {throw 'No hotspot IPv4 address was found.'}
    if ($Action -eq 'enable') {
        foreach ($name in $names) {Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue|Remove-NetFirewallRule}
        New-NetFirewallRule -Name $names[0] -DisplayName 'OnlineDars hotspot media UDP' -Group $group -Direction Inbound -Action Allow -Protocol UDP -LocalPort 7882 -Program $program -RemoteAddress LocalSubnet -LocalAddress $address -InterfaceAlias $config.InterfaceAlias -Profile Any -EdgeTraversalPolicy Block | Out-Null
        New-NetFirewallRule -Name $names[1] -DisplayName 'OnlineDars hotspot media TCP' -Group $group -Direction Inbound -Action Allow -Protocol TCP -LocalPort 7881 -Program $program -RemoteAddress LocalSubnet -LocalAddress $address -InterfaceAlias $config.InterfaceAlias -Profile Any -EdgeTraversalPolicy Block | Out-Null
    }
    $rules=@(Get-NetFirewallRule -Name $names -ErrorAction SilentlyContinue|Where-Object Enabled -eq 'True')
    $ready=$rules.Count -eq 2
    if ($ready) {
        foreach ($rule in $rules) {
            $appFilter=$rule|Get-NetFirewallApplicationFilter
            $addressFilter=$rule|Get-NetFirewallAddressFilter
            $interfaceFilter=$rule|Get-NetFirewallInterfaceFilter
            if ($appFilter.Program -ne $program -or $address -notin $addressFilter.LocalAddress -or $config.InterfaceAlias -notin $interfaceFilter.InterfaceAlias) {$ready=$false}
        }
    }
    $status=if ($ready) {'ready'} else {'setup-required'}
    Write-State @{status=$status;address=$address;interface=$config.InterfaceAlias;ports=@('7882/UDP','7881/TCP');remote='LocalSubnet'}
    Write-Host "Hotspot firewall: $status; LAN address: $address"
} catch {
    Write-State @{status='error';detail=$_.Exception.Message}
    Write-Error $_.Exception.Message
    exit 1
}
