# Static fixture references are valid only for rendering. No cluster modifications.
param([string]$Helm='helm', [string]$Kubeconform)
$ErrorActionPreference = 'Stop'
$ref = 'lab.invalid/render-only@sha256:' + ('0' * 64)
Push-Location (Join-Path $PSScriptRoot '..')
try {
    foreach ($case in @('hermes','athena-gpu','athena-cpu-offline')) {
        $app = $case.Split('-')[0]
        $flags = @('-n',$app,'--set-string',"images.api=$ref,images.ui=$ref")
        if ($app -eq 'hermes') { $flags += @('--set-string','producerId=1dc9ad3f-8aa2-4c36-b111-2d83319edfac') }
        if ($app -eq 'athena') { $flags += @('--set-string',"images.browser=$ref") }
        if ($case.EndsWith('offline')) { $flags += @('-f','deploy/helm/athena/values-offline.yaml','-f','deploy/helm/athena/values-cpu.yaml') }
        & $Helm lint --strict "deploy/helm/$app" @flags
        if ($LASTEXITCODE) { throw "Lint $case" }
        $resources = & $Helm template $app "deploy/helm/$app" @flags
        if ($LASTEXITCODE) { throw "Template $case" }
        if ($case.EndsWith('offline') -and ($resources -match 'imagePullPolicy: (?!Never)')) { throw 'Unexpected offline pull policy' }
        if ($Kubeconform) {
            $resources | & $Kubeconform -strict -summary -kubernetes-version 1.36.0
            if ($LASTEXITCODE) { throw "Schema validation $case" }
        }
        Write-Output "$case rendered ($(@($resources -match '^kind: ').Count) resources)"
    }
} finally { Pop-Location }
