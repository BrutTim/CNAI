#!/usr/bin/env bash
# Wiederholbare Vorbereitung; die Aufgaben-TODOs bleiben offen.
set -euo pipefail
cd "$(dirname "$0")"
source ./aktivieren.sh

for tool in docker kubectl kind; do
  command -v "$tool" >/dev/null || { echo "$tool fehlt." >&2; exit 1; }
done
ram=$(docker info --format '{{.MemTotal}}')
# Docker meldet etwas weniger nutzbaren RAM als in den Einstellungen zugeteilt.
if [ "$ram" -lt 7900000000 ]; then
  echo 'Bitte Docker Desktop → Settings → Resources → Memory auf mindestens 8 GB setzen, Apply & Restart, dann erneut starten.' >&2
  exit 1
fi

mkdir -p .local
clusters=$(kind get clusters)
if ! printf '%s\n' "$clusters" | grep -qx cnai; then
  kind create cluster --name cnai --kubeconfig "$KUBECONFIG" --wait 120s
else
  kind export kubeconfig --name cnai --kubeconfig "$KUBECONFIG"
fi
chmod 600 "$KUBECONFIG"
kubectl --context kind-cnai apply -f k8s/00-namespace.yaml
kubectl config set-context kind-cnai --namespace=campus
kubectl config use-context kind-cnai
kubectl apply -f k8s/10-modelle.yaml
kubectl get nodes
kubectl get pvc,jobs,pods
echo 'Download verfolgen: kubectl logs -f job/modell-download'
echo 'Danach mit Teil 1.1 in uebung_4.md beginnen.'
