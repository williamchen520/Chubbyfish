# Chubbyfish 一键复现：测试 -> 数据集 -> 训练 -> 对照实验 -> 演示 -> 端到端对话
param(
    [int]$Steps = 6000,
    [int]$Seed = 11,
    [int]$N = 60000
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

Invoke-Step "1/6 unit tests" {
    & $py -m unittest discover -s tests
}

Invoke-Step "2/6 build teacher dataset" {
    & $py train/gen_dataset.py --n $N --out out/chubby_dataset.npz
}

Invoke-Step "3/6 train MLP policy head" {
    & $py train/train_mlp.py --data out/chubby_dataset.npz --out out/mlp_policy.npz --hidden 48,48 --epochs 300
}

Invoke-Step "4/6 A/B harness" {
    & $py harness/run_ab.py --steps $Steps --seed $Seed
}

Invoke-Step "5/6 posture demo" {
    & $py -m chubbyfish.cli demo --personality chubby_warm --seed 116 --audit out/demo_audit.jsonl
}

Invoke-Step "6/6 end-to-end dialogue" {
    & $py -m integrations.demo_dialogue --personality chubby_warm --audit out/dialogue_audit.jsonl
}

Write-Host "`nAll done. See out/harness_report.md, out/demo_audit.jsonl, out/dialogue_audit.jsonl" -ForegroundColor Green
