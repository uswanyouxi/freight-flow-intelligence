# Source Data Mapping

## FAF6.0 State

- Input: `data/raw/FAF6.0_State.zip`, member `FAF6.0_State.csv`.
- Keep domestic shipments (`trade_type = 1`) with different origin and
  destination states. Use the 2022 measures and add `year = 2022`.
- Map `dms_origst` to `origin_fips`, `dms_destst` to `destination_fips`,
  and `dms_mode` to `mode_code`. Keep `sctg2`.
- Read both state FIPS codes and `sctg2` as two-character strings.
  Read `mode_code` as a string.
- Map `tons_2022` to `tonnage_thousand_tons` and `value_2022` to
  `value_million_usd_2022`.

## 2022 CFS GAS01 (CF2200A01)

- Input: `data/raw/CF2200A01.zip`, member `CF2200A01.dat`.
- Read as pipe-delimited text with a header. Rename `#GEOTYPE` to `GEOTYPE`.
- Keep `GEOTYPE = "02"` and `YEAR = "2022"` for state-level origin statistics.
- Map `ST` to `origin_fips` and `DMODE` to `cfs_mode_code`.
  Preserve leading zeros and keep `GEO_LABEL` and `DMODE_LABEL`.
- Treat `DMODE = "00"` (All modes) as a total and keep it separate
  when summarizing individual transportation modes.
- `TON` is in thousand tons and `VAL` is in millions of dollars.
  Apply `TON_F` to `TON` and `VAL_F` to `VAL` independently.
  Store suppressed (`S`) values as null. Keep the published zero and flag
  for rounded-to-zero (`Z`) values. Preserve both original flag columns.
- Validation example: `VAL=0, VAL_F=S, TON=10, TON_F=` should produce
  a null value and a tonnage of 10 thousand tons.
- In the 2022 state-level records, 247 rows have a value or tonnage flag.
  `VAL_F` has 167 `S` flags. `TON_F` has 208 `S` flags and 3 `Z` flags.
  These counts overlap because a row can have flags on both measures.