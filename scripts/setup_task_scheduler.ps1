# ====================================================================
# PowerShell скрипт для авто-создания задачи в Диспетчере задач Windows
# Запускает воркер каждые 2 часа в фоновом режиме.
# ====================================================================

$TaskName = "GNSS_Clock_Laptop_Worker"
$ScriptPath = Join-Path (Get-Item -Path $PSScriptRoot).Parent.FullName "scripts\run_laptop_worker.bat"
$WorkingDirectory = (Get-Item -Path $PSScriptRoot).Parent.FullName

Write-Host "Создание задачи Windows Task Scheduler: $TaskName" -ForegroundColor Green
Write-Host "Путь к скрипту: $ScriptPath" -ForegroundColor Cyan

# Действие
$Action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$ScriptPath`"" -WorkingDirectory $WorkingDirectory

# Триггер: каждые 2 часа
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Hours 2)

# Настройки
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

# Регистрация задачи
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "Автоматический ETL воркер мониторинга БСЧ ГЛОНАСС с отправкой алертов в Telegram и записи в Supabase" -Force

Write-Host "✅ Задача '$TaskName' успешно создана в Диспетчере задач Windows!" -ForegroundColor Green
Write-Host "Воркер будет автоматически запускаться каждые 2 часа." -ForegroundColor Yellow
