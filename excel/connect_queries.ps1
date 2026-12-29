<#
Replaces the copied data in the planning workbook with live Power Query tables, refreshes
them, and saves the calculated workbook. Exit code 2 means Excel is not installed.
#>
param(
    [Parameter(Mandatory)] [string] $Workbook,
    [Parameter(Mandatory)] [string] $QueryFolder
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path 'Registry::HKEY_CLASSES_ROOT\Excel.Application')) { exit 2 }

$excel = New-Object -ComObject Excel.Application
# Remember which Excel this script started, so clean-up can never touch one the user has open.
Add-Type -Namespace Win32 -Name Window -MemberDefinition '[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr window, out uint processId);'
$ownId = [uint32]0
[void][Win32.Window]::GetWindowThreadProcessId([IntPtr]$excel.Hwnd, [ref]$ownId)
$book = $null
try {
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $book = $excel.Workbooks.Open($Workbook)
    $excel.Calculate()
    # The queries read only local files named by this workbook, so skip the privacy prompt.
    $book.Queries.FastCombine = $true

    foreach ($file in Get-ChildItem $QueryFolder -Filter *.m | Sort-Object Name) {
        $name = $file.BaseName
        [void]$book.Queries.Add($name, (Get-Content $file.FullName -Raw -Encoding UTF8))
        $sheet = $book.Worksheets.Item($name)
        [void]$sheet.Cells.ClearContents()
        $source = 'OLEDB;Provider=Microsoft.Mashup.OleDb.1;Data Source=$Workbook$;Location=' + $name
        $table = $sheet.ListObjects.Add(0, $source, $true, 1, $sheet.Range('A1'))
        $table.Name = 'tbl_' + $name
        $query = $table.QueryTable
        $query.CommandType = 2
        $query.CommandText = "SELECT * FROM [$name]"
        $query.BackgroundQuery = $false
        $query.AdjustColumnWidth = $false
        [void]$query.Refresh($false)
        if ($table.ListRows.Count -eq 0) { throw "Query $name returned no rows" }
    }
    $excel.CalculateFull()
    $result = $book.Worksheets.Item('Check').Range('B3').Text
    $book.Worksheets.Item('Plan').Activate()
    $book.Save()
    Write-Output "$([IO.Path]::GetFileName($Workbook)) built with 5 live queries; check sheet says: $result"
}
finally {
    # Quit even if closing fails, so a failed run never leaves a hidden Excel behind.
    for ($attempt = 1; $attempt -le 20; $attempt++) {
        try {
            if ($book) { $book.Close($false); $book = $null }
            $excel.Quit()
            break
        } catch { Start-Sleep -Milliseconds 500 }
    }
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel)
    [GC]::Collect(); [GC]::WaitForPendingFinalizers()
    $own = if ($ownId) { Get-Process -Id $ownId -ErrorAction SilentlyContinue }
    if ($own -and -not $own.WaitForExit(5000)) { Stop-Process -Id $ownId -Force -Confirm:$false }
}
