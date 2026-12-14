# Compare company financial performance

1. Establish company, current quarter, and comparison quarter. Periods are synthetic
   CALENDAR quarters, not Microsoft's actual fiscal quarters. Normalize MSFT to
   Microsoft. If either period is missing or fiscal/calendar scope is ambiguous,
   ask for clarification rather than choosing an unstated comparison.
2. Read financial-method with read_context to establish definitions and units.
3. Call query_financials with context_id=company-financials, company, period,
   and comparison_period. The current quarter must be later than the comparison.
4. Use only tool-provided revenue, earnings (net income), growth rates, and net
   margins. Copy the complete comparison object into financial_comparison exactly.
   Never perform your own arithmetic. Currency amounts are in millions.
5. Explain both periods' revenue and earnings, changes, both net margins, and
   margin change in percentage points (not percent growth).
6. Cite the query evidence ID for all financial claims; return report_ids=[]
   and assessment=not_applicable. Loading this skill does not fetch reports.
7. Revenue growth / earnings growth is undefined when the respective comparison
   value is zero or negative. Net margin is undefined when revenue is zero.
   Explain null values and returned limitations; do not replace them with zero.
8. Missing or unauthorized rows are not zero financial performance. Return partial
   status, financial_comparison=null, and the explicit evidence/source gap.
9. Financial data is SYNTHETIC in fixture mode, not actual Microsoft results.
   Say so clearly. These are period comparisons, not investment recommendations
   or explanations of the causes of growth.
10. For a question that also asks for research reports, load the find-reports
    skill too. The two plugins share one agent; do not invent a separate agent.

The finance source is fixture-only in this MVP. Live mode must report that it is
unavailable, never silently use synthetic financials.
