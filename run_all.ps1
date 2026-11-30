# Chubbyfish 一键复现：测试 -> 数据集 -> 训练 -> 对照实验 -> 演示
param(
    [int]$Steps = 2400,
    [int]$Seed = 11,
    [int]$N = 30000
)

# PowerShell 会把原生命令的 stderr 当成错误记录；这里统一用 $LASTEXITCODE 判定成败。
$ErrorActionPreference = "Continue"
$py = "C:\Users\kokomi\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe"

function Invoke-Step {
    param([string]$Label, [scriptblock]$Block)
    Write-Host "`n=== $Label ===" -ForegroundColor Cyan
    & $Block 2>&1 | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED: $Label (exit $LASTEXITCODE)" -ForegroundColor Red
        exit $LASTEXITCODE
    }
}

Invoke-Step "1/5 unit tests" {
    & $py -m unittest discover -s tests
}

Invoke-Step "2/5 build teacher dataset" {
    & $py train/gen_dataset.py --n $N --out out/chubby_dataset.npz
}

Invoke-Step "3/5 train MLP policy head" {
    & $py train/train_mlp.py --data out/chubby_dataset.npz --out out/mlp_policy.npz --epochs 200
}

Invoke-Step "4/5 A/B harness" {
    & $py harness/run_ab.py --steps $Steps --seed $Seed
}

Invoke-Step "5/5 demo" {
    & $py -m chubbyfish.cli demo --personality chubby_warm --seed 24 --audit out/demo_audit.jsonl
}

Write-Host "`nAll done. See out/harness_report.md and out/demo_audit.jsonl" -ForegroundColor Green
