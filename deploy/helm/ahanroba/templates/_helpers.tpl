{{- define "ahanroba.name" -}}
{{- .Chart.Name -}}
{{- end -}}

{{- define "ahanroba.labels" -}}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" }}
app.kubernetes.io/name: {{ include "ahanroba.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Values.image.tag | default .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: resana
{{- end -}}

{{- define "ahanroba.selectorLabels" -}}
app.kubernetes.io/name: {{ include "ahanroba.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "ahanroba.image" -}}
{{- $root := index . 0 -}}
{{- $name := index . 1 -}}
{{- $img := $root.Values.image -}}
{{- $pins := $img.digests | default dict -}}
{{- $repo := printf "%s/%s/%s" $img.registry $img.repository $name -}}
{{- if hasKey $pins $name -}}
  {{- $digest := index $pins $name -}}
  {{- if not (regexMatch "^sha256:[0-9a-f]{64}$" $digest) -}}
    {{- fail (printf "Invalid image.digests.%s, expected sha256 and 64 lowercase hex characters" $name) -}}
  {{- end -}}
  {{- printf "%s@%s" $repo $digest -}}
{{- else if $img.requireDigests -}}
  {{- fail (printf "Missing image.digests.%s" $name) -}}
{{- else -}}
  {{- printf "%s:%s" $repo ($img.tag | default $root.Chart.AppVersion) -}}
{{- end -}}
{{- end -}}

{{- define "ahanroba.containerSecurity" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
runAsNonRoot: true
capabilities:
  drop: ["ALL"]
{{- end -}}

{{- define "ahanroba.podSecurity" -}}
runAsNonRoot: true
runAsUser: {{ .Values.podSecurity.runAsUser }}
runAsGroup: {{ .Values.podSecurity.runAsGroup }}
fsGroup: {{ .Values.podSecurity.fsGroup }}
seccompProfile:
  type: RuntimeDefault
{{- end -}}

{{- define "ahanroba.secretName" -}}
{{- printf "%s-secrets" .Release.Name -}}
{{- end -}}
