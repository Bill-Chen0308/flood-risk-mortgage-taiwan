# 以 Microsoft Word 把 docx 轉存為 PDF，並回報頁數。用法：powershell -File scripts\export_pdf.ps1 <docx 路徑> [<docx 路徑> ...]
# 用 ExportAsFixedFormat 並指定「列印品質」（OptimizeFor = 0）：Word 2010 的 SaveAs(…, 17) 會把圖片壓成 96 dpi，圖表文字因而模糊。
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Files)
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    foreach ($f in $Files) {
        $full = (Resolve-Path $f).Path
        $pdf = [System.IO.Path]::ChangeExtension($full, '.pdf')
        $doc = $word.Documents.Open($full, $false, $true)
        $doc.Fields.Update() | Out-Null
        $pages = $doc.ComputeStatistics(2)
        # OutputFileName, ExportFormat=PDF(17), OpenAfterExport, OptimizeFor=Print(0), Range=全文(0), From, To,
        # Item=內容(0), IncludeDocProps, KeepIRM, CreateBookmarks=無(0), DocStructureTags, BitmapMissingFonts, UseISO19005_1
        $doc.ExportAsFixedFormat($pdf, 17, $false, 0, 0, 1, 1, 0, $false, $true, 0, $true, $true, $false)
        $doc.Close([ref]0)
        Write-Output "$pdf`t$pages pages"
    }
}
finally {
    $word.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
