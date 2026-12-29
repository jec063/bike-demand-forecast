select h as clock_hour, h in (7, 8, 9, 16, 17, 18) as commute_band from range(24) as hours (h)
