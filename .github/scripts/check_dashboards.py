"""Check the Grafana dashboard ConfigMaps in dashboards/ (run by CI).

Usage: python check_dashboards.py [dashboards-dir]   (default: dashboards)
Exits non-zero, with one "::error::" line per problem, if any check fails.
"""
import json
import pathlib
import sys

import yaml

# Data sources a dashboard may point at. These uids are fixed by the chart
# (grafana.sidecar.datasources.uid / .alertmanager.uid), so they survive a
# Grafana restart. Any other value is probably an ID Grafana generated, which
# would break when the dashboard is loaded somewhere else.
ALLOWED_DATASOURCES = {"prometheus", "alertmanager", "-- Grafana --", "grafana"}

# `kubectl apply` keeps a copy of the whole object in an annotation, which
# Kubernetes limits to 262144 bytes. Stay well below it.
MAX_BYTES = 200_000

errors = []


def err(path, msg):
    errors.append(f"{path}: {msg}".replace("\n", " "))


def datasource_refs(node):
    """Yield every value found under a "datasource" key, at any depth."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "datasource":
                yield value
            yield from datasource_refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from datasource_refs(item)


def check_dashboard(path, key, dash, seen_uids):
    where = f"{path} [{key}]"
    if not isinstance(dash, dict):
        err(where, "dashboard JSON is not an object")
        return
    if dash.get("apiVersion", "").startswith("dashboard.grafana.app/"):
        # v2 resource format: uid is metadata.name.
        meta = dash.get("metadata") or {}
        uid = meta.get("name")
        extra = sorted(set(meta) - {"name"})
        if extra:
            err(where, f"remove Grafana-assigned metadata: {', '.join(extra)}")
        title = (dash.get("spec") or {}).get("title")
    else:
        # Classic JSON model.
        uid = dash.get("uid")
        title = dash.get("title")
        if dash.get("id") is not None:
            err(where, 'set "id" to null (it is a Grafana database ID)')
    if not uid:
        err(where, "dashboard has no uid")
    elif uid in seen_uids:
        err(where, f"uid {uid} is also used in {seen_uids[uid]}")
    else:
        seen_uids[uid] = where
    if not title:
        err(where, "dashboard has no title")
    for ref in datasource_refs(dash):
        if isinstance(ref, dict):
            values = [ref.get(k) for k in ("name", "uid") if ref.get(k)]
        else:
            values = [ref] if ref else []
        for value in values:
            if value not in ALLOWED_DATASOURCES and not str(value).startswith("$"):
                err(where, f"data source {value!r} is not one of the chart's fixed uids")


def check_file(path, seen_uids):
    text = path.read_text(encoding="utf-8")
    if len(text.encode("utf-8")) > MAX_BYTES:
        err(path, f"larger than {MAX_BYTES} bytes; kubectl apply would fail")
    try:
        docs = [d for d in yaml.safe_load_all(text) if d is not None]
    except yaml.YAMLError as exc:
        err(path, f"not valid YAML: {exc}")
        return
    if len(docs) != 1:
        err(path, f"expected exactly one object, found {len(docs)}")
        return
    cm = docs[0]
    if cm.get("apiVersion") != "v1" or cm.get("kind") != "ConfigMap":
        err(path, "must be apiVersion: v1, kind: ConfigMap")
    meta = cm.get("metadata") or {}
    if not meta.get("name"):
        err(path, "metadata.name is missing")
    if meta.get("namespace") != "monitoring":
        err(path, "metadata.namespace must be monitoring")
    # Must be the string "1": the sidecar compares label values as text.
    if (meta.get("labels") or {}).get("grafana_dashboard") != "1":
        err(path, 'label grafana_dashboard must be the string "1"')
    data = cm.get("data") or {}
    if not data:
        err(path, "data is empty")
    for key, value in data.items():
        if not key.endswith(".json"):
            err(path, f"data key {key!r} must end in .json")
        try:
            dash = json.loads(value)
        except (TypeError, json.JSONDecodeError) as exc:
            err(path, f"data key {key!r} is not valid JSON: {exc}")
            continue
        check_dashboard(path, key, dash, seen_uids)


def main():
    folder = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "dashboards")
    files = sorted(folder.glob("*.yaml")) + sorted(folder.glob("*.yml"))
    if not files:
        err(folder, "no dashboard YAML files found")
    # One source per dashboard: the ConfigMap, not a loose export next to it.
    for stray in sorted(folder.glob("*.json")):
        err(stray, "raw JSON export; put it inside a ConfigMap .yaml instead")
    seen_uids = {}
    for path in files:
        check_file(path, seen_uids)
    for line in errors:
        print(f"::error::{line}")
    if errors:
        sys.exit(1)
    print(f"Checked {len(files)} dashboard file(s): OK")


if __name__ == "__main__":
    main()
