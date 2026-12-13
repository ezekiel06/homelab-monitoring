# homelab-monitoring

This repo holds the Helm settings and run steps for monitoring Zeke's single-node k3s cluster, which runs inside WSL Ubuntu, using the prometheus-community **kube-prometheus-stack** chart, pinned to **96.2.1**. Zeke runs every helm/kubectl command himself from README.md. Claude only edits files.

**Status (2026-12-12):** the repo is pushed to `origin` = https://github.com/ezekiel06/homelab-monitoring.git. PR #1 (WSL mount fix) is merged into `main`, and both CI jobs (`gitleaks`, `render`) pass there. The chart is installed and running on Zeke's cluster.

## Start here

| Path | Responsibility |
|---|---|
| `values.yaml` | **Entry point.** Holds only what differs from the chart's defaults. |
| `README.md` | Numbered steps Zeke runs in his Ubuntu window (install `:51`, access `:98`, TaskForge dashboard `:123`, upgrade `:197`, uninstall `:221`, troubleshooting `:241`). |
| `.github/workflows/ci.yml` | `gitleaks` job + `render` job (helm template + output checks) + `dashboards` job |
| `.pre-commit-config.yaml` | gitleaks v8.30.1 hook (same version as CI) |
| `dashboards/*.yaml` | Grafana dashboards as ConfigMaps (label `grafana_dashboard: "1"`, ns `monitoring`). Zeke applies with `kubectl apply -f`; not part of the Helm release. |
| `.github/scripts/check_dashboards.py` | CI `dashboards` job: YAML/ConfigMap/label/JSON checks, no stray `.json`, data sources only `prometheus`/`alertmanager`/built-ins, no Grafana-assigned metadata. |

Most-touched spots:
- Grafana password source: `values.yaml:73` (`grafana.admin.existingSecret: grafana-admin`)
- Retention/disk: `values.yaml:38` (3d, 4GiB) and `values.yaml:50` (5Gi PVC)
- Chart version pin: `.github/workflows/ci.yml:17` **and** `README.md:87` (and the upgrade command in README). CI step `ci.yml:53` fails if they differ.
- Rendered-output assertions: `.github/workflows/ci.yml:64`

## Invariants & gotchas

- **Claude never runs helm or kubectl** for this repo. Zeke runs them. README steps must say when to press Enter.
- **No password in git, ever.** Grafana reads the Secret `grafana-admin` (keys `admin-user`, `admin-password`), which Zeke creates by hand (README Install step 3). Never set `grafana.adminPassword`. With `existingSecret` set, the Grafana subchart renders no admin Secret of its own (gate in `charts/grafana/templates/secret.yaml:1` of the chart); CI asserts this.
- **Port-forward only.** All Services stay ClusterIP and there's no Ingress or HTTPRoute. CI fails on Ingress, HTTPRoute, NodePort or LoadBalancer. k3s ships Traefik and ServiceLB, so any of those would really be exposed.
- `fullnameOverride: kps` (`values.yaml:19`) fixes the object names that README's port-forwards depend on: `svc/kps-grafana` (port 80), `svc/kps-prometheus` (9090). Grafana's name comes from release name `kps`, not the override. Renaming the release breaks the README.
- k3s doesn't publish controller-manager, scheduler or kube-proxy metrics where the chart looks, and single-server k3s has no etcd, so these are disabled (`values.yaml:26`). Disabling them also drops their alert rules (rule templates check `.enabled`).
- Grafana has no persistence (chart default). UI-made users and settings are lost when its pod restarts. Dashboards come from ConfigMaps, so they survive.
- Dashboards are Grafana **v2 resource format** (`apiVersion: dashboard.grafana.app/v2`, Grafana 13 export); uid = `metadata.name` (taskforge: `ad4qn7g`). Keep only `metadata.name`: resourceVersion, `deprecatedInternalID`, createdBy etc. are Grafana-assigned. Grafana 13's sidecar loads this v2 file (confirmed on Zeke's cluster 2026-12-13). Export path: download icon on the right edge → **Export as code** → **Download file** (not "Export as JSON").
- Data sources are referenced by the chart's fixed uid `prometheus` (`grafana.sidecar.datasources.uid`, also the default data source). Never commit an auto-generated data source uid.
- Sidecar provider has `allowUiUpdates: false`: provisioned dashboards can't be saved from the UI. Changes go: UI edit → export → into the YAML → `kubectl apply` (README "TaskForge dashboard").
- To add a dashboard Zeke saved in the UI: just apply the ConfigMap with the same uid; the file takes over the UI copy, so only one exists. Deleting the UI copy first is not possible ("provisioned dashboard cannot be deleted").
- `retentionSize` (4GiB) must stay below the PVC size (5Gi) so the disk never fills.
- Helm does not upgrade CRDs. A major chart bump needs the chart's UPGRADE.md steps.
- CI's gitleaks job runs the binary over full history, not gitleaks-action, because the action errors on a repo's first push (no parent commit). The binary download is SHA-256 checked.
- On this PC, the Claude Code safety check blocked running a downloaded gitleaks binary. Secret scanning is CI's job, plus Zeke's optional pre-commit hook.

## Architecture & key decisions

- Prometheus gets a 5Gi PVC from k3s's default `local-path` storage class (no `storageClassName` set), so metrics survive a pod restart. Rejected: emptyDir, because restarts lose data.
- GitHub Actions are pinned to commit SHAs (Zeke's preferred style, the same as agentic-python-template): checkout v7.0.1, azure/setup-helm v5.1.0. CI uses Helm v4.3.3.
- Alertmanager is left enabled with small resources, but it has no receivers configured.
- Chart version came from the official index (https://prometheus-community.github.io/helm-charts/index.yaml), with the digest verified. Look up new versions there; never guess.

## Config & run

README.md is the source of truth. The core commands (Zeke runs these, in WSL, from `/mnt/c/Users/zekeh/Projects/homelab-monitoring`):

```bash
helm install kps prometheus-community/kube-prometheus-stack --version 96.2.1 --namespace monitoring --values values.yaml --wait --timeout 10m
helm upgrade kps prometheus-community/kube-prometheus-stack --version 96.2.1 --namespace monitoring --values values.yaml --wait --timeout 10m
kubectl -n monitoring port-forward svc/kps-grafana 3000:80        # http://localhost:3000
kubectl -n monitoring port-forward svc/kps-prometheus 9090:9090   # http://localhost:9090
```

## Current state / in progress

- Grafana's limits are raised to cpu 2 / 768Mi on branch `fix/grafana-resources`. The old 500m CPU limit was hit: `kubectl top` showed 501m, with 9–12s page loads and timeouts. The new limits take effect only after a merge and Zeke runs README's Upgrade steps. Next: confirm the page loads are fast afterwards.
- Not confirmed on the real cluster: whether the local-path PVC binds, and whether the other components' resource limits are enough.
- node-exporter's "not a shared or slave mount" failure on WSL has a fix in README's Troubleshooting section: `mount --make-rshared /` plus a systemd unit called `make-rshared.service`. Zeke confirmed the unit works after a WSL restart. Use this fix. Don't turn off `hostRootFsMount`.
- TaskForge dashboard ConfigMap is merged (PR #3) and applied on Zeke's cluster; Grafana shows one "taskforge health", loaded from the file.
- Offered but not chosen: disabling Alertmanager or configuring receivers; Grafana persistence; Renovate/Dependabot; a README step for changing the Grafana password.
