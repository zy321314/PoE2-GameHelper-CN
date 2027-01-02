param(
    [Parameter(Mandatory = $true)]
    [string]$GameHelperDir,
    [string]$OutputDir = (Join-Path $PSScriptRoot '..\dist'),
    [string]$PackageVersion = 'local',
    [switch]$RunSimplifier,
    [switch]$CreateZip,
    [string]$LocalCecilDir = '',
    [string]$RestoreConfigFile = '',
    [string]$LocalizationReport = '',
    [switch]$SkipLocalization,
    [string[]]$RemovePaths = @(),
    [string]$StandaloneArchiveDir = '',
    [string]$UpstreamZipPath = '',
    [switch]$SkipGordinUpgrade,
    [string]$GordinSourceDir = '',
    [string[]]$ExtraSrcCache = @(),
    [switch]$SkipExtraPlugins
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$lock = Get-Content (Join-Path $repoRoot 'upstream-sources.json') -Raw | ConvertFrom-Json -AsHashtable -DateKind String
$bundle = $lock.standaloneBundle
$plugins = @($lock.cnPlugins)
if ($PackageVersion -eq 'local') { $PackageVersion = $lock.baseDistribution.trackedVersion }
if ($PackageVersion -ne $bundle.distribution -or $PackageVersion -ne $lock.baseDistribution.trackedVersion) {
    throw 'The base distribution and independent plugin lock must match. Refresh upstream-sources.json first.'
}
if ($UpstreamZipPath -and (Get-FileHash -LiteralPath $UpstreamZipPath).Hash -ne $bundle.baseSHA256) {
    throw 'Unexpected base distribution SHA256'
}
if ($CreateZip -and (!$RunSimplifier -or $SkipLocalization -or $SkipExtraPlugins -or !$UpstreamZipPath)) {
    throw 'Release packages require the verified base, all plugins, and localization.'
}
if (!$RemovePaths) { $RemovePaths = $lock.baseDistribution.remove }
$GameHelperDir = [IO.Path]::GetFullPath($GameHelperDir)
$OutputDir = [IO.Path]::GetFullPath($OutputDir)
$env:PYTHONUTF8 = '1'
$env:DOTNET_CLI_UI_LANGUAGE = 'en'

$pluginAssembly = @{ 'Autopot' = 'AutoPot' }
if ([string]::IsNullOrWhiteSpace($LocalizationReport)) {
    $LocalizationReport = Join-Path $repoRoot 'localization-report.json'
}

if (-not (Test-Path (Join-Path $GameHelperDir 'GameHelper.dll'))) {
    throw "GameHelper.dll not found under $GameHelperDir"
}

if ($RunSimplifier -and -not $SkipGordinUpgrade) {
    $upgradeScript = Join-Path $PSScriptRoot 'upgrade-gordin-core.ps1'
    if (Test-Path -LiteralPath $upgradeScript) {
        $upArgs = @{
            GameHelperDir  = $GameHelperDir
            ProductVersion = $PackageVersion
        }
        if (-not [string]::IsNullOrWhiteSpace($GordinSourceDir)) { $upArgs['GordinSourceDir'] = $GordinSourceDir }
        if (-not [string]::IsNullOrWhiteSpace($RestoreConfigFile)) { $upArgs['RestoreConfigFile'] = $RestoreConfigFile }
        $global:LASTEXITCODE = 0
        & $upgradeScript @upArgs
        if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw "Gordin core upgrade failed (exit $LASTEXITCODE)" }
    }
}

