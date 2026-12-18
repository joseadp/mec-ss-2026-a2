Classification:

Line(s)	Finding	Verdict
48, 51 (part1_vulnerable)	tainted-sql-string ×2, raw-query	TP — real SQLi
179–188 (part3_vulnerable)	tainted-sql-string ×2, raw-query	TP — real SQLi
237–243 (part3_correct)	tainted-sql-string ×2, raw-query	FALSE POSITIVE
325 (host 0.0.0.0, debug=True)	config findings	TP, but accepted risk (dev-only)
