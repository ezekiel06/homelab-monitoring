# homelab-monitoring

Monitoring for the single-node k3s cluster that runs inside WSL Ubuntu:
Prometheus (collects metrics), Grafana (dashboards) and Alertmanager, all from
the prometheus-community **kube-prometheus-stack** Helm chart, pinned to
version **96.2.1**.

- Settings: [`values.yaml`](values.yaml) — sized for one small node, keeps 3 days of metrics.
- The Grafana admin password lives only in the cluster, in a Secret you create
  yourself (Install step 3). It is never written to this repo.
- Grafana and Prometheus are reachable only from this PC, through
  `kubectl port-forward` (see [Access](#access)).

## How to run the commands

Open your **Ubuntu** window. For every command below: type it (or paste it
with right-click), then **press Enter**. Wait until the `$` prompt comes back
before typing the next one, unless the step says otherwise.

## Before you start (one time)

1. Go to this folder:
   ```bash
   cd /mnt/c/Users/zekeh/Projects/homelab-monitoring
   ```
   Press Enter.
2. Check that kubectl can reach the cluster:
   ```bash
   kubectl get nodes
   ```
   Press Enter. You should see one node with STATUS `Ready`.
3. Check that Helm is installed and can reach the cluster:
   ```bash
   helm list --all-namespaces
   ```
   Press Enter. A table header (maybe with no rows) means it works.
   - If it says `helm: command not found`, install Helm using the official
     guide at https://helm.sh/docs/intro/install/ and come back to this step.
   - If it says `Kubernetes cluster unreachable`, Helm can't find k3s's login
     file. Run these four lines, pressing Enter after each one
     (the `sudo` line asks for your Ubuntu password; type it and press Enter —
     nothing shows while you type):
     ```bash
     mkdir -p ~/.kube
     sudo cat /etc/rancher/k3s/k3s.yaml > ~/.kube/config
     chmod 600 ~/.kube/config
     echo 'export KUBECONFIG=$HOME/.kube/config' >> ~/.bashrc && export KUBECONFIG=$HOME/.kube/config
     ```
     Then repeat this step.

## Install

1. Tell Helm where the chart comes from:
   ```bash
   helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
   ```
   Press Enter. Then:
   ```bash
   helm repo update
   ```
   Press Enter.
2. Create the `monitoring` namespace:
   ```bash
   kubectl create namespace monitoring
   ```
   Press Enter.
3. Create the Grafana admin password Secret. Choose a password first.
   1. Type this and press Enter:
      ```bash
      read -rsp 'Grafana admin password: ' GF_PASS; echo
      ```
      It asks for the password. Type it (nothing shows while you type — that
      is normal) and press Enter.
   2. Type this and press Enter:
      ```bash
      kubectl -n monitoring create secret generic grafana-admin --from-literal=admin-user=admin --from-literal="admin-password=$GF_PASS"
      ```
      It should say `secret/grafana-admin created`.
   3. Forget the password from this window — type this and press Enter:
      ```bash
      unset GF_PASS
      ```
   The password is now stored only in the cluster. Your login name is `admin`.
4. Make sure you are still in this folder (Before you start, step 1), then
   install the chart:
   ```bash
   helm install kps prometheus-community/kube-prometheus-stack --version 96.2.1 --namespace monitoring --values values.yaml --wait --timeout 10m
   ```
   Press Enter. This can take several minutes; wait for the `$` prompt.
   It ends with `STATUS: deployed`.
5. Check everything is running:
   ```bash
   kubectl -n monitoring get pods
   ```
   Press Enter. Every pod should show `Running`. If some say
   `ContainerCreating`, wait a minute, then repeat this step.

## Access

Each port-forward keeps running in its window until you stop it. While it
runs, the window shows `Forwarding from 127.0.0.1:...` and the prompt does not
come back — that is normal. To stop it, click the window and press **Ctrl+C**.

1. **Grafana** — in an Ubuntu window:
   ```bash
   kubectl -n monitoring port-forward svc/kps-grafana 3000:80
   ```
   Press Enter and leave the window open. In your Windows browser, open
   http://localhost:3000 and log in as `admin` with the password from
   Install step 3. Dashboards are under **Dashboards** in the left menu.
2. **Prometheus** — open a *second* Ubuntu window:
   ```bash
   kubectl -n monitoring port-forward svc/kps-prometheus 9090:9090
   ```
   Press Enter and leave the window open. In your browser, open
   http://localhost:9090.
3. Forgot the Grafana password? Show it with:
   ```bash
   kubectl -n monitoring get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d; echo
   ```
   Press Enter.

## TaskForge dashboard

The "taskforge health" dashboard lives in this repo as
[`dashboards/taskforge-health.yaml`](dashboards/taskforge-health.yaml): a
ConfigMap with the label `grafana_dashboard: "1"`. Grafana's dashboard helper
(the "sidecar") notices any ConfigMap with that label and loads it into
Grafana by itself, usually within a minute. Nothing in `values.yaml` changes,
so no `helm upgrade` is needed.

**Why delete the copy you saved in the UI first:** the file uses the same
dashboard uid (`ad4qn7g`) as the copy you saved in Grafana. Removing your copy
first means there is only ever one "taskforge health": the one from this repo.
Keeping the same uid means old links and bookmarks to it keep working.
The file was exported on 2026-12-13. If you changed the dashboard in Grafana
after that, export it again first (see [Change it later](#change-it-later)),
or those changes are lost.

### Add it (one time)

1. Open Grafana (Access, step 1) and go to **Dashboards**. Open
   **taskforge health**.
2. Delete your UI copy: click **Edit**, then **Settings**, then
   **Delete dashboard**, and confirm. If Dashboards has a
   **Recently deleted** page and taskforge health shows there, delete it
   permanently there as well.
3. In an Ubuntu window, go to this folder (Before you start, step 1), then:
   ```bash
   kubectl apply -f dashboards/taskforge-health.yaml
   ```
   Press Enter. It should say
   `configmap/taskforge-health-dashboard created`.
4. Wait a minute, then reload the **Dashboards** page in your browser. You
   should see **taskforge health** listed once. Open it: you should see five
   panels: Postgres Up, App Up, Restarts (last 24h), Memory and CPU.
   Grafana marks it as provisioned, so the **Save** button won't save changes.
   That's expected (see below).
5. Not there after two minutes? Show the helper's recent messages:
   ```bash
   kubectl -n monitoring logs deploy/kps-grafana -c grafana-sc-dashboard --tail=20
   ```
   Press Enter. It should mention `taskforge-health.json`. Then show
   Grafana's own messages about loading dashboards:
   ```bash
   kubectl -n monitoring logs deploy/kps-grafana -c grafana | grep -i provisioning.dashboard | tail -20
   ```
   Press Enter. Copy what both commands print and ask Claude to look at it.

### Change it later

Grafana won't save changes to this dashboard from the browser. The file in
this repo is the only source, so a change goes through the file:

1. In Grafana, open **taskforge health**, click **Edit** and make your
   changes. Don't leave the page yet.
2. Export it the same way you made `taskforge-health.json`
   (**Export** → **Export as JSON**), and save the file into this repo's
   `dashboards` folder as `taskforge-health.json`.
3. Ask Claude to put the new export into `dashboards/taskforge-health.yaml`
   and delete the `.json`. CI fails if a loose `.json` is left in
   `dashboards/`, and it also checks the YAML.
4. After that change is merged, go to this folder in an Ubuntu window and run:
   ```bash
   kubectl apply -f dashboards/taskforge-health.yaml
   ```
   Press Enter. It should say
   `configmap/taskforge-health-dashboard configured`. Wait a minute and
   reload the dashboard in your browser.

### Remove it

```bash
kubectl delete -f dashboards/taskforge-health.yaml
```
Press Enter. It says `configmap "taskforge-health-dashboard" deleted`, and
the dashboard disappears from Grafana within a minute or two.

## Upgrade

Use this after changing `values.yaml`.

1. Go to this folder (Before you start, step 1).
2. Refresh the chart list:
   ```bash
   helm repo update
   ```
   Press Enter.
3. Apply the change:
   ```bash
   helm upgrade kps prometheus-community/kube-prometheus-stack --version 96.2.1 --namespace monitoring --values values.yaml --wait --timeout 10m
   ```
   Press Enter and wait for the `$` prompt. It ends with `STATUS: deployed`.
4. Check the pods as in Install step 5.

Moving to a **newer chart version** is a separate job: the version number
must change in this README *and* in `.github/workflows/ci.yml` (CI fails if
they differ), and a new major version (e.g. 96 → 97) can need manual steps
listed in the chart's
[UPGRADE.md](https://github.com/prometheus-community/helm-charts/blob/main/charts/kube-prometheus-stack/UPGRADE.md).
Helm does not update the chart's CRDs on upgrade.

## Uninstall

1. Remove the chart:
   ```bash
   helm uninstall kps --namespace monitoring
   ```
   Press Enter.
2. *(Optional — deletes all stored metrics and the Grafana password Secret.)*
   Remove the namespace and everything left in it:
   ```bash
   kubectl delete namespace monitoring
   ```
   Press Enter. It can take a minute.
3. *(Optional — only if nothing else on the cluster uses Prometheus Operator.)*
   Helm leaves the chart's custom resource types (CRDs) behind. Remove them:
   ```bash
   kubectl get crd -o name | grep monitoring.coreos.com | xargs kubectl delete
   ```
   Press Enter.

## Troubleshooting

### node-exporter won't start on WSL: "not a shared or slave mount"

**What you see:** in `kubectl -n monitoring get pods`, the
`kps-prometheus-node-exporter-...` pod is stuck in `CreateContainerError`, and
its events say:

```
path "/" is mounted on "/" but it is not a shared or slave mount
```

**Why:** node-exporter reads the node's disks through a mount of `/`, and
that needs `/` to be a *shared* mount. WSL doesn't set it up that way.

**Fix:** step 1 fixes it right now. Steps 2–4 make the fix come back by
itself every time WSL starts, before k3s starts. This has been confirmed to
work after a WSL restart.

1. Fix it for now (asks for your Ubuntu password; type it and press Enter —
   nothing shows while you type):
   ```bash
   sudo mount --make-rshared /
   ```
   Press Enter.
2. Create a small startup service that does the same thing on every start.
   Copy the **whole** block below, paste it with right-click, then press
   Enter once:
   ```bash
   sudo tee /etc/systemd/system/make-rshared.service > /dev/null <<'EOF'
   [Unit]
   Description=Make / a shared mount (needed by node-exporter on k3s)
   Before=k3s.service

   [Service]
   Type=oneshot
   ExecStart=/bin/mount --make-rshared /

   [Install]
   WantedBy=multi-user.target
   EOF
   ```
3. Tell systemd about it and switch it on. Type each line and press Enter
   after each one:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable make-rshared.service
   ```
   The second line says `Created symlink ...`.
4. Check that `/` is now shared:
   ```bash
   findmnt -o TARGET,PROPAGATION /
   ```
   Press Enter. The PROPAGATION column should say `shared`.
5. Make node-exporter try again:
   ```bash
   kubectl -n monitoring delete pod -l app.kubernetes.io/name=prometheus-node-exporter
   ```
   Press Enter. A new pod starts by itself. Wait a minute, then check the pods
   as in Install step 5.

## Secret scanning

- **CI** (`.github/workflows/ci.yml`) runs gitleaks over the whole git history
  on every push and pull request, and renders the chart with `helm template`
  to check that nothing is exposed outside the cluster and that Grafana uses
  the `grafana-admin` Secret. It also checks the dashboard files in
  `dashboards/` (`.github/scripts/check_dashboards.py`).
- **Before each commit** (optional, one time setup): `pip install pre-commit`,
  then `pre-commit install` in this folder. gitleaks then checks every commit
  before it is made.
