<p align="center"><img src="apps/web/public/reference/mark.svg" alt="Ahanroba" width="64" height="64"></p>

<h1 align="center">Ahanroba</h1>

<p align="center"><strong>Start your next search with people you already know</strong></p>

Ahanroba gives sourcing teams a place to search profiles, keep promising candidates together and remember why someone looked right for a role. Ask AI to draft a personal introduction, then check the details and recipients before outreach.

<p align="center">
<a href="docs/guide/en/features.md"><img src="docs/guide/badges/features.svg" alt="13 Guides" height="28"></a>
<a href="docs/guide/en/interfaces.md#http-operations"><img src="docs/guide/badges/interfaces.svg" alt="155 API" height="28"></a>
<a href="docs/guide/en/agents.md#registered-workflows"><img src="docs/guide/badges/agents.svg" alt="2 Workflows" height="28"></a>
<a href="docs/guide/en/interfaces.md#mcp-tools"><img src="docs/guide/badges/tools.svg" alt="68 MCP tools" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/kubernetes.svg" alt="7 Workloads" height="28"></a>
</p>

<p align="center">
<a href="DEVELOPMENT.md"><img src="docs/guide/badges/python.svg" alt="Python" height="28"></a>
<a href="docs/guide/en/interfaces.md"><img src="docs/guide/badges/fastapi.svg" alt="FastAPI" height="28"></a>
<a href="docs/architecture/system.json"><img src="docs/guide/badges/postgres.svg" alt="PostgreSQL" height="28"></a>
<a href="docs/guide/en/index.md"><img src="docs/guide/badges/web.svg" alt="Next.js" height="28"></a>
</p>

<p align="center">
<a href="docs/guide/en/index.md">Start here</a> · <a href="docs/guide/en/features.md">Features</a> · <a href="docs/guide/en/agents.md">AI agents</a> · <a href="docs/guide/en/deployment.md#deploy-kubernetes">Kubernetes</a> · <a href="docs/guide/en/deployment.md#deploy-infrastructure">OpenTofu &amp; Terraform</a> · <a href="docs/guide/en/interfaces.md">API and MCP</a> · <a href="docs/explore.html">Interactive manual (open from checkout)</a>
</p>

<p align="center">
<a href="docs/guide/en/features.md">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/journey.png">
  <img src="docs/images/journey.gif" alt="Ahanroba workflow. Find qualified profiles → Organize a shortlist → Review a campaign for release" width="100%">
</picture>
</a>
</p>

