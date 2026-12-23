# Builder of the 2011-2022 stock ranking panel

Research scripts that produced `panel.csv.gz` (inputs and forecasts) and
`outcomes.csv.gz` (returns). Set `HOLDOUT_DIR` to a working folder with the
collected sources and `TRADING_DIR` to this repository.

Order: `members`, `renames`, `schedules`, `filed_prices`, `load_daily`,
`load_more`, `load_jake`, `later_splits`, `fsds`, `match`, `bind`, `cids`,
`run_asof`, `weights`, `signals`, `chars`, `panel`; outcomes: `rawc`, `jakec`,
`spins`, `returns`. Checks: `coinc`, `unsettled`, `calib`.

- Members and dates: public list of index changes; prices and weights printed in
  index-fund reports filed with the SEC fix the identity of every security.
- Accounting facts: SEC companyfacts and financial statement data sets, cut by
  filing date; assets are built by the production `refresh_data.build_asset`.
- Daily prices: Yahoo chart API and public archives (Quandl WIKI and Kaggle
  sets). They are not redistributed here.
- `outcomes`, `spins` and `returns` never read a signal.
