# How the forecast was built and tested

## What is being forecast

**Meals wanted** for each sitting: bookings collected plus people who found their dish sold out.
Cancellations and no-shows are left out because no meal was needed.

Each forecast covers a full week and is made before that week starts, because the kitchen orders
ingredients weekly.

## What the forecast may know

Only bookings from before the week's Monday, plus things a canteen really knows in advance: the
holiday list, announced events and the menu. A test scrambles all later data and checks that the
forecast does not change.

## Methods compared

| Method | How it works |
|---|---|
| Same day last week | Repeats the last open same weekday. This is the one to beat. |
| Four-week average | Averages the last four normal same weekdays |
| Ridge regression | Adjusts that average for holidays, events, season and recent trend |
| Gradient boosting | Uses the same information, but can learn more complicated patterns |

## How the winner is chosen

1. The methods are compared on 26 **validation** weeks. The best one becomes the challenger.
2. The challenger meets "same day last week" on the next 26 **test** weeks.
3. It is used only if the whole 95% range of its improvement is above zero. Otherwise the simple
   estimate is used, and the report says so.

Every week is forecast by a model trained only on earlier weeks.

**Error** is meals missed, over or under, divided by meals wanted. It is known as WAPE. It treats a
miss of 20 meals the same on any day, so quiet sittings do not distort the result.

## From forecast to portions

Session forecasts are split into dishes using the last four menus for that weekday. A **buffer** is
added, and each dish is rounded up. The buffer is the smallest one that kept sold-out meals at or
below 5% in the validation weeks, which is 12%.

## Choices worth knowing about

- **Lost data is unknown, not zero.** On three days the booking export is missing. Those days are
  left out of training and scoring.
- **Unusual days** (events and days beside a holiday) are left out of the four-week average, so one
  holiday does not distort the next month. "Same day last week" keeps them, as a person would.
- **Meals with a lost dish code are kept** as "Unknown dish", because someone still wanted a meal.

## Limits

- **The data is generated.** The forecast does well partly because the data has regular patterns.
  Real error could be higher.
- **The 5% sold-out target was set after seeing results.** The first target, 3%, needed a 20% buffer
  and more leftovers than the kitchen has today. This does not affect the forecast error, but treat
  the leftover savings as an illustration.
- **The savings are simulated.** They assume the kitchen follows the plan exactly and that people
  who find a dish sold out do not switch to another.
- **Surprises cannot be forecast.** The test weeks include a flood and an unannounced visit, and both
  count against the result.
