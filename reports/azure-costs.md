# What would a Gen2 round trip cost?

**Planning estimate, USD, West US 2, standard Hot LRS, public internet from the US.** No account discounts, credits, taxes or live invoices. Prices checked against Microsoft's [Retail Prices API](https://learn.microsoft.com/en-us/rest/api/cost-management/retail-prices/azure-retail-prices) in the 7C run on 2026-12-29 UTC. Recheck before approving a deployment.

| Selection | Local bytes | Files + indexes | Writes | Reads | Lists | Capacity per month | One day total | 30 days total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A · Synthetic January Gold | 4,962 | 5 + 1 | 66 | 12 | 2 | $0.0000012 | $0.00045 | $0.00045 |
| B · February 2026 Silver and Gold | 52,358,019 | 8 + 1 | 109 | 38 | 2 | $0.00090 | $0.00077 | $0.00164 |
| C · All active partitions | 5,050,166,031 | 72 + 2 | 2,007 | 2,534 | 4 | $0.08654 | $0.01727 | $0.10093 |

The complete lake comprises approximately 4.20 GB Bronze archives, 779 MB Silver and 73 MB Gold. Exact measured bytes include local manifests. Select September 2025 through February 2026 for all layers and March 2026 separately for Bronze and Silver. March provides adjacent-month inputs. The February case uses actual partitions rather than a monthly average.

## Recalculate

```sh
curl -GsS 'https://prices.azure.com/api/retail/prices' \
  --data-urlencode "\$filter=armRegionName eq 'westus2' and serviceName eq 'Storage' and skuName eq 'Hot LRS'" \
  -o retail.json
```

Select consumption meters for **Azure Data Lake Storage Gen2 Hierarchical Namespace**. Use tier zero Hot LRS Data Stored at $0.0184 per GiB-month, Hot Write Operations at $0.065 per 10,000 and Hot Read Operations at $0.0052 per 10,000. See [Gen2 pricing and operation definitions](https://azure.microsoft.com/en-us/pricing/details/storage/data-lake/) and [bandwidth rates](https://azure.microsoft.com/en-us/pricing/details/bandwidth/).

- Reserve 64 KiB per new index. Monthly capacity = (local bytes + 65,536 × indexes) ÷ 1,073,741,824 × 0.0184. Prorate by days ÷ 30.
- Model **one** initial upload, new-object readback and one restore in either window. Round each file up to 4 MiB units separately and add one unit per index. Totals are 6, 19 and 1,267 units. Count two reads per unit and one write per unit plus a planning allowance of ten writes per file or index for directory attempts, creation and commit overhead. Two one-page Blob inventory lists per snapshot are budgeted at the higher write rate. DFS listing may instead use read pricing.
- Transactions = ((writes + lists) × 0.065 + reads × 0.0052) ÷ 10,000. Add once to prorated capacity. These are estimates. Mixed Blob and DFS APIs, multipart upload, retries, paging, rounding and retained versions can change actual charges. Additional CLI checks, Portal browsing and a separate full verify add operations.
- Hot retrieval and ingress assumed free. Outbound data for two copies is approximately 0.00014, 0.105 and 10.1 GB respectively including reserved metadata. Assume sufficient unused capacity within the first 100 GB/month free internet egress allowance. If exhausted, add applicable regional egress charges for every excess GB, including further verification downloads.
- LRS keeps local replicas only. No cross-region transfer or secondary account. Use local JSON and built-in platform metrics. No paid diagnostic export, Log Analytics, private endpoints, paid alerts or compute are included. Enabling them requires a separate estimate. Avoid optional paid security trials.

**Current plan** — use local storage and Azurite only. These hypothetical estimates are retained for future reference. The extra verification and rerun in the [walkthrough](../docs/azure-mac.md) are outside the modeled single round trip. A budget is a notification, never a guaranteed cap. Check actual spend after reporting catches up.
