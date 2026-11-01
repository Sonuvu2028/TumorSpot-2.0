# Downloads every public dataset TumorSpot 2.0 uses into ..\data
# Safe to re-run: curl resumes partly downloaded files (-C -).
# Usage: powershell -ExecutionPolicy Bypass -File scripts\download_data.ps1

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
$data = Join-Path $root "data"

function Get-File($url, $dest) {
    New-Item -ItemType Directory -Force (Split-Path -Parent $dest) | Out-Null
    Write-Output "[$(Get-Date -Format HH:mm:ss)] START $dest"
    curl.exe -L --fail --retry 5 --retry-delay 5 -C - -s -S -o $dest $url
    if ($LASTEXITCODE -eq 0) { Write-Output "[$(Get-Date -Format HH:mm:ss)] DONE  $dest ($([math]::Round((Get-Item $dest).Length/1MB,1)) MB)" }
    else { Write-Output "[$(Get-Date -Format HH:mm:ss)] FAIL  $dest (curl exit $LASTEXITCODE)" }
}

# The app shows a dataset as "available" only when this marker exists (never for half-downloaded files).
function Set-Complete($folder, $name = ".complete") {
    New-Item -ItemType File -Force (Join-Path $folder $name) | Out-Null
}

function Expand-Tar($archive, $dest) {
    New-Item -ItemType Directory -Force $dest | Out-Null
    tar -xzf $archive -C $dest
    Write-Output "[$(Get-Date -Format HH:mm:ss)] EXTRACTED $archive"
}

# 1) Wu et al. 2021 breast cancer spatial atlas (Zenodo 4739739, CC BY 4.0)
$wu = Join-Path $data "spatial\wu2021"
foreach ($f in "metadata.tar.gz", "spatial.tar.gz", "filtered_count_matrices.tar.gz") {
    Get-File "https://zenodo.org/records/4739739/files/$f`?download=1" (Join-Path $wu $f)
    Expand-Tar (Join-Path $wu $f) $wu
}
Set-Complete $wu

# 2) 10x Genomics Visium breast cancer samples (CC BY 4.0)
$tenx = @{
    "10x_breast_block_a_s1" = "https://cf.10xgenomics.com/samples/spatial-exp/1.1.0/V1_Breast_Cancer_Block_A_Section_1/V1_Breast_Cancer_Block_A_Section_1";
    "10x_breast_block_a_s2" = "https://cf.10xgenomics.com/samples/spatial-exp/1.1.0/V1_Breast_Cancer_Block_A_Section_2/V1_Breast_Cancer_Block_A_Section_2";
    "10x_breast_ffpe"       = "https://cf.10xgenomics.com/samples/spatial-exp/1.3.0/Visium_FFPE_Human_Breast_Cancer/Visium_FFPE_Human_Breast_Cancer"
}
foreach ($name in $tenx.Keys) {
    $d = Join-Path $data "spatial\$name"
    Get-File ($tenx[$name] + "_filtered_feature_bc_matrix.h5") (Join-Path $d "filtered_feature_bc_matrix.h5")
    Get-File ($tenx[$name] + "_spatial.tar.gz") (Join-Path $d "spatial.tar.gz")
    Expand-Tar (Join-Path $d "spatial.tar.gz") $d
    Set-Complete $d
}

# 3) Full-resolution H&E of 10x Block A Section 1 (multimodal, matched to its spots)
Get-File "https://cf.10xgenomics.com/samples/spatial-exp/1.1.0/V1_Breast_Cancer_Block_A_Section_1/V1_Breast_Cancer_Block_A_Section_1_image.tif" `
    (Join-Path $data "multimodal\10x_breast_block_a_s1_fullres.tif")
Set-Complete (Join-Path $data "multimodal") "10x_breast_block_a_s1_fullres.tif.complete"

# 4) BreakHis breast histopathology (Spanhol et al. 2016), about 4.1 GB
$bh = Join-Path $data "histopathology"
Get-File "https://www.inf.ufpr.br/vri/databases/BreaKHis_v1.tar.gz" (Join-Path $bh "BreaKHis_v1.tar.gz")
Expand-Tar (Join-Path $bh "BreaKHis_v1.tar.gz") $bh
Set-Complete $bh

Write-Output "[$(Get-Date -Format HH:mm:ss)] ALL DOWNLOADS FINISHED"
