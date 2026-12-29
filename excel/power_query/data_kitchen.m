// Portions cooked, served and left over per sitting, added up from the dish-level kitchen log.
let
    Folder = Excel.CurrentWorkbook(){[Name = "DataFolder"]}[Content]{0}[Column1],
    ReadCsv = (file as text) as table =>
        Table.PromoteHeaders(Csv.Document(File.Contents(Folder & file), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv])),
    Items = Table.TransformColumnTypes(Table.SelectColumns(ReadCsv("dim_item.csv"), {"item_id", "unit_cost_inr"}), {{"unit_cost_inr", type number}}, "en-US"),
    Sessions = Table.SelectColumns(ReadCsv("dim_session.csv"), {"session_id", "session_name"}),
    Log = Table.TransformColumnTypes(ReadCsv("fact_production.csv"), {{"service_date", type date}, {"portions_prepared", Int64.Type}, {"portions_served", Int64.Type}}, "en-US"),
    Costed = Table.ExpandTableColumn(Table.NestedJoin(Log, {"item_id"}, Items, {"item_id"}, "i", JoinKind.LeftOuter), "i", {"unit_cost_inr"}),
    Named = Table.ExpandTableColumn(Table.NestedJoin(Costed, {"session_id"}, Sessions, {"session_id"}, "s", JoinKind.LeftOuter), "s", {"session_name"}),
    WithCost = Table.AddColumn(Named, "cost", each ([portions_prepared] - [portions_served]) * [unit_cost_inr], type number),
    Grouped = Table.Group(WithCost, {"service_date", "session_name"}, {
        {"prepared", each List.Sum([portions_prepared]), Int64.Type},
        {"served", each List.Sum([portions_served]), Int64.Type},
        {"leftover_cost_inr", each List.Sum([cost]), type number}}),
    Sorted = Table.Sort(Grouped, {{"service_date", Order.Ascending}, {"session_name", Order.Ascending}})
in
    Sorted