**1** [Find qualified profiles](docs/guide/en/features.md#topic-search-and-save) · **2** [Organize a shortlist](docs/guide/en/features.md#topic-talent-pools) · **3** [Review a campaign for release](docs/guide/en/features.md#topic-campaign-approval)

### Inside Ahanroba

Build a talent pool you can return to with confidence. Talent pools, sourcing missions and outreach campaigns across the Resana network.

[![Ahanroba home in dark mode](docs/images/resana-dark.png)](docs/guide/en/index.md)

## Start with a real task

### From a candidate search to a campaign shortlist

Find people with customer support experience. Save the filters, inspect duplicate profiles and create a small pool. Draft a message for one recipient first and review both the source and permission to contact them.

**[Review the private Product design pool with ten new people and check who is contactable.](docs/guide/en/features.md#topic-talent-pools)**

![Review the private Product design pool with ten new people and check who is contactable.](docs/images/workspace.png)

### Follow the workflow

<p align="center"><img src="docs/guide/figures/guide-search-and-save.svg" alt="Find qualified profiles" width="624"></p>

| Step | Guide | How to check your work |
| --- | --- | --- |
| 1 | [Find qualified profiles](docs/guide/en/features.md#topic-search-and-save) | Reopen the saved search and check its filters and each profile’s source. |
| 2 | [Organize a shortlist](docs/guide/en/features.md#topic-talent-pools) | Compare the pool count with the shortlist and check who can view it. |
| 3 | [Review a campaign for release](docs/guide/en/features.md#topic-campaign-approval) | Read the exact message and audience. Send it back for changes if either is wrong. |

**[Search the talent bank by name, headline or skill and check contactability.](docs/guide/en/features.md#topic-talent-bank)**

![Search the talent bank by name, headline or skill and check contactability.](docs/images/workflow.png)

> [!TIP]
> **The approved audience excludes suppressed contacts.** Recheck exclusions against the final campaign audience. Review the contact source, delivery window and sender account. Keep the campaign paused if the subscription has expired or a recipient has opted out.

Check both an active subscription and funded seats. Agency requires at least three seats. A seat change adjusts the remaining term by seat-days. Plan allowances belong to the workspace. Without a current subscription, Core returns zero entitlements.

**[Check a designer’s skills, pool membership and résumé source alongside the contact restriction.](docs/guide/en/features.md#topic-talent-bank)**

![Check a designer’s skills, pool membership and résumé source alongside the contact restriction.](docs/images/detail.png)

### Start from the right shortlist

Five of these six pools are empty. Product design has ten people and is marked Only me. If colleagues need to review candidates, create a team pool for the profiles you can share. Check contactability separately before drafting an introduction.

**[Find the populated Product design shortlist among six private pools.](docs/guide/en/features.md#topic-talent-pools)**

![Find the populated Product design shortlist among six private pools.](docs/images/page.png)

## AI agents and human review

<p>
<a href="docs/guide/en/agents.md"><img src="docs/guide/badges/copilot.svg" alt="AI assistant" height="28"></a>
<a href="docs/guide/en/agents.md#access-and-effects"><img src="docs/guide/badges/permissions.svg" alt="Permissions" height="28"></a>
</p>

Open Copilot in the relevant account. Try this request against a record you can inspect.

<p align="center"><img src="docs/guide/figures/ai.svg" alt="Request, assistant and review in Ahanroba" width="624"></p>

> [!NOTE]
> Compare the talent pools I can see in Ahanroba. Suggest which pool to review for a support role and show missing evidence. Keep outreach paused.

Choose **Inspect Ahanroba sourcing pools** in the workflow guide. The registered agent is `resana.hire_copilot`. This sequence uses registered tools. Confirm the selected pool and exclusions after every import. Check prior replies and unsubscribes before approving any outreach. When the allocation is exhausted, wait for renewal or review the plan.

<details>
<summary>Trace the agent’s tool calls</summary>

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Ahanroba
    Person->>Run: ahanroba_pools
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: list_pools
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

</details>

> [!IMPORTANT]
> Check the active account and workspace before confirming a proposal. If a tool stops at a permission or approval step, inspect the saved record before retrying.

[![The Ahanroba AI guide and example request](docs/images/assistant-guide.png)](docs/guide/en/agents.md)

> [!CAUTION]
> A person can appear in more than one pool. Check exclusions again before delivery so a merged profile cannot bring an opted-out contact back into the audience.

**[Check the candidates and due dates for your own open follow-ups and reminders.](docs/guide/en/features.md#topic-daily-follow-ups)**

![Check the candidates and due dates for your own open follow-ups and reminders.](docs/images/context.png)

## System design

Ahanroba keeps saved prospects separate from campaign enrollments. Check the audience, sender and approval before starting outreach. Kadr receives selected profiles for a specific opening. Compare pool activity and Moaref referrals through Core while keeping each source's contact rules.

[![Ahanroba system architecture, components and data flow](docs/images/system-design.png)](docs/images/system-design.svg)

Open the [architecture explorer](docs/architecture/explore.html) in your checkout. Select a service to follow the request, trace a Copilot review or change replica counts to see how Kubernetes resource requests change.

[Open the vector diagram](docs/images/system-design.svg) · [Diagram source](docs/architecture/system.py) · [Components and data paths](docs/architecture/system.json) · [Rendering instructions](docs/architecture/render.md)

<details>
<summary>Trace an individual request</summary>

```mermaid
flowchart LR
  U["Sourcing specialist"] --> W["Search and saved pool"]
  W --> P["Ahanroba API"]
  P --> C["Contact eligibility"]
  C --> S[("A campaign ready for review")]
  U -. "Connected workflow" .-> A["Resana Copilot"]
  A --> G["Core identity and tool policy"]
  G --> P
  A -. "Optional inference" .-> M["Model router"]
  S --> V["Campaigns"]
```

</details>

**155 documented HTTP operations** · **68 MCP tools** · **2 guided workflows** · **13 feature guides**

Use the [interface inventory](docs/guide/en/interfaces.md) to identify the operation and its product. The [interactive reference](apps/web/public/reference/index.html) includes the exported request and response definitions. A registered tool still needs the relevant user's access and an enabled product.

## Install with Docker

<p>
<a href="docs/guide/en/deployment.md#deploy-docker"><img src="docs/guide/badges/docker.svg" alt="Docker Compose" height="28"></a>
</p>

Run these commands in a checkout of this repository with Docker, Compose v2 and Make available. The development target prepares the environment file and selects model names. It needs access to the free model catalogue. Check the search stores and use a private pool of authorized sample profiles before enabling any campaign.

```bash
set -eu
make models
make dev
```

Open [the development site](http://localhost:3000). Reserve the published host ports `2525`, `3000`, `8000`, `8025`, `8090`, `8333` when running the complete development stack. Use the same Compose project when reading the logs.

```bash
docker compose ps
docker compose logs --tail=60 web api search search-worker agent
```

[Deployment guide](docs/guide/en/deployment.md) · [First workflow](docs/guide/en/features.md) · [Developer setup](DEVELOPMENT.md)

## Kubernetes and Helm

<p>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/helm.svg" alt="Helm" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/kubernetes.svg" alt="Ahanroba Helm chart and 7 workloads" width="624"></p>

The [ahanroba chart](deploy/helm/ahanroba/Chart.yaml) describes 7 application components. Inspect its [values](deploy/helm/ahanroba/values.yaml) and render a preview before selecting an environment.

```bash
set -eu
umask 077
chart=deploy/helm/ahanroba
helm lint "$chart"
preview=$(mktemp)
helm template ahanroba "$chart" --namespace resana > "$preview"
grep '^kind:' "$preview" | sort | uniq -c
printf 'Review %s locally\n' "$preview"
```

| Chart key | Enabled | Replicas | CPU request | Memory request | Autoscaling |
| --- | --- | --- | --- | --- | --- |
| `components.web` | Yes | 3 | 100m | 192Mi | HPA 3–10 |
| `components.api` | Yes | 3 | 250m | 320Mi | HPA 3–20 |
| `components.api-worker` | Yes | 2 | 200m | 256Mi | KEDA 2–10 |
| `components.search` | Yes | 2 | 250m | 384Mi | HPA 2–12 |
| `components.search-worker` | Yes | 1 | 200m | 256Mi | KEDA 1–8 |
| `components.import` | Yes | 1 | 500m | 512Mi | KEDA 1–12 |
| `components.agent` | Yes | 1 | 250m | 320Mi | KEDA 1–6 |

At the chart minimum, 13 application pods request 2.9 CPU cores and 3,904 MiB of RAM. [Compare replica counts](docs/explore.html?lang=en#kubernetes) in the downloaded guide and export the estimate as JSON.

The table shows requests per replica and the chart’s autoscaling range. A dash means the value is unspecified. KEDA workloads require its operator and event sources.

> [!WARNING]
> Allow capacity for data services, system pods and overlapping replicas during a rollout. Keep cluster credentials and production values out of the checkout.

Separate import lag from search latency. Trace an allowed profile from the import worker to a pool and search result. If records exist but are invisible, inspect indexing progress and pool visibility before importing the same file again.

## Ansible release checks

<p>
<a href="docs/guide/en/deployment.md#deploy-ansible"><img src="docs/guide/badges/ansible.svg" alt="Ansible" height="28"></a>
</p>

Use [the release playbook](deploy/ansible/release.yml) from the product checkout. The initial check leaves the cluster unchanged. Prepare an absolute, private values file for your target environment.

```bash
python3.13 -m venv .release-venv
. .release-venv/bin/activate
python -m pip install ansible==13.8.0
ansible-galaxy collection list kubernetes.core
helm version --short
ansible-playbook -i localhost, deploy/ansible/release.yml --check
```

[Review values, rollout and recovery](docs/guide/en/deployment.md) before enabling an install. Choose a single owner for a release. Check the existing state before switching tools.

## OpenTofu, Terraform and GitOps

<p>
<a href="docs/guide/en/deployment.md#deploy-infrastructure"><img src="docs/guide/badges/tofu.svg" alt="OpenTofu" height="28"></a>
<a href="deploy/cloud/preview/main.tf"><img src="docs/guide/badges/terraform.svg" alt="Terraform" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-vagrant"><img src="docs/guide/badges/vagrant.svg" alt="Vagrant" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-flux"><img src="docs/guide/badges/flux.svg" alt="Flux GitOps" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/infrastructure.svg" alt="OpenTofu, Helm and Terraform" width="624"></p>

Compare a local render of the ahanroba chart with the Helm provider. Install Python 3.10+, Helm 3 and one of the two supported engines. Pick one command and set the preview Kubernetes version to match your target.

```bash
python3 deploy/cloud/run.py preview tofu --kube-version 1.35.0
python3 deploy/cloud/run.py preview terraform --kube-version 1.35.0
```

The sample chart renders **60 Kubernetes objects** without test hooks. Open the [OpenTofu guide](docs/explore.html?lang=en&engine=tofu#infrastructure) or [Terraform guide](docs/explore.html?lang=en&engine=terraform#infrastructure) in the checkout to compare the JSON counts, then review the plan with the release owner.

| Path | What it does |
| --- | --- |
| [OpenTofu and Terraform](deploy/cloud/preview/main.tf) | Compare resources by kind with a provider plan. The preview has no writable release. |
| [Remote state](deploy/cloud/release/main.tf) | Prepare a separate stage, review the Kubernetes namespace and lock state before applying a plan. |
| [Vagrant lab](deploy/cloud/Vagrantfile) | Package the chart at HEAD. Compare both engines in an isolated Ubuntu or Debian guest. |
| [Flux GitOps](deploy/cloud/run.py) | Generate a suspended HelmRelease for a reviewed Git source and a namespace-scoped values Secret. |

### Verify a release from GitHub and GHCR

<p>
<a href="docs/releases.md"><img src="docs/guide/badges/ghcr.svg" alt="GHCR" height="28"></a>
<a href=".github/workflows/release.yml"><img src="docs/guide/badges/signatures.svg" alt="Signatures" height="28"></a>
</p>

[Download the release package](https://github.com/resana-ai/ahanroba/releases) · [Browse GitHub Packages](https://github.com/orgs/resana-ai/packages)

Before rolling out Ahanroba, match the signed container images to the Helm chart and Git commit. The [release guide](docs/releases.md) lists the image paths, checksums and verification commands.

[Follow the release, VM and GitOps instructions](docs/guide/en/deployment.md) · [Explore the interactive guide](docs/explore.html#infrastructure)

## Explore the guides

[![Ahanroba interactive manual in dark mode](docs/images/manual-dark.png)](docs/explore.html)

Open `docs/explore.html` from the checkout in your browser. Select a numbered part of the illustration, search for a feature with **Ctrl+K** and follow its links to the relevant API and agent tools. The Markdown editions work directly in the repository.

[English guides](docs/guide/en/index.md) · [Workflow steps](docs/guide/en/agents.md) · [API inventory](docs/guide/en/interfaces.md)

[Docker Compose](docs/guide/en/deployment.md#deploy-docker) · [Helm](docs/guide/en/deployment.md#deploy-kubernetes) · [Ansible](docs/guide/en/deployment.md#deploy-ansible) · [OpenTofu and Terraform](docs/guide/en/deployment.md#deploy-infrastructure) · [Vagrant](docs/guide/en/deployment.md#deploy-vagrant) · [Flux](docs/guide/en/deployment.md#deploy-flux)
