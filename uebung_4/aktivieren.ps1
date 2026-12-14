# Im PowerShell-Terminal ausfuehren: . .\aktivieren.ps1
$env:KUBECONFIG = Join-Path $PSScriptRoot '.local\kubeconfig'
$env:KIND_EXPERIMENTAL_PROVIDER = 'docker'
if (-not (Test-Path -LiteralPath $env:KUBECONFIG)) {
    throw 'Die lokale Kubeconfig fehlt. Der Cluster muss zuerst eingerichtet werden.'
}
$kindInstallation = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages\Kubernetes.kind_Microsoft.Winget.Source_8wekyb3d8bbwe'
if (Test-Path -LiteralPath (Join-Path $kindInstallation 'kind.exe')) {
    if (($env:PATH -split ';') -notcontains $kindInstallation) {
        $env:PATH = "$kindInstallation;$env:PATH"
    }
}
kubectl config use-context kind-cnai
if ($LASTEXITCODE -ne 0) { throw 'Der Kontext kind-cnai fehlt.' }
kubectl config set-context kind-cnai --namespace=campus
Write-Host 'Uebung 4 aktiviert: Cluster cnai, Namespace campus.'
