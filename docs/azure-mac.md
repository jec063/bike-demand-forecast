# Mac walkthrough · local testing and optional Azure reference

**For this project, follow the [offline exercise](azure.md#reproduce-offline) and optionally [run Azurite](#optional-blob-emulator).** Skip registration, Azure CLI setup and all live procedures. The account and deployment notes below are retained for possible future use.

These instructions were prepared on Linux. macOS execution, student eligibility, cloud access, deployment and charges remain unverified. Keep credentials and identity details on your device.

## 1. Choose a route

- **No subscription** — stay with the [offline exercise](azure.md) or local Azurite below. Both use synthetic data. An instructor-managed sandbox is another option only if your school grants storage and deployment access.
- **[Azure for Students](https://azure.microsoft.com/en-us/free/students/)** — the [offer terms](https://azure.microsoft.com/en-us/pricing/offers/ms-azr-0170p/) require age 18+, full-time attendance at an accredited degree-granting two- or four-year institution and academic email verification. MOOCs and professional training alone do not qualify. One offer per eligible customer, subject to availability. Microsoft advertises USD 100 for 12 months on eligible services, no credit card, with annual renewal while eligible. Unused credit expires. Expect service disablement on exhaustion or expiry without valid renewal or upgrade. Save a local copy first.
- **UC San Diego** — check the Azure portal Subscriptions page for an existing enabled educational subscription. If you independently decide to register, use the student page and your UCSD academic address to verify. An academic login alone proves neither eligibility nor an active subscription. If blocked, contact campus IT or Microsoft education support about verification, tenant restrictions and allowed regions. Check the actual balance, expiry, quotas and policy in your own account. Stop if prompted for payment or upgrade.
- **[General free account](https://azure.microsoft.com/en-us/pricing/offers/ms-azr-0044p/)** — eligible new customers receive USD 200 for 30 days. Requires a phone and credit or non-prepaid debit card in the US, with possible temporary authorization. Continuing afterward requires switching to pay-as-you-go. Skip this option here.

Keep the [spending limit](https://learn.microsoft.com/en-us/azure/cost-management-billing/manage/spending-limit) enabled if available. Some products such as third-party Marketplace purchases can be outside its protection. A [budget](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-acm-create-budgets) sends delayed notifications and cannot stop usage. Never assume a free allowance. Review the [estimate](../reports/azure-costs.md) before deciding.

## 2. Prepare the Mac without cloud access

With [Homebrew](https://brew.sh/) installed, run from the repository root. `uname` identifies your chip. Use native arm64 Terminal on Apple Silicon. If brew is missing from PATH use `eval "$(/opt/homebrew/bin/brew shellenv)"` on Apple Silicon or substitute `/usr/local/bin/brew` on Intel. Recreate the virtual environment if you switch architectures.

```sh
uname -m
brew install python@3.12 azure-cli
az version
az bicep install
mkdir -p build
az bicep build --file infra/main.bicep --outfile build/main.json
az bicep build-params --file infra/dev.bicepparam --outfile build/dev.json
```

This installs the [Azure CLI](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli-macos) and Bicep compiler, then generates local ARM JSON. The parameter example uses a documentation-only IP and grants nobody access. Bicep keeps the group, storage and RBAC in one Azure-native deployment without a separate state backend. Complete the [offline exercise](azure.md#reproduce-offline) to install Python packages and generate `../tiny`.

### Optional Blob emulator

Install Node with `brew install node` if necessary. In a separate terminal from the project root, install the pinned emulator outside Git and start its loopback Blob service. API version checking is disabled for this SDK combination.

```sh
npm install --prefix ../emu azurite@3.38.0
../emu/node_modules/.bin/azurite-blob --silent --skipApiVersionCheck --location ../azdata
```

In the activated Python terminal, load the published emulator configuration directly from its installed README. Use a new disposable container. The guard prevents attempting setup when extraction fails.

```sh
unset LAKE_ENDPOINT BIKE_APPROVED_AZURE_TEST
export AZURITE_CONNECTION_STRING="$(grep '^DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;' ../emu/node_modules/azurite/README.md | head -1)"
export LAKE_CONTAINER=bikefixture
test -n "$AZURITE_CONNECTION_STRING" && python -c 'from lake.storage import Blob; Blob().client.create_container()'
python -m unittest discover -s tests -v
python -m lake.cloud --root ../tiny --backend azurite sync demo 2030-01
python -m lake.cloud --root ../tiny --backend azurite verify demo
unset AZURITE_CONNECTION_STRING LAKE_CONTAINER
```

Stop Azurite with Control-C. Retain the directory for reruns or discard only the disposable emulator files. This tests Blob semantics locally. It cannot establish Entra, DFS or billing behavior.

## 3. Manual account checks

Proceed only with a subscription you are authorized to use. Sign in privately through the browser, list subscriptions, choose one by ID, confirm the active context and check Storage registration. Replace uppercase placeholders locally. Never share CLI tokens, screenshots of codes or account output.

```sh
az login
az account list --output table
az account set --subscription 'SUBSCRIPTION_ID'
az account show --query '[name,state,tenantId]' -o table
az provider show --namespace Microsoft.Storage --query registrationState -o tsv
az group exists --name rg-bike-lake-dev
```

Stop if the group exists, Storage is unregistered, West US 2 is restricted, or subscription and cost visibility are uncertain. Ask the subscription administrator to resolve prerequisites. Check Cost Management + Billing for available credit and set a small subscription budget alert where supported.

The deployment operator needs subscription deployment and group creation rights, storage management permissions and, for grants, `Microsoft.Authorization/roleAssignments/write` at the relevant scope. A subscription Contributor alone cannot assign roles. Prefer an administrator running deployment over elevating a student. Management rights alone do not grant OAuth access to files. Grant [Storage Blob Data Reader](https://learn.microsoft.com/en-us/azure/storage/blobs/data-lake-storage-access-control-model) on `lake` for reads. The optional Storage Blob Data Contributor grant also permits deletion. Limit its duration. Broader inherited roles remain effective. ACL-only access needs traversal on parent directories and suitable file/directory permissions. ACLs cannot narrow a sufficient RBAC grant.

## 4. Stop for explicit authorization

**Everything below is a proposed live procedure.** Obtain approval for the subscription, region, storage, temporary role, firewall rule, data operations and cleanup before running it. Even inspections can generate transactions. No live command below was run for this milestone.

Use your public outbound IPv4 from your network administrator, never a private LAN address. Resolve your Entra user object ID. Check the preview for only the dedicated group, standard LRS Hot account with hierarchical namespace, service, private filesystem and intended grant. The template uses Microsoft-managed encryption, HTTPS, TLS 1.2 minimum, no shared keys or anonymous blobs, and one IP exception on a default-deny public endpoint. It does not provision Private Link. Account names are deterministic and globally unique availability must be checked. Keep `expireStaging=false`. Enabling it allows lifecycle removal of block blobs older than seven days under `lake/staging/` only.

```sh
MY_IP='PUBLIC_IPV4'
ME="$(az ad signed-in-user show --query id -o tsv)"
bike_deployment() {
  az deployment sub "$1" --name bike7c-dev --location westus2 \
    --template-file infra/main.bicep --parameters environment=dev region=westus2 \
    allowedIPv4="$MY_IP" principalId="$ME" allowWrite=true expireStaging=false
}
bike_deployment what-if
```

If the ID is empty, preview fails or changes are unexpected, stop. For a reader-only deployment set `allowWrite=false` before preview and omit all write steps. Incremental deployments do not revoke previous grants. Remove temporary grants explicitly in IAM or delete the dedicated group.

After approving the preview, create the resources and read the generated account name. Set the filesystem, DFS endpoint and CLI credential mode. The first check validates syntax locally. The second lists snapshot metadata with an actual token.

```sh
bike_deployment create
ACCOUNT="$(az deployment sub show --name bike7c-dev --query properties.outputs.account.value -o tsv)"
unset AZURITE_CONNECTION_STRING
export LAKE_CONTAINER=lake LAKE_IDENTITY=cli
export LAKE_ENDPOINT="https://${ACCOUNT}.dfs.core.windows.net"
bike_azure() { python -m lake.cloud --root ../tiny --backend gen2 "$@"; }
bike_azure config
bike_azure auth
```

For 403 errors check tenant, data role, propagation delay, network IP and both DFS and Blob endpoint reachability. Check Portal Networking after a VPN change. Do not enable shared keys or open all networks to resolve it. For 404 check the account and filesystem. For a name collision choose an unused name and preview again.

## 5. Smallest live experiment

Preview five synthetic January Gold files. Inspect planned bytes and conflicts before uploading. Repeat once for zero writes, list the snapshot, verify it against the original, then restore into a new folder.

```sh
bike_azure sync tiny01 2030-01 --layers gold --dry-run
bike_azure sync tiny01 2030-01 --layers gold --allow-write
bike_azure sync tiny01 2030-01 --layers gold --allow-write
bike_azure inspect
bike_azure verify tiny01
bike_azure restore tiny01 ../azure-restored
```

A separately authorized integration test can write another unique snapshot using `BIKE_APPROVED_AZURE_TEST=write-demo python -m unittest discover -s tests -p test_cloud.py -k test_real_gen2 -v`. Keep this variable unset in normal shells and CI.

In Portal capture genuine evidence of HNS enabled, anonymous access disabled, the lake container's `objects` and `snapshots` paths, the scoped role, the zero-write rerun and the matching restore counts. Use Entra authorization for browsing. Under Monitoring → Metrics inspect Transactions by API and response type, Used capacity and Egress. Compare UTC audit times with metrics. Review Cost Analysis filtered to the group and Storage, then recheck later for delayed charges. Redact identity, subscription, tenant, IP and account details before sharing. Do not keep resources running solely for screenshots.

## 6. Cleanup

Confirm the subscription again and inspect every resource. Delete only if the group is dedicated, all required data is saved locally and deletion is approved. The second command asks for confirmation and waits. The final group check should return false. Recheck Cost Analysis afterward. Sign out of the CLI when finished.

```sh
az account show --query name -o tsv
az resource list --resource-group rg-bike-lake-dev -o table
az group delete --name rg-bike-lake-dev
az group exists --name rg-bike-lake-dev
az logout
```
