// Counts every booking row from scratch, so the Check sheet is independent of the SQL totals.
let
    Folder = Excel.CurrentWorkbook(){[Name = "DataFolder"]}[Content]{0}[Column1],
    ReadCsv = (file as text) as table =>
        Table.PromoteHeaders(Csv.Document(File.Contents(Folder & file), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv])),
    Bookings = Table.SelectColumns(ReadCsv("fact_booking.csv"), {"service_date", "session_id", "status"}),
    Counted = Table.Group(Bookings, {"service_date", "session_id"}, {
        {"bookings", each Table.RowCount(_), Int64.Type},
        {"collected", each List.Count(List.Select([status], each _ = "Collected")), Int64.Type},
        {"sold_out", each List.Count(List.Select([status], each _ = "Sold out")), Int64.Type},
        {"no_shows", each List.Count(List.Select([status], each _ = "No-show")), Int64.Type},
        {"cancelled", each List.Count(List.Select([status], each _ = "Cancelled")), Int64.Type}}),
    Sessions = Table.SelectColumns(ReadCsv("dim_session.csv"), {"session_id", "session_name"}),
    Named = Table.ExpandTableColumn(Table.NestedJoin(Counted, {"session_id"}, Sessions, {"session_id"}, "s", JoinKind.LeftOuter), "s", {"session_name"}),
    Picked = Table.SelectColumns(Named, {"service_date", "session_name", "bookings", "collected", "sold_out", "no_shows", "cancelled"}),
    Typed = Table.TransformColumnTypes(Picked, {{"service_date", type date}, {"session_name", type text}}, "en-US"),
    Sorted = Table.Sort(Typed, {{"service_date", Order.Ascending}, {"session_name", Order.Ascending}})
in
    Sorted
