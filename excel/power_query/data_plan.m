// Next week's forecast per dish, with names and portion weights.
let
    Folder = Excel.CurrentWorkbook(){[Name = "DataFolder"]}[Content]{0}[Column1],
    ReadCsv = (file as text) as table =>
        Table.PromoteHeaders(Csv.Document(File.Contents(Folder & file), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv])),
    Plan = ReadCsv("fact_item_plan.csv"),
    Items = Table.SelectColumns(ReadCsv("dim_item.csv"), {"item_id", "item_name", "diet", "portion_kg"}),
    Sessions = Table.SelectColumns(ReadCsv("dim_session.csv"), {"session_id", "session_name"}),
    WithItems = Table.ExpandTableColumn(Table.NestedJoin(Plan, {"item_id"}, Items, {"item_id"}, "i", JoinKind.LeftOuter), "i", {"item_name", "diet", "portion_kg"}),
    WithSessions = Table.ExpandTableColumn(Table.NestedJoin(WithItems, {"session_id"}, Sessions, {"session_id"}, "s", JoinKind.LeftOuter), "s", {"session_name"}),
    Picked = Table.SelectColumns(WithSessions, {"plan_key", "date", "session_name", "item_name", "diet", "forecast", "last_week", "portion_kg"}),
    Typed = Table.TransformColumnTypes(Picked, {{"plan_key", Int64.Type}, {"date", type date}, {"session_name", type text}, {"item_name", type text}, {"diet", type text}, {"forecast", type number}, {"last_week", Int64.Type}, {"portion_kg", type number}}, "en-US"),
    Sorted = Table.Sort(Typed, {{"plan_key", Order.Ascending}})
in
    Sorted
