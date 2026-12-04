$exePath = "D:\opencode\gz\高考\GaokaoVolunteer\PythonBackend\dist\GaokaoPythonBackend.exe"
Write-Host "Testing executable: $exePath"
Write-Host "----------------------------------------"

try {
    $process = Start-Process -FilePath $exePath -NoNewWindow -PassThru -RedirectStandardOutput "output.log" -RedirectStandardError "error.log"
    Start-Sleep -Seconds 5
    if (!$process.HasExited) {
        Write-Host "Server is running (PID: $($process.Id))"
        Write-Host "Standard Output:"
        Get-Content "output.log"
        Write-Host "Standard Error:"
        Get-Content "error.log"
        $process.Kill()
    } else {
        Write-Host "Process exited with code: $($process.ExitCode)"
        Write-Host "Standard Output:"
        Get-Content "output.log"
        Write-Host "Standard Error:"
        Get-Content "error.log"
    }
} catch {
    Write-Host "Error: $_"
}