$ErrorActionPreference = 'Stop'

$mysql8Home = 'C:\Program Files\MySQL\MySQL Server 8.0'
$mysql8Config = 'C:\ProgramData\MySQL\MySQL Server 8.0\my.ini'
$mysql8Data = 'C:\ProgramData\MySQL\MySQL Server 8.0\Data'
$projectRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $projectRoot '.env'
$logFile = Join-Path $projectRoot 'mysql8-switch.log'

function Write-Step([string]$message) {
    $line = "$(Get-Date -Format o) $message"
    $line | Tee-Object -FilePath $logFile -Append
}

function New-RandomPassword {
    $bytes = [byte[]]::new(24)
    [System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
    return [Convert]::ToHexString($bytes)
}

if (-not (Test-Path (Join-Path $mysql8Home 'bin\mysqld.exe'))) {
    throw 'MySQL 8.0 executable was not found.'
}
if (Test-Path $envFile) {
    throw "Refusing to overwrite existing $envFile"
}

$dataEntries = @(Get-ChildItem $mysql8Data -Force -ErrorAction SilentlyContinue)
if ($dataEntries.Count -ne 0) {
    throw 'MySQL 8.0 data directory is not empty; refusing to initialize it.'
}

Write-Step 'Stopping and disabling the MySQL 5.7 service. Its data directory is retained.'
Stop-Service -Name mysql -Force
Set-Service -Name mysql -StartupType Disabled

Write-Step 'Initializing the empty MySQL 8.0 data directory.'
& (Join-Path $mysql8Home 'bin\mysqld.exe') --defaults-file="$mysql8Config" --initialize-insecure --console 2>&1 |
    Tee-Object -FilePath $logFile -Append
if ($LASTEXITCODE -ne 0) {
    Set-Service -Name mysql -StartupType Automatic
    Start-Service -Name mysql
    throw 'MySQL 8.0 initialization failed; MySQL 5.7 was restored.'
}

Write-Step 'Starting MySQL 8.0 on port 3306.'
Set-Service -Name MySQL80 -StartupType Automatic
Start-Service -Name MySQL80

$mysqlAdmin = Join-Path $mysql8Home 'bin\mysqladmin.exe'
$ready = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    & $mysqlAdmin --protocol=tcp --host=127.0.0.1 --port=3306 --user=root --skip-password ping 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        $ready = $true
        break
    }
    Start-Sleep -Seconds 1
}
if (-not $ready) {
    throw 'MySQL 8.0 did not become ready. Review mysql8-switch.log and the MySQL error log.'
}

$rootPassword = New-RandomPassword
$appPassword = New-RandomPassword
$sql = @"
ALTER USER 'root'@'localhost' IDENTIFIED BY '$rootPassword';
CREATE DATABASE agent_employee CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'agent_employee_app'@'localhost' IDENTIFIED BY '$appPassword';
GRANT ALL PRIVILEGES ON agent_employee.* TO 'agent_employee_app'@'localhost';
FLUSH PRIVILEGES;
"@

Write-Step 'Creating the application database and least-privilege local account.'
$sql | & (Join-Path $mysql8Home 'bin\mysql.exe') --protocol=tcp --host=127.0.0.1 --port=3306 --user=root --skip-password
if ($LASTEXITCODE -ne 0) {
    throw 'Database or user creation failed.'
}

@"
SPRING_PROFILES_ACTIVE=mysql
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=agent_employee
DB_USERNAME=agent_employee_app
DB_PASSWORD=$appPassword
"@ | Set-Content -Path $envFile -Encoding ascii

icacls.exe $envFile /inheritance:r /grant:r "$env:USERNAME`:(R,W)" | Out-Null
Write-Step 'Switch completed successfully. Application credentials were saved to the ignored .env file.'