foreach ($relRm in $RemovePaths) {
    if ([string]::IsNullOrWhiteSpace($relRm)) { continue }
    $base = (Resolve-Path -LiteralPath $GameHelperDir).Path.TrimEnd('\')
    $rmFull = [IO.Path]::GetFullPath((Join-Path $base $relRm))
    if (!$rmFull.StartsWith("$base\Plugins\", [StringComparison]::OrdinalIgnoreCase) -or
        $relRm -notmatch '^Plugins[\\/][A-Za-z0-9_-]+$') { throw "Unexpected removal: $relRm" }
    if (Test-Path -LiteralPath $rmFull) {
        Write-Host "Removing deprecated upstream path: $relRm"
        Remove-Item -LiteralPath $rmFull -Recurse -Force
    }
}

New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
$pluginsOut = Join-Path $OutputDir 'Plugins'
New-Item -ItemType Directory -Path $pluginsOut -Force | Out-Null

$extraRestore = @()
if (-not [string]::IsNullOrWhiteSpace($RestoreConfigFile)) {
    $extraRestore += "-p:RestoreConfigFile=$RestoreConfigFile"
}

$managed = Join-Path $OutputDir 'managed'
$stageArgs = @((Join-Path $PSScriptRoot 'managed.py'), $managed)
foreach ($cache in $ExtraSrcCache) { $stageArgs += @('--src-cache', $cache) }
& python @stageArgs
if ($LASTEXITCODE -ne 0) { throw 'Upstream integration into CN projects failed' }

foreach ($p in $plugins) {
    $csproj = Join-Path $managed "$p\$p.csproj"
    Write-Host "=== Building plugin: $p ==="
    & dotnet build $csproj -c Release "-p:GameHelperDir=$GameHelperDir" "-p:DeployToGameHelper=false" @extraRestore --nologo
    if ($LASTEXITCODE -ne 0) {
        throw "Build failed for $p (exit $LASTEXITCODE)"
    }

    $asmName = if ($pluginAssembly.ContainsKey($p)) { $pluginAssembly[$p] } else { $p }
    $binDir = Join-Path $managed "$p\bin\Release"
    $dllFile = Get-ChildItem $binDir -Recurse -Filter "$asmName.dll" | Select-Object -First 1
    if (-not $dllFile) {
        throw "Built DLL not found for $p ($asmName.dll) under $binDir"
    }

    $dstPluginDir = Join-Path $pluginsOut $p
    New-Item -ItemType Directory -Path $dstPluginDir -Force | Out-Null
    Copy-Item $dllFile.FullName (Join-Path $dstPluginDir "$asmName.dll") -Force

    if ($p -eq 'StashUtility') {
        $data = Join-Path $dstPluginDir 'Data'
        New-Item -ItemType Directory -Path $data -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $managed "$p/Data/jewel_mod_ranges.json") -Destination $data -Force
    }

    # Copy bundled localization & static data assets
    $srcLoc = Join-Path $managed "$p\Localization"
    if (Test-Path $srcLoc) {
        $dstLoc = Join-Path $dstPluginDir 'Localization'
        New-Item -ItemType Directory -Path $dstLoc -Force | Out-Null
        Copy-Item "$srcLoc\*.json" $dstLoc -Force
    }
    foreach ($extraFile in @('beast_spirit.tsv', 'item_names.json')) {
        $efPath = Join-Path $managed "$p\$extraFile"
        if (Test-Path $efPath) {
            Copy-Item $efPath (Join-Path $dstPluginDir $extraFile) -Force
        }
    }
}

# Never reuse files from an installed client. Supply only release archives,
# either from GitHub or from an offline directory with the exact same hashes.
foreach ($name in $bundle.plugins.Keys) {
    $pin = $bundle.plugins[$name]
    if ($StandaloneArchiveDir) {
        $archive = Join-Path $StandaloneArchiveDir "$name-$($pin.version).zip"
        if (!(Test-Path -LiteralPath $archive)) { $archive = Join-Path $StandaloneArchiveDir "$name.zip" }
    } else {
        $archive = Join-Path $OutputDir "$name-$($pin.version).zip"
        $url = "https://github.com/$($pin.repo)/releases/download/$($pin.version)/$name.zip"
        Invoke-WebRequest -Uri $url -OutFile $archive -MaximumRetryCount 2 -RetryIntervalSec 3
    }
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $pin.sha256) {
        throw "Unexpected archive SHA256: $name"
    }
    $dst = Join-Path $pluginsOut $name
    & python (Join-Path $PSScriptRoot 'supply.py') extract $archive $dst $pin.sha256
    if ($LASTEXITCODE -ne 0) { throw "Invalid plugin archive: $name" }
    $meta = Get-Content -LiteralPath (Join-Path $dst 'plugin.json') -Raw | ConvertFrom-Json
    if ($meta.name -ne $name -or $meta.version -ne $pin.version) { throw "Wrong plugin: $name" }
    $loc = Join-Path $dst 'Localization'
    foreach ($locale in 'zh-Hant.json','zh-TW.json') {
        $file = Join-Path $loc $locale
        if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file -Force }
    }
    $source = if ($name -eq 'RunecraftHelper') { 'standalone' } else { 'overlays' }
    Copy-Item -LiteralPath (Join-Path $repoRoot "localization/$source/$name/zh-CN.json") -Destination $loc -Force
    $plugins += $name
}

