# Im Ordner uebung_4 ausführen: source ./aktivieren.sh
# Gilt nur für dieses Terminal; andere Kubernetes-Kontexte bleiben unverändert.
if [ ! -f "$PWD/uebung_4.md" ]; then
  echo 'Bitte zuerst in den Ordner CNAI/uebung_4 wechseln.' >&2
  return 1
fi
export PATH="$PWD/.local/bin:$PATH"
export KUBECONFIG="$PWD/.local/kubeconfig"
export KIND_EXPERIMENTAL_PROVIDER=docker
echo 'Übung 4 aktiviert (lokales kind und eigene kubeconfig).'
