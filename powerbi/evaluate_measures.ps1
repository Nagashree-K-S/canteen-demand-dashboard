<#
Loads the Power BI model's queries, relationships and measures into the data model of a
throwaway Excel workbook, evaluates every measure in total and per session, and writes JSON.
#>
param(
    [Parameter(Mandatory)] [string] $Spec,
    [Parameter(Mandatory)] [string] $Out
)
$ErrorActionPreference = 'Stop'
$model = Get-Content $Spec -Raw -Encoding UTF8 | ConvertFrom-Json

function Invoke-WhenReady([scriptblock] $Action) {
    # Excel rejects calls while it is busy. Wait and try again; let real errors through.
    for ($attempt = 1; ; $attempt++) {
        try { return & $Action }
        catch {
            $busy = $_.Exception.ToString() -match '0x80010001|0x8001010A|0x800AC472|null-valued'
            if (-not $busy -or $attempt -ge 40) { throw }
            Start-Sleep -Milliseconds 250
        }
    }
}

function Add-Measure($Measure) {
    try {
        [void](Invoke-WhenReady {
            $data = $book.Model
            $data.ModelMeasures.Add($Measure.name, $data.ModelTables.Item('Booking'), $Measure.dax, $data.ModelFormatGeneral)
        })
    } catch { throw "Measure '$($Measure.name)' was not accepted: $($_.Exception.Message)" }
}

function Set-CubeFormula([int] $Row, [string] $Measure, [string] $Session) {
    $slice = if ($Session -eq 'All') { '' } else { ',"[Session].[Session].&[' + $Session + ']"' }
    $formula = '=CUBEVALUE("ThisWorkbookDataModel","[Measures].[' + $Measure + ']"' + $slice + ')'
    Invoke-WhenReady { $sheet.Cells.Item($Row, 1).Formula = $formula }
}

$excel = New-Object -ComObject Excel.Application
# Remember which Excel this script started, so clean-up can never touch one the user has open.
Add-Type -Namespace Win32 -Name Window -MemberDefinition '[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr window, out uint processId);'
$ownId = [uint32]0
[void][Win32.Window]::GetWindowThreadProcessId([IntPtr]$excel.Hwnd, [ref]$ownId)
$book = $null
try {
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $book = $excel.Workbooks.Add()
    $book.Queries.FastCombine = $true
    [void]$book.Queries.Add('DataFolder', '"' + $model.data_folder + '"')
    foreach ($table in $model.tables.PSObject.Properties) {
        $name = $table.Name
        $source = 'OLEDB;Provider=Microsoft.Mashup.OleDb.1;Data Source=$Workbook$;Location="' + $name + '"'
        [void](Invoke-WhenReady { $book.Queries.Add($name, $table.Value.query) })
        [void](Invoke-WhenReady { $book.Connections.Add2("Query - $name", '', $source, '"' + $name + '"', 6, $true, $false) })
    }
    foreach ($link in $model.relationships) {
        [void](Invoke-WhenReady {
            $tables = $book.Model.ModelTables
            $from = $tables.Item($link[0]).ModelTableColumns.Item($link[1])
            $to = $tables.Item($link[2]).ModelTableColumns.Item($link[3])
            $book.Model.ModelRelationships.Add($from, $to)
        })
    }
    $sheet = $book.Worksheets.Item(1)

    # Evaluate each measure as soon as it is added. One measure that Excel cannot run makes every
    # measure return #N/A, so this is the only way to name the one at fault.
    $row = 0
    $results = foreach ($measure in $model.measures) {
        Add-Measure $measure
        $start = $row
        foreach ($session in @('All') + $model.sessions) { $row++; Set-CubeFormula $row $measure.name $session }
        Invoke-WhenReady { $excel.CalculateUntilAsyncQueriesDone() }
        foreach ($session in @('All') + $model.sessions) {
            $start++
            $text = Invoke-WhenReady { $sheet.Cells.Item($start, 1).Text }
            if ($text -match '^#[A-Z]') { throw "Measure '$($measure.name)' returned $text for $session" }
            $value = Invoke-WhenReady { $sheet.Cells.Item($start, 1).Value2 }
            [pscustomobject]@{ measure = $measure.name; session = $session; value = $value }
        }
    }
    ConvertTo-Json @($results) | Out-File $Out -Encoding utf8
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
