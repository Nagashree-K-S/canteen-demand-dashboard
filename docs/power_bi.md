# The Power BI dashboard

## Open it

1. Install [Power BI Desktop](https://aka.ms/pbidesktopstore) (free).
2. Run `uv run canteen all` once, so the data files exist.
3. Open `powerbi/CanteenDemand.pbip`.
4. If the project is not in `D:\Projects\Data_Analyst\canteen-demand-dashboard`, go to
   **Transform data > Edit parameters** and set `DataFolder` to your `data\processed\` folder. Keep
   the final backslash.
5. Select **Refresh**.

## Pages

| Page | Question it answers |
|---|---|
| Today | How did the latest day go, and what should we cook next? |
| Trends | When do people come, and what do they want? |
| Waste | Where does food go to waste? |
| Forecast | How good is the forecast, and what does next week look like? |

## What has been checked

- Every calculation was run and matches SQL ([reconciliation.md](../reports/reconciliation.md)).
- Every report file follows Microsoft's published file format.
- Microsoft's own library reads the data model without errors.
- Every field on a page exists in the model, and no visuals overlap.

**Not checked:** how the pages look. They were written as files on a computer without Power BI
Desktop, so expect to adjust some spacing or formatting when you first open them.

## Good to know

- The project is saved as text (PBIP), so changes show up clearly in Git.
- All calculations are in the `Measures` table, each with a description.
- The `verify` step runs the calculations in Excel, which does not support a few newer DAX functions.
  For example, use `ALL` instead of `REMOVEFILTERS`.
