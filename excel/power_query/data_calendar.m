// The seven days being planned, with closures and announced events.
let
    Folder = Excel.CurrentWorkbook(){[Name = "DataFolder"]}[Content]{0}[Column1],
    Source = Table.PromoteHeaders(Csv.Document(File.Contents(Folder & "dim_date.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv])),
    Picked = Table.SelectColumns(Source, {"date", "weekday_name", "is_open", "holiday_name", "event_name", "is_bridge_day"}),
    Typed = Table.TransformColumnTypes(Picked, {{"date", type date}, {"weekday_name", type text}, {"is_open", Int64.Type}, {"holiday_name", type text}, {"event_name", type text}, {"is_bridge_day", Int64.Type}}, "en-US"),
    Sorted = Table.Sort(Typed, {{"date", Order.Ascending}}),
    NextWeek = Table.LastN(Sorted, 7)
in
    NextWeek