if (-not $SkipExtraPlugins) {
    $extraScript = Join-Path $PSScriptRoot 'build-extra-plugins.py'
    if (Test-Path -LiteralPath $extraScript) {
        Write-Host "=== Building $($lock.communityPlugins.Count) community plugins and Radar ==="
        $pyArgs = @($extraScript, '--gamehelper-dir', $GameHelperDir, '--output-dir', $OutputDir, '--repo-root', $repoRoot)
        foreach ($cacheDir in $ExtraSrcCache) {
            if (-not [string]::IsNullOrWhiteSpace($cacheDir)) {
                $pyArgs += @('--src-cache', $cacheDir)
            }
        }
        $env:PYTHONUTF8 = '1'
        & python @pyArgs
        if ($LASTEXITCODE -ne 0) { throw "Extra community plugins build failed (exit $LASTEXITCODE)" }
        $plugins += @($lock.communityPlugins.Keys) + @('Radar')
    } else { throw 'Community plugin builder not found' }
}

# Pre-fetch verified HTTP 200 chaos.png icon for RitualHelper
$ritualTex = Join-Path $pluginsOut 'RitualHelper\Textures'
New-Item -ItemType Directory -Path $ritualTex -Force | Out-Null
try {
    $wc = New-Object System.Net.Http.HttpClient
    $wc.DefaultRequestHeaders.Add('User-Agent', 'PoE2-GameHelper-CN-Builder')
    $chaosBytes = $wc.GetByteArrayAsync('https://web.poecdn.com//gen/image/WzI1LDE0LHsiZiI6IjJESXRlbXMvQ3VycmVuY3kvQ3VycmVuY3lSZXJvbGxSYXJlIiwic2NhbGUiOjEsInJlYWxtIjoicG9lMiJ9XQ/c0ca392a78/CurrencyRerollRare.png').GetAwaiter().GetResult()
    if ($chaosBytes.Length -gt 0) {
        [System.IO.File]::WriteAllBytes((Join-Path $ritualTex 'chaos.png'), $chaosBytes)
    }
} catch {
    Write-Warning "Could not pre-fetch chaos.png (plugin will auto-download at runtime): $($_.Exception.Message)"
}

