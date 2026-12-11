# Owner 07/12 "ACL sur sandbox/moltbook" : le texte tiers Moltbook (Ring 3), les brouillons et l'etat ne sont
# lisibles que par SYSTEM, Administrateurs (hub et boucles tournent avec ce jeton : proprietaire des fichiers qu'ils
# creent, mesure 07/12) et l'owner. Les comptes bac a sable (LaForgeSbx*) et les agents ne lisent plus le brut.
# Un fichier CREE par un compte bac a sable en reste proprietaire, donc peut se rendre des droits : il est reecrit
# (contenu identique) pour changer de proprietaire. Reversible : -Annuler (heritage retabli).
#   -Voir     : montre l'ACL actuelle et les fichiers a re-posseder, ne change rien
#   (aucun)   : applique
#   -Annuler  : icacls /reset /T (retour a l'heritage du dossier parent)
param([switch]$Voir, [switch]$Annuler)
$ErrorActionPreference = 'Stop'
$d = (Resolve-Path (Join-Path $PSScriptRoot '..\sandbox\moltbook')).Path
$sbx = Get-ChildItem $d -Recurse -File | Where-Object { (Get-Acl $_.FullName).Owner -match 'LaForgeSbx' }
"dossier : $d"
"fichiers possedes par un compte bac a sable : $($sbx.Count)"
if ($Voir) { icacls $d; $sbx | ForEach-Object { "  " + $_.FullName.Substring($d.Length) }; return }
if ($Annuler) { icacls $d /reset /T /C; "ANNULE : heritage retabli"; return }
foreach ($f in $sbx) {
    $octets = [System.IO.File]::ReadAllBytes($f.FullName)
    Remove-Item -LiteralPath $f.FullName -Force
    [System.IO.File]::WriteAllBytes($f.FullName, $octets)   # nouveau proprietaire = qui lance ce script
}
icacls $d /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' "${env:USERNAME}:(OI)(CI)F" /C | Out-Null
icacls $d /inheritance:r /C | Out-Null
$reste = Get-ChildItem $d -Recurse -File | Where-Object { (Get-Acl $_.FullName).Owner -match 'LaForgeSbx' }
icacls $d
"re-possedes : $($sbx.Count) ; encore possedes par un bac a sable : $($reste.Count)"
if ($reste.Count -eq 0) { "MOLTBOOK_ACL_OK" } else { "MOLTBOOK_ACL_INCOMPLET" }
