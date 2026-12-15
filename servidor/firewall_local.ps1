# Regla de firewall para jugar en LOCAL sin que el juego hable con la web del servidor original.
#
#   powershell -ExecutionPolicy Bypass -File servidor\firewall_local.ps1 activar
#   powershell -ExecutionPolicy Bypass -File servidor\firewall_local.ps1 desactivar   (antes de jugar ONLINE)
#   powershell -ExecutionPolicy Bypass -File servidor\firewall_local.ps1 estado
#
# Bloquea solo a Wolfteam.bin, solo los puertos web (80/443) de la IP del servidor original: ahi manda el
# d3d9.dll del Veterano los latidos y avisos de su antitrampas (/api/ac/cliente). Los puertos del juego
# (39701-39704) no se tocan. La IP de la web y la de los servidores del juego es la misma (149.34.50.94),
# por eso no se puede bloquear la IP entera sin romper el juego.
# Para jugar online, desactivala: el servidor original puede necesitar esos latidos.
param([ValidateSet('activar', 'desactivar', 'estado')][string]$Accion = 'estado',
      [string]$Juego = $(if ($env:WV_JUEGO) { $env:WV_JUEGO } else { Join-Path $env:USERPROFILE 'Desktop\wolfteam veterano\WolfVeterano' }))
$Nombre = 'WolfTeam local: sin web del servidor original'
$Ip = '149.34.50.94'
$esAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($Accion -ne 'estado' -and -not $esAdmin) {
    Start-Process powershell.exe -Verb RunAs -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", $Accion, '-Juego', "`"$Juego`"")
    return
}
$regla = Get-NetFirewallRule -DisplayName $Nombre -ErrorAction SilentlyContinue
switch ($Accion) {
    'activar' {
        if (-not $regla) {
            New-NetFirewallRule -DisplayName $Nombre -Direction Outbound -Action Block -Protocol TCP `
                -Program (Join-Path $Juego 'Wolfteam.bin') -RemoteAddress $Ip -RemotePort 80, 443 | Out-Null
        } else { Enable-NetFirewallRule -DisplayName $Nombre }
        'Regla ACTIVA: el juego no puede llegar a la web del servidor original.'
    }
    'desactivar' {
        if ($regla) { Disable-NetFirewallRule -DisplayName $Nombre }
        'Regla DESACTIVADA (para jugar online).'
    }
    'estado' {
        if (-not $regla) { 'No existe la regla.' } else { "Regla: $(if ($regla.Enabled -eq 'True') { 'ACTIVA' } else { 'desactivada' })" }
    }
}