if ($RunSimplifier) {
    Write-Host "=== Building & running GhSimplifier on $GameHelperDir ==="
    $gsProj = Join-Path $repoRoot 'tools\GhSimplifier\GhSimplifier.csproj'
    $gsArgs = @('build', $gsProj, '-c', 'Release', '--nologo')
    if (-not [string]::IsNullOrWhiteSpace($LocalCecilDir)) { $gsArgs += "-p:LocalCecilDir=$LocalCecilDir" }
    $gsArgs += $extraRestore
    & dotnet @gsArgs
    if ($LASTEXITCODE -ne 0) { throw "GhSimplifier build failed (exit $LASTEXITCODE)" }

    $gsDll = Get-ChildItem (Join-Path $repoRoot 'tools\GhSimplifier\bin\Release') -Recurse -Filter 'GhSimplifier.dll' | Select-Object -First 1
    if (-not $gsDll) { throw 'GhSimplifier.dll not found after build' }

    Copy-Item -LiteralPath (Join-Path $repoRoot 'localization/fonts/GameHelperCN-Medium.ttf') -Destination (Join-Path $GameHelperDir 'fonts') -Force
    Copy-Item -LiteralPath (Join-Path $repoRoot 'localization/fonts/OFL.txt') -Destination (Join-Path $GameHelperDir 'licenses/GameHelperCN-OFL.txt') -Force

    # Simplify upstream GameHelper & other plugins FIRST so GhSimplifier never rewrites
    # intentional Traditional+Simplified client matchers inside our 8 custom/patched plugins.
    # Run via signed `dotnet` host to avoid Controlled Folder Access blocking unsigned apphost .exe.
    & dotnet $gsDll.FullName convert $GameHelperDir
    if ($LASTEXITCODE -ne 0) { throw "GhSimplifier convert failed (exit $LASTEXITCODE)" }
    & dotnet $gsDll.FullName cleanup $GameHelperDir
    if ($LASTEXITCODE -ne 0) { throw "GhSimplifier cleanup failed (exit $LASTEXITCODE)" }

    # Overlay freshly built CN plugins onto target GameHelperDir AFTER simplifying
    foreach ($p in $plugins) {
        $srcP = Join-Path $pluginsOut $p
        $dstP = Join-Path $GameHelperDir "Plugins\$p"
        New-Item -ItemType Directory -Path $dstP -Force | Out-Null
        Copy-Item "$srcP\*" $dstP -Recurse -Force
        foreach ($staleTrad in @('Localization\zh-TW.json', 'Localization\zh-Hant.json', 'price_cache.json')) {
            $stalePath = Join-Path $dstP $staleTrad
            if (Test-Path $stalePath) { Remove-Item $stalePath -Force }
        }
    }

    # Localize the existing updater and prevent its legacy cleanup from
    # deleting bundled plugins. Verify the final assembly after all UI edits.
    $launcherPatchProj = Join-Path $repoRoot 'tools\LauncherPatch\LauncherPatch.csproj'
    if (-not (Test-Path -LiteralPath $launcherPatchProj)) { throw "Launcher patch project not found: $launcherPatchProj" }
    $launcherArgs = @('build', $launcherPatchProj, '-c', 'Release', '--nologo') + $extraRestore
    if ($LocalCecilDir) { $launcherArgs += "-p:LocalCecilDir=$LocalCecilDir" }
    & dotnet @launcherArgs
    if ($LASTEXITCODE -ne 0) { throw "Launcher patch build failed (exit $LASTEXITCODE)" }
    $launcherPatchDll = Get-ChildItem (Join-Path $repoRoot 'tools\LauncherPatch\bin\Release') -Recurse -Filter 'LauncherPatch.dll' | Select-Object -First 1
    if (-not $launcherPatchDll) { throw 'LauncherPatch.dll not found after build' }
    $launcherText = Join-Path $repoRoot 'localization/launcher.json'
    & dotnet $launcherPatchDll.FullName patch $GameHelperDir $launcherText
    if ($LASTEXITCODE -ne 0) { throw "Launcher patch failed (exit $LASTEXITCODE)" }

    # Apply CN localization overlays + translation-memory auto-fill on top of the
    # simplified upstream tree and the freshly built CN plugins.
    if (-not $SkipLocalization) {
        $locScript = Join-Path $repoRoot 'scripts\localize_upstream.py'
        if (-not (Test-Path $locScript)) { throw "Localization script not found: $locScript" }
        Write-Host "=== Applying CN localization overlays & translation memory ==="
        $env:PYTHONUTF8 = '1'
        & python $locScript --upstream $GameHelperDir --repo $repoRoot --version $PackageVersion --report $LocalizationReport
        if ($LASTEXITCODE -ne 0) { throw "Localization step failed (exit $LASTEXITCODE)" }
        $report = Get-Content $LocalizationReport -Raw | ConvertFrom-Json
        if ($report.summary.untranslatedKeys -or $report.summary.rootUntranslatedCount) {
            throw "Untranslated strings. See $LocalizationReport"
        }
    }

    # Apply only display rules after every plugin is in place. A separate readback
    # scans the actual output so that the audit cannot rely on in-memory changes.
    $uiReport = Join-Path $OutputDir 'visible-remaining.json'
    & dotnet $gsDll.FullName visible $GameHelperDir $uiReport (Join-Path $repoRoot 'localization/visible.json')
    if ($LASTEXITCODE -ne 0) { throw 'Applying display rules failed' }
    & dotnet $gsDll.FullName visible $GameHelperDir $uiReport
    if ($LASTEXITCODE -ne 0) { throw 'Scanning translated assemblies failed' }
    $launcherAudit = Join-Path $OutputDir 'launcher-report.json'
    & dotnet $launcherPatchDll.FullName verify $GameHelperDir $launcherText $launcherAudit
    if ($LASTEXITCODE -ne 0) { throw 'Launcher language or plugin cleanup tests failed' }
    if (-not $SkipLocalization) {
        & python (Join-Path $PSScriptRoot 'audit_display.py') $GameHelperDir $uiReport $LocalizationReport --launcher $launcherAudit
        if ($LASTEXITCODE -ne 0) { throw 'Review new English captions before release' }
    }
    & dotnet run --project (Join-Path $repoRoot 'tools/EssenceTests') -c Release "-p:EssenceDir=$managed/EssenceDetector" @extraRestore
    if ($LASTEXITCODE -ne 0) { throw 'Essence tracker regression tests failed' }
    & dotnet run --project (Join-Path $repoRoot 'tools/AffinityFlowTests') -c Release @extraRestore -- $GameHelperDir (Join-Path $GameHelperDir 'Plugins/AffinityFlow/AffinityFlow.dll')
    if ($LASTEXITCODE -ne 0) { throw 'AffinityFlow stash recognition regression tests failed' }

    # Keep the original distribution identity so the launcher recognizes the installed build.
    $state = [ordered]@{ lastPublished=$lock.baseDistribution.trackedPublishedUtc; lastVersion=$PackageVersion; packageHash=$bundle.baseSHA256.ToUpperInvariant() }
    $state | ConvertTo-Json | Set-Content (Join-Path $GameHelperDir 'update.state.json') -Encoding utf8
    @{ packageHash=$state.packageHash } | ConvertTo-Json | Set-Content (Join-Path $GameHelperDir 'update.package.json') -Encoding utf8
    & dotnet $gsDll.FullName verify-load $GameHelperDir
    if ($LASTEXITCODE -ne 0) { throw 'CLR plugin load failed' }
    $proof = Join-Path $repoRoot 'tools/FontProof'
    & dotnet build $proof -c Release --nologo "-p:GameHelperDir=$GameHelperDir" @extraRestore
    if ($LASTEXITCODE -ne 0) { throw 'Font proof build failed' }
    & dotnet (Join-Path $proof 'bin/Release/net10.0-windows/FontProof.dll') $GameHelperDir (Join-Path $repoRoot 'localization')
    if ($LASTEXITCODE -ne 0) { throw 'Font coverage failed' }
}

