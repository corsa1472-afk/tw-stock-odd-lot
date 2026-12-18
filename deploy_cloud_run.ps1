# Google Cloud Run 一鍵部署腳本（台灣機房 asia-east1）
# 使用前請先確認已執行過一次: gcloud auth login

$ErrorActionPreference = "Stop"
$PROJECT_ID = "tw-stock-quant"
$SERVICE_NAME = "tw-stock-api"
$REGION = "asia-east1"

# Ensure gcloud is in PATH if installed in default user location
$gcloudBin = "$env:LOCALAPPDATA\Google\Cloud SDK\google-cloud-sdk\bin"
if (Test-Path $gcloudBin) {
    $env:PATH = "$gcloudBin;$env:PATH"
}

Write-Host "=== 1. 設定 GCP 專案: $PROJECT_ID ===" -ForegroundColor Cyan
gcloud config set project $PROJECT_ID

Write-Host "=== 2. 啟用 Cloud Run / Cloud Build / Artifact Registry / Firestore API ===" -ForegroundColor Cyan
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com firestore.googleapis.com

Write-Host "=== 2.5 確認 Firestore 資料庫 ($REGION 台灣機房) ===" -ForegroundColor Cyan
$ErrorActionPreference = "Continue"
gcloud firestore databases describe --database="(default)" 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "尚未建立 Firestore，正在於 $REGION 建立預設資料庫..." -ForegroundColor Yellow
    gcloud firestore databases create --location=$REGION --type=firestore-native --quiet
}
$ErrorActionPreference = "Stop"

Write-Host "=== 3. 部署後端至 Cloud Run ($REGION 台灣機房) ===" -ForegroundColor Cyan
gcloud run deploy $SERVICE_NAME `
    --source backend `
    --region $REGION `
    --platform managed `
    --allow-unauthenticated `
    --memory 1Gi `
    --cpu 1 `
    --no-cpu-throttling `
    --timeout 300 `
    --min-instances 0 `
    --max-instances 1 `
    --set-env-vars "USE_FIRESTORE=1,GOOGLE_CLOUD_PROJECT=$PROJECT_ID" `
    --quiet

Write-Host "=== 4. 取得 Cloud Run 永久網址 ===" -ForegroundColor Cyan
$SERVICE_URL = (gcloud run services describe $SERVICE_NAME --region $REGION --format "value(status.url)").Trim()
if (-not $SERVICE_URL) {
    throw "無法取得 Cloud Run 服務網址"
}
$API_URL = "$SERVICE_URL/api"
Write-Host "Cloud Run 永久 API 網址: $API_URL" -ForegroundColor Green

Write-Host "=== 5. 更新 frontend/config.json 並部署 Firebase Hosting ===" -ForegroundColor Cyan
$configObj = @{ api_url = $API_URL }
$configJson = $configObj | ConvertTo-Json
[System.IO.File]::WriteAllText("$PSScriptRoot\frontend\config.json", $configJson, (New-Object System.Text.UTF8Encoding $false))

cmd.exe /c "firebase deploy --only hosting"

Write-Host ""
Write-Host "=== 部署完成！從此不需要再打開電腦啟動後台 ===" -ForegroundColor Green
Write-Host "網頁網址: https://tw-stock-quant.web.app" -ForegroundColor Green
Write-Host "後端 API: $API_URL" -ForegroundColor Green
