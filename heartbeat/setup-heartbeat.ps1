$ErrorActionPreference = 'Stop'
$endpoint = 'https://fraudlens-production-b8753820.up.railway.app/api/health/'
$api = 'https://api.cron-job.org/jobs'
$secret = Read-Host 'Paste your cron-job.org Settings API key (hidden)' -AsSecureString
$headers = @{Authorization = 'Bearer ' + ([System.Net.NetworkCredential]::new('', $secret)).Password.Trim()}
try {
    $job = @{
        title = 'FraudLens Railway heartbeat'
        url = $endpoint
        enabled = $true
        saveResponses = $false
        requestMethod = 0
        schedule = @{
            timezone = 'UTC'
            expiresAt = 0
            minutes = @(0,4,8,12,16,20,24,28,32,36,40,44,48,52,56)
            hours = @(-1)
            mdays = @(-1)
            months = @(-1)
            wdays = @(-1)
        }
    }
    $list = Invoke-RestMethod -Uri $api -Headers $headers
    $matchesForUrl = @($list.jobs | Where-Object { $_.url -eq $endpoint })
    if ($matchesForUrl.Count -gt 1) { throw 'Multiple jobs already target this endpoint. Review them in the console.' }
    if ($matchesForUrl.Count -eq 1) {
        $id = $matchesForUrl[0].jobId
    } else {
        $body = @{job = $job} | ConvertTo-Json -Depth 5 -Compress
        $id = (Invoke-RestMethod -Method Put -Uri $api -Headers $headers -ContentType 'application/json' -Body $body).jobId
    }
    if (!$id) { throw 'No job ID returned.' }
    $saved = (Invoke-RestMethod -Uri "$api/$id" -Headers $headers).jobDetails
    if (!$saved.enabled -or $saved.url -ne $endpoint -or $saved.requestMethod -ne 0 -or $saved.schedule.expiresAt -ne 0) {
        throw "Job $id does not match the requested heartbeat. Review it in the console."
    }
    foreach ($field in 'minutes','hours','mdays','months','wdays') {
        if (($saved.schedule.$field -join ',') -ne ($job.schedule[$field] -join ',')) {
            throw "Job $id has a different schedule. Review it in the console."
        }
    }
    Write-Output "Verified job $id is enabled every four minutes. Check its execution history in 5 minutes."
} finally {
    $headers.Clear()
    $secret.Dispose()
}