if ($CreateZip) {
    # Never create empty plugin directories or overwrite CN forks for optional upstream installs.
    $optionalOut = Join-Path $OutputDir 'Optional-zh-CN'
    # Include translation memory and version-specific overrides in recovery copies.
    foreach ($name in $bundle.plugins.Keys) {
        $loc = Join-Path $optionalOut "$name/Localization"
        New-Item -ItemType Directory -Path $loc -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $GameHelperDir "Plugins/$name/Localization/zh-CN.json") -Destination $loc -Force
    }
    # The historical standalone release has different keys from the bundled CN fork.
    $legacyLoc = Join-Path $optionalOut 'RitualHelper/Localization'
    New-Item -ItemType Directory -Path $legacyLoc -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $repoRoot 'localization/standalone/RitualHelper/zh-CN.json') -Destination $legacyLoc -Force
    Copy-Item -LiteralPath (Join-Path $repoRoot 'localization/standalone/README.md') -Destination $optionalOut -Force

    $pluginsZip = Join-Path $OutputDir "PoE2-GameHelper-CN-Plugins-$PackageVersion.zip"
    $fullZip = Join-Path $OutputDir "PoE2-GameHelper-CN-Full-$PackageVersion.zip"
    # Read both packages from the final tree, including the rebuilt Radar and all shared resources.
    & python (Join-Path $PSScriptRoot 'supply.py') pack $GameHelperDir $optionalOut $pluginsZip $fullZip
    if ($LASTEXITCODE -ne 0) { throw 'Archive creation failed' }
    $verify = Join-Path $repoRoot 'scripts/verify_release.py'
    $archives = @($pluginsZip, $fullZip)
    & python $verify --version $PackageVersion @archives
    if ($LASTEXITCODE -ne 0) { throw "Release checks failed (exit $LASTEXITCODE)" }
}

Write-Host "=== Build & package completed cleanly ==="
