# Station identity review

[Candidate audit](station_candidates.csv) · [Original endpoint counts](../warehouse/raw_evidence.csv) · [Review procedure](../docs/warehouse.md)

The seven accepted archives contained 2,409 distinct endpoint strings. Ninety pairs (180 IDs, 7.47% of IDs) differed by a trailing decimal zero under the review rule. The raw audit streamed the original ZIPs through Python's CSV reader with no numeric conversion. All 180 spellings were present in the raw input, covering 2,389,288 endpoint occurrences, including quarantined rows. Silver retained 2,389,233 such occurrences. One trip can contribute two occurrences. The formatting difference therefore predates lake processing. Upstream parsing history is unknown.

All 90 pairs shared a modal label and had overlapping first-to-last observation intervals. The estimated mean endpoint positions agreed within one metre for all pairs. These summaries cannot establish physical identity. All 90 remain unresolved, with zero confirmed crosswalks and zero conflicts by the documented label and 100 m rule. The ten highest absolute net flows in the six event months all belonged to candidate IDs.

## E 17 St & Broadway

| Original string | Raw endpoint appearances | Six-month departures | Six-month arrivals | Absolute flow rank |
| --- | ---: | ---: | ---: | ---: |
| 5980.10 | 111,536 | 53,938 | 40,865 | 2 |
| 5980.1 | 13,516 | 0 | 13,516 | 1 |

The two observation ranges overlap from September 1 through December 31, 2025. Each spelling has a single observed label. Combining just these two strings would change +13,073 and −13,516 net departures to −443, ranking 216th by absolute imbalance. This counterfactual keeps every other ID fixed. All published totals retain the source identities.

## Changes over time

One ID had more than one non-null label. On November 3, 2025, 4077.07 changed from Court St & Nelson St (last seen at 14:56) to Court St & Huntington St (first seen at 15:08). No ID showed a span exceeding 0.005° latitude or 0.006° longitude across its monthly role and label centroids. Check registry history to distinguish a rename, relocation or ID reuse. The screen cannot resolve a move within a group or a small shift.

Prioritise registry validation for the extreme net flows. Historical rides omit idle inventory and operator moves. No station shortage or rebalancing effect has been estimated.
