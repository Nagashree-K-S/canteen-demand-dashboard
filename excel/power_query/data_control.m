// Totals worked out in SQL, used only for comparison on the Check sheet.
let
    Folder = Excel.CurrentWorkbook(){[Name = "DataFolder"]}[Content]{0}[Column1],
    ReadCsv = (file as text) as table =>
        Table.PromoteHeaders(Csv.Document(File.Contents(Folder & file), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv])),
    Control = ReadCsv("control_totals.csv"),
    Sessions = Table.SelectColumns(ReadCsv("dim_session.csv"), {"session_id", "session_name"}),
    Named = Table.ExpandTableColumn(Table.NestedJoin(Control, {"session_id"}, Sessions, {"session_id"}, "s", JoinKind.LeftOuter), "s", {"session_name"}),
    Typed = Table.TransformColumnTypes(Table.SelectColumns(Named, {"measure", "session_name", "value"}), {{"measure", type text}, {"session_name", type text}, {"value", type number}}, "en-US"),
    Sorted = Table.Sort(Typed, {{"measure", Order.Ascending}, {"session_name", Order.Ascending}})
in
    Sorted
